# Installation — dyna_rag (Rust)

How to build and run the standalone LS-DYNA keyword RAG tool. The implementation
lives in `rust/dyna_rag/`. It is self-contained: no Python, no ChromaDB at
runtime. The Python files at the repo root are the **build-time** pipeline
(PDF → YAML) and are not needed to run the compiled tool.

> A Go port existed during evaluation and was retired in favor of Rust (cleaner
> single-binary packaging, no cgo/onnxruntime-DLL dependency). See `BENCHMARK.md`
> for the comparison that informed the choice.

> **Status:** retrieval (`build`, `search`), deck tooling (`validate`,
> `format`), and the grounded LLM commands (`explain`, `generate`) are
> implemented and tested in both languages.

---

## What both ports need

- **The keyword corpus** `keyword_yaml/` — included in the repo (~2,248 files).
- **The embedding model** `all-MiniLM-L6-v2` (ONNX, ~90 MB) — *not* in the repo;
  obtained on first build (details per language below).
- **The vector store** `data/vectors.bin` — *not* in the repo (it's
  regenerable); you create it once by running the `build` command.

Both tools default to `--yaml-dir ../../keyword_yaml` and `--data ../../data`,
so the commands below are written to be run **from inside the port's directory**
(`rust/dyna_rag/` or `go/dyna_rag/`).

---

## Rust

### 1. Install Rust

Install via rustup (https://rustup.rs):

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
# then restart the shell, or: source "$HOME/.cargo/env"
cargo --version   # confirm
```

### 2. Build

```bash
cd rust/dyna_rag
cargo build --release      # binary -> target/release/dyna_rag
```

### 3. Build the vector store (first run downloads the model)

`fastembed` downloads the all-MiniLM-L6-v2 model automatically on first use
(needs internet once; cached under `rust/dyna_rag/.fastembed_cache/`).

```bash
cargo run --release -- build
# -> writes ../../data/vectors.bin (+ vectors.meta.json)
```

### 4. Use it

```bash
cargo run --release -- search "elastic plastic strain rate" -k 5
cargo run --release -- search "anisotropic shell" --category MAT
cargo run --release -- validate ../../examples/<deck>.k
cargo run --release -- format   ../../examples/<deck>.k          # to stdout
cargo run --release -- format   ../../examples/<deck>.k --in-place
```

### 5. Run the tests (optional)

```bash
cargo test    # golden tests vs the Python reference output
```

---

## LLM features: `explain` and `generate`

These call an LLM, configured via environment variables (or `--provider` /
`--model` flags). No vendor SDKs are bundled — the tool speaks each provider's
HTTP API directly.

| Env var | Meaning |
|---|---|
| `DYNARAG_PROVIDER` | `anthropic` \| `openai` \| `google` \| `ollama` \| `custom` (default `anthropic`) |
| `DYNARAG_MODEL` | model id; defaults per provider (see below) |
| `DYNARAG_API_KEY` | API key (not needed for `ollama`) |
| `DYNARAG_BASE_URL` | optional endpoint override (e.g. Ollama host, or a `custom` OpenAI-compatible server) |

Default models: anthropic `claude-sonnet-4-6`, openai `gpt-4o`,
google `gemini-2.5-flash`, ollama `llama3.1`. `custom` reuses the OpenAI
protocol against any OpenAI-compatible `DYNARAG_BASE_URL` (Groq, Together, vLLM,
LM Studio, llama.cpp, …).

Both commands need the vector store (`build` first). Run from `rust/dyna_rag/`:

```bash
# Local Ollama (no API key) — matches the locked-down-laptop use case
export DYNARAG_PROVIDER=ollama          # ollama serve must be running
cargo run --release -- explain ../../examples/<deck>.k "what material model is used and why?"

# A cloud provider
export DYNARAG_PROVIDER=anthropic
export DYNARAG_API_KEY=sk-ant-...
cargo run --release -- explain ../../examples/<deck>.k "explain the contact setup"
cargo run --release -- generate "a steel cube under gravity with a fixed base"

# Inspect the assembled prompt without calling any API (no key needed):
cargo run --release -- explain ../../examples/<deck>.k "..." --show-prompt
```

Flags: `--provider`, `--model`, `--max-tokens` (explain 2048, generate 8192),
`--show-prompt`, `--data`, `--yaml-dir`.

## Notes & troubleshooting

- **`data/vectors.bin` is shared** by both ports and overwritten by whichever
  `build` ran last. The model is identical, so the contents match; `search`
  only reads it, so you can build with one and search with both.
- **Out-of-memory during `build`:** the embedder runs in small batches (16) to
  keep memory low. If a machine is very tight, lower the batch constant in the
  source and rebuild.
- **Go: "cannot find onnxruntime" / "library not loaded":** set
  `ONNXRUNTIME_LIB_PATH` to the absolute path of `libonnxruntime.dylib`/`.so`.
- **First Rust run is slow:** it downloads the ~90 MB model once, then caches it.
- **What's gitignored (regenerate locally):** `data/vectors.bin`,
  `go/dyna_rag/model/`, the Rust/Go build dirs, and the fastembed model cache.

## Build-time pipeline (optional, maintainers only)

Regenerating `keyword_yaml/` from the LS-DYNA PDFs, or the test fixtures, uses
the Python scripts at the repo root and needs Python 3 with `pyyaml`
(and `chromadb` only for the original vector build). End users running the
compiled tools do **not** need Python.
