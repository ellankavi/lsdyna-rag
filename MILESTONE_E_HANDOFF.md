# Milestone E handoff — LLM tool-calling (Anthropic first)

Status: **deterministic tool layer + unit test written and ready to compile;
Anthropic tool-use loop implemented (live-tested by you with a key).** OpenAI/
GitHub-Copilot adapter is the documented next step (same tool schema).

## What to run
```bash
cd ~/Documents/dynalm_rag/rust/dyna_rag
cargo build --release
cargo test                       # includes tests_phase5: tool handlers vs the index

# live test (needs an Anthropic key):
export DYNARAG_PROVIDER=anthropic
export DYNARAG_API_KEY=sk-ant-...
./target/release/dyna_rag chat
#   /load ../../examples/mat_spring.belted-dummy.k
#   /ask which part is heaviest, and what's its material density?
#   /ask how many nodes are in part 3?
#   (watch the [tool: ...] lines — those are the exact lookups the model made)
```

## What it does
`/ask <question>` runs a tool-use loop: the model calls deterministic tools to
fetch exact data from the model index, then answers from tool results instead of
a pre-injected slice. Tools exposed:
`get_counts, list_parts, get_part, get_material, get_section, get_bounding_box,
get_mass, list_includes`. Each `[tool: name {args}]` is printed so you can see
exactly what was queried.

Normal (non-`/ask`) questions still use the streaming Q&A path with the model
index injected as grounding (now with the anti-guessing guardrail).

## Architecture (provider-agnostic where it counts)
- `src/tools.rs` — tool **specs** (JSON-Schema `input_schema`; Anthropic shape,
  reusable for OpenAI) + `dispatch(name, input, &ModelIndex) -> JSON string`.
  Handlers are pure functions of the index → **unit-tested, no network**
  (`tests_phase5.rs`). This is the verifiable core.
- `src/llm.rs` — `anthropic_tools_chat(cfg, system, user, tools, max, dispatch)`:
  non-streaming loop, `tool_use` → `tool_result`, max 8 rounds. The `dispatch`
  closure keeps llm.rs ignorant of the ModelIndex (clean seam for other providers).
- `src/chat.rs` — `/ask` wires the tools to the live index; `ASK_SYSTEM` prompt
  tells the model to use tools and never invent numbers.

## Verified now (no network)
`tests_phase5.rs` asserts dispatch output on the include_test fixture:
get_part(105) → node_count 4, mass ≈ 7.047e-5, material `*MAT_ELASTIC`;
get_material(507).RO = `7.83E-6`; bbox x[0,2] y[0,3]; get_mass total ≈ 7.047e-5;
missing id and unknown tool → `{"error":...}` (no panic).

## Next: OpenAI / GitHub-Copilot adapter (your backup deployment)
Copilot speaks the OpenAI chat-completions tool schema. To add it:
1. Wrap each spec as `{"type":"function","function":{name,description,parameters}}`
   (parameters = the existing `input_schema`) — a 5-line transform of `tool_specs()`.
2. Add `openai_tools_chat(...)`: POST `messages` + `tools`; on
   `choices[0].message.tool_calls`, run `dispatch`, append
   `{"role":"tool","tool_call_id":..,"content":..}`, loop.
3. Route `/ask` by `cfg.provider` (anthropic → anthropic loop, openai/custom →
   openai loop). The tool registry + handlers are shared unchanged.
Base URL/key already flow through `LlmConfig` (DYNARAG_BASE_URL/API_KEY), so a
Copilot-compatible endpoint is just config.

## Notes / limits
- Anthropic-only loop for now (by your choice); `/ask` tells the user to switch
  provider otherwise.
- Loop capped at 8 tool rounds (guard); returns whatever text the model gave.
- Tools are read-only (no deck mutation) — `/edit` remains the only writer.
