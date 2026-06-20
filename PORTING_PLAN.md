# Porting Plan: dyna_rag → compiled, installable, closed-source tool

## Goal

Ship the LS-DYNA RAG assistant as a **self-contained binary** you install on a
company laptop (where Claude/cloud is not permitted), keep the **source private**,
and still let it "talk" to a local LLM (Ollama) or any cloud LLM via HTTP. The
browser-based UI talks to a small local server inside the same binary.

## Key realisation: only half the code needs porting

The project splits cleanly into **build-time** (run once, by you, on a machine
that has the PDFs and Python) and **runtime** (what ships to the laptop). Only the
runtime layer needs to become a compiled binary. Keep the PDF→YAML pipeline in
Python — it never leaves your machine and never ships.

| Module | Phase | Ship in binary? |
|---|---|---|
| `parse_lsdyna_keywords.py` (PDF→YAML, 876 lines) | build-time | No — keep in Python |
| `build_vectordb.py` | build-time | No — but its output (embeddings) ships |
| `audit_examples.py`, `summarize_examples.py` | dev tooling | No |
| `parse_keyfile.py` (167) | runtime | Yes |
| `deck.py` (128) | runtime | Yes |
| `validate_deck.py` (203) | runtime | Yes |
| `format_deck.py` (249) | runtime | Yes |
| `rag.py` — vector search + embedding (230) | runtime | Yes |
| `llm_client.py` (167) | runtime | Yes |
| `explain_deck.py` / `extension_api.py` (424) | runtime | Yes (becomes the server/CLI) |
| `keyword_yaml/` (2248 files) | data | Yes (embedded as a resource) |
| `vectordb/` (Chroma store) | data | **Replace** — re-embed into a portable format |

Roughly **1,100 lines of runtime Python** to port. The 876-line PDF parser — the
hardest, gnarliest code — stays in Python and is excluded entirely.

## The three hard dependencies (and how each survives the port)

1. **Embedding model** (`ONNXMiniLM_L6_V2`, all-MiniLM-L6-v2). This is the one
   piece that looks scary but is actually the *easiest* — it is already an ONNX
   model. Every candidate language has an ONNX Runtime binding, so the same
   model runs natively with no Python.
2. **Vector store** (ChromaDB). Chroma is a Python library with a heavy
   dependency tree; do not try to port or embed it. With only ~2,250 vectors,
   a brute-force cosine scan over an in-memory `float32` array is *microseconds*
   and needs zero dependencies. Drop Chroma entirely. (If the KB grows past
   ~100k vectors, swap in a single-file HNSW index — `usearch`/`hnswlib` have
   bindings in all candidates.)
3. **LLM client** (anthropic/openai/google/ollama SDKs). These are just HTTPS
   JSON calls. Replace the SDKs with one small HTTP client. Ollama and the cloud
   providers all speak simple REST/SSE — ~150 lines total, no vendor SDK needed.

The PDF stack (pdfplumber, pikepdf, pypdfium2, …) is build-time only and does
**not** port.

## Language recommendation

### Recommended: **Rust**

Best fit because the one non-trivial dependency — ONNX embedding — has a
first-class, batteries-included story:

- **`fastembed-rs`** bundles all-MiniLM-L6-v2 on ONNX Runtime out of the box —
  it is literally the same model you use now, so retrieval results stay
  identical. (Or use `ort` directly with your existing `.onnx` file.)
- `serde_yaml` for the YAML KB, `reqwest` for the LLM HTTP calls, `axum` for the
  local web server, `rust-embed` to bake the 2,248 YAMLs + the vector index into
  the binary so there are no loose data files to install.
- Produces a **single static binary**, trivial to lock down, hard to reverse —
  the best answer to "source not available for everyone to see and modify."
- Cross-compiles to Windows/Linux/macOS.

Cost: Rust is the steepest learning curve of the candidates if you are not
already fluent.

### Strong alternative: **Go**

- Simplest path to a single static binary and an embedded web server
  (`net/http` + `embed` package bakes in the YAMLs).
- LLM HTTP calls and brute-force vector search are trivial.
- The catch is ONNX: Go's onnxruntime bindings (`onnxruntime_go`) require
  shipping the ORT shared library alongside the binary, and tokenisation for
  MiniLM must be reimplemented. Workable, slightly less clean than Rust.

### Not recommended for this goal

- **Julia** — excellent numerically, but distribution as a closed binary is its
  weak point (`PackageCompiler` produces large bundles, not a tidy single exe);
  poor fit for "install anywhere, hide the source."
- **C/C++** — maximal control and the canonical ONNX Runtime C++ API works, but
  you would hand-write YAML parsing, HTTP, TLS, and the web server. Most effort,
  least safety, no real upside here over Rust.

**Bottom line:** Rust if you want the cleanest closed-source single-binary
result and can absorb the learning curve; Go if you value development speed and
accept shipping one extra `.dll/.so` next to the exe.

## Target architecture

