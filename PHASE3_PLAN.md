# Phase 3 plan — LLM client + grounded commands (Rust + Go)

Add the LLM-facing features: a provider-agnostic streaming client and the
`explain` / `generate` (and optionally `edit`) commands that ground an LLM in
the YAML knowledge base. This is where Phases 1 (retrieval) and 2 (deck parse)
come together.

## What we're porting

| Python | Role | New command |
|---|---|---|
| `llm_client.py` | provider-agnostic streaming client | (internal) |
| `explain_deck.py` | grounding + prompt + `explain` | `dyna_rag explain <deck> <q>` |
| `extension_api.py` `generate-stream` | spec → new deck | `dyna_rag generate <spec>` |
| `extension_api.py` `edit-stream` | deck + instruction → edits | `dyna_rag edit <deck> <instr>` (optional) |

## Part A — the LLM client (replace the SDKs with plain HTTP)

The Python uses four vendor SDKs. We replace all of them with one small HTTP
client (`reqwest` in Rust, `net/http` in Go) speaking each provider's wire
protocol directly. No SDKs ship in the binary.

Config (same contract as Python), read from env or flags:
`DYNARAG_PROVIDER`, `DYNARAG_MODEL`, `DYNARAG_API_KEY`, `DYNARAG_BASE_URL`.
Default models: anthropic `claude-sonnet-4-6`, openai `gpt-4o`,
google `gemini-2.5-flash`, ollama `llama3.1`, custom (none).

Interface (mirrors Python): `stream(system, user, max_tokens) -> iterator<String>`.

Wire protocols to implement:

- **Ollama** — `POST {base}/api/chat` (`base` default `http://localhost:11434`),
  body `{model, messages:[{role:system},{role:user}], stream:true,
  options:{num_predict:max_tokens}}`. Response is **newline-delimited JSON**
  (not SSE); each line `{message:{content}}`, ends at `{done:true}`. No key.
- **OpenAI / custom** — `POST {base}/chat/completions` (base default
  `https://api.openai.com/v1`), header `Authorization: Bearer <key>`, body
  `{model, max_tokens, stream:true, messages:[system,user]}`. **SSE**: `data: `
  lines, JSON `choices[0].delta.content`, terminated by `data: [DONE]`.
  `custom` reuses this against any OpenAI-compatible base_url (Groq, Together,
  vLLM, LM Studio, llama.cpp, …).
- **Anthropic** — `POST https://api.anthropic.com/v1/messages`, headers
  `x-api-key`, `anthropic-version: 2023-06-01`, body `{model, max_tokens,
  system, messages:[{role:user}], stream:true}`. **SSE**: events of type
  `content_block_delta` carry `delta.text`.
- **Google (Gemini)** — `POST {base}/v1beta/models/{model}:streamGenerateContent?alt=sse`,
  header `x-goog-api-key`, body `{system_instruction, contents:[{role:user,
  parts:[{text}]}], generationConfig:{maxOutputTokens}}`. **SSE**: JSON
  `candidates[0].content.parts[0].text`.

A tiny shared SSE line reader handles the three SSE providers; Ollama gets a
newline-JSON reader.

## Part B — grounding + prompt building (`explain_deck.py`)

Pure string assembly over Phase 1 retrieval + Phase 2 parse:

- `deck_excerpt(blocks)` — each non-skip keyword + first 4 data lines; mesh
  blocks (`*NODE`, `*ELEMENT_*`) collapsed to a count; capped at 4000 lines.
- `keyword_digest(yaml)` — name, category, purpose, first 6 card-1 fields with
  type/default/desc (desc truncated at 140).
- `build_grounding(blocks, question, k)` — resolve each deck keyword's YAML;
  vector-search the question for up to `k`=5 extra YAMLs not already in the deck.
- `build_prompt` — system + user message (deck header, excerpt, per-keyword
  digests, retrieved digests, question).

`generate` builds its own prompt (search k=20 → digests + a verbatim
keyword-name list + the strict deck-format system prompt). `edit` builds a
line-numbered deck view + grounding + the strict JSON-edit system prompt.

## Commands

- `explain <deck> <question> [--provider --model --max-tokens --show-prompt]`
- `generate <spec> [...]`
- `edit <deck> <instruction> [...]` (optional this phase)

`--show-prompt` prints the assembled system+user prompt and exits **without
calling any API** — no key needed. This is also our main test hook.

## Testing strategy

The LLM call itself isn't golden-testable (non-deterministic, needs keys), so we
split it:

1. **Prompt assembly — deterministic golden (no key, no model).** With
   retrieval disabled (`k=0`), the entire `explain` prompt is a pure function of
   the deck + YAMLs. Generate Python `--show-prompt` goldens with `RETRIEVED_K=0`
   over a handful of example decks+questions; the ports must reproduce them
   byte-for-byte. This validates `deck_excerpt`, `keyword_digest`, ordering, and
   the system prompt. (The retrieved section reuses the same `keyword_digest`,
   and Phase 1 already proved Rust==Go==Python retrieval, so the full prompt
   follows.)
2. **Live streaming — smoke test against Ollama.** Ollama needs no API key, so
   `dyna_rag explain <deck> <q> --provider ollama` is an end-to-end check we can
   actually run. Optionally one real cloud provider if a key is handy.
3. **Rust vs Go parity.** Same `--show-prompt` output and same Ollama behaviour.

## Work order

1. Rust LLM client (Ollama first — no key — then the 3 SSE providers).
2. Rust grounding/prompt + `explain` command; prompt golden test.
3. Rust `generate` (+ `edit`).
4. Port all of it to Go in lockstep.
5. Live smoke test (Ollama) in both.

## Risks / notes

- **Streaming correctness** is the main risk: SSE chunk framing differs per
  provider, and partial JSON lines can split across network reads. The reader
  must buffer until a full line/event arrives.
- **No SDK retries/backoff** — we add minimal error handling; can harden later.
- **Secrets** stay in env vars, never logged or committed.
- `generate`'s prompt is fully retrieval-dependent, so it's smoke-tested live
  rather than golden-tested; its building blocks (`keyword_digest`) are covered
  by the `explain` golden.