```
┌────────────────────────────────────────────┐
│  dyna_rag  (single compiled binary)         │
│                                             │
│  ┌─────────────┐   browser UI (localhost)   │
│  │ web server  │◀──── http://127.0.0.1:8765 │
│  └──────┬──────┘                            │
│         │                                   │
│  ┌──────▼───────┐  ┌──────────────┐         │
│  │ deck parse / │  │ retrieval    │         │
│  │ validate /   │  │ - embed (ONNX)│        │
│  │ format       │  │ - cosine scan │        │
│  └──────────────┘  └──────┬───────┘         │
│                           │                 │
│  embedded resources:      │                 │
│   - 2248 YAML (compressed)│                 │
│   - vectors.bin (~3 MB)   │                 │
│                    ┌──────▼───────┐         │
│                    │ LLM client   │──HTTP──▶ Ollama / cloud
│                    └──────────────┘         │
└────────────────────────────────────────────┘
```

One process serves a local web page **and** does retrieval/validation. The LLM
is the only thing that lives outside the binary — pointed at Ollama on the same
laptop, or a permitted cloud endpoint.

## Data handoff (Python build → compiled runtime)

You keep generating YAMLs in Python exactly as today. Add one small Python
**export step** that replaces `build_vectordb.py`:

1. For each YAML, build the same compact embedding text `rag.py` already builds.
2. Embed all ~2,248 with the ONNX MiniLM model.
3. Write a flat binary: a header + `N × 384` `float32` matrix + a parallel list
   of keyword/filename/category/pages metadata (JSON or a packed table).

That `vectors.bin` plus the `keyword_yaml/` tree are the only artifacts the
compiled tool consumes. The binary re-embeds *queries* at runtime (same model),
scans the matrix, returns top-k — identical behaviour to Chroma today.

## Migration phases

**Phase 0 — Decide & spike (½–1 day).** Pick Rust or Go. Spike the riskiest
piece first: load the MiniLM ONNX model in the chosen language, embed one
sentence, confirm the vector matches Python's output to ~1e-5. If this works,
everything else is straightforward.

**Phase 1 — Retrieval core (2–4 days).** Port `rag.py`'s query path: load
`vectors.bin`, embed a query, cosine top-k with optional category filter, reload
the full YAML from the embedded resource. Validate against current
`query_vectordb.py` outputs on a fixed set of queries (golden test).

**Phase 2 — Deck layer (3–5 days).** Port `parse_keyfile.py` →
`validate_deck.py` → `format_deck.py` → `deck.py`. These are pure string/
fixed-width logic, no exotic deps — the most mechanical part. Reuse the existing
`examples/` decks as a regression suite: every deck that resolves/validates the
same way in Python must do so in the port.

**Phase 3 — LLM client (1–2 days).** Implement streaming HTTP for Ollama first
(your laptop case), then OpenAI/Anthropic/Google REST as thin adapters. Mirror
the `DYNARAG_PROVIDER/MODEL/API_KEY/BASE_URL` env contract from `llm_client.py`.

**Phase 4 — Server + browser UI (3–5 days).** Embed an HTTP server exposing the
`extension_api.py` verbs (validate, keyword, parse, search, audit,
explain-stream, edit-stream, generate-stream) as JSON / SSE endpoints. Ship a
small static HTML/JS page (a chat box + deck pane) served from the same binary.

**Phase 5 — Package & lock down (1–2 days).** Cross-compile per OS, embed all
data resources, strip symbols, and produce an installer (MSI/`.deb`/notarised
`.pkg`, or just a signed exe). Confirm no source or YAML is readable as loose
files.

Rough total: **~2–3 focused weeks** for a Rust port, a few days less for Go,
with the PDF pipeline untouched.

## Keeping the source private

- **Compiled binary** is the main protection — no `.py` files ship, logic is
  machine code. Rust/Go strip cleanly; enable `strip = true` and release
  optimisation.
- **Embed data resources** (`rust-embed` / Go `embed`) so the 2,248 YAMLs and
  the vector matrix live *inside* the executable, not as editable files on disk.
- **Private repo / no public distribution.** Keep the Git repo private; hand out
  only the built binary. This already satisfies "not available for everyone to
  see and modify."
- Optional later hardening: code signing, a licence/key check, or obfuscation —
  but compilation + private repo covers your stated requirement today.

## Recommended first step

Before committing, do the **Phase 0 spike** (embed one sentence via ONNX in
Rust, compare to Python). It de-risks 80% of the unknowns in an afternoon. If it
passes, proceed to Rust; if ONNX in Rust gives you trouble, fall back to Go.

## Open questions for you

1. **Rust or Go?** (Rust = cleanest closed binary, steeper; Go = faster to build,
   ships one extra shared lib for ONNX.)
2. **UI scope:** a minimal localhost chat page, or a fuller editor that also
   validates/formats decks live?
3. **LLM targets at install time:** Ollama-only on the locked-down laptop, or
   keep all four providers selectable?
4. **Do you want to keep the existing VS Code extension** (`extension_api.py`
   contract) working against the new binary, or move entirely to the browser UI?
