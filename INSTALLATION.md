# Installation — dyna_rag (Rust & Go ports)

How to build and run the standalone LS-DYNA keyword RAG tool. Two independent
implementations live in this repo; build whichever you want (or both):

- `rust/dyna_rag/` — Rust port
- `go/dyna_rag/`  — Go port

Both are self-contained: no Python, no ChromaDB at runtime. The Python files at
the repo root are the **build-time** pipeline (PDF → YAML) and are not needed to
run either compiled tool.

> **Status:** retrieval (`build`, `search`) and deck tooling (`validate`,
> `format`) are implemented and tested in both languages. The LLM features
> (`explain`/`generate`) are not built yet.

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

## Go

Go's ONNX support needs the onnxruntime **shared library** plus the model files
placed on disk (there is no auto-download in the Go port).

### 1. Install Go and onnxruntime

```bash
# Go: https://go.dev/dl/  (or `brew install go` on macOS)
go version

# onnxruntime shared library (required at runtime)
brew install onnxruntime           # macOS
# Linux: install libonnxruntime via your package manager or from
#        https://github.com/microsoft/onnxruntime/releases
```

### 2. Provide the model files

The Go port loads the model from `go/dyna_rag/model/` (gitignored, ~90 MB). On a
fresh clone this directory won't exist. Two ways to populate it:

**Option A — reuse the Rust download (easiest if you built Rust):**

```bash
# after running the Rust `build` once, copy the 5 files it downloaded:
SNAP=$(find ../../rust/dyna_rag/.fastembed_cache -type d -name 'snapshots' -exec sh -c 'ls -d "$1"/*' _ {} \; | head -1)
mkdir -p model
for f in model.onnx tokenizer.json config.json tokenizer_config.json special_tokens_map.json; do
  cp -L "$SNAP/$f" "model/$f"
done
```

**Option B — download from HuggingFace** (`Qdrant/all-MiniLM-L6-v2-onnx`): place
`model.onnx`, `tokenizer.json`, `config.json`, `tokenizer_config.json`, and
`special_tokens_map.json` into `go/dyna_rag/model/`.

### 3. Build

```bash
cd go/dyna_rag
go mod tidy
go build -o bin/dyna_rag .      # binary -> bin/dyna_rag
```

If onnxruntime isn't found at runtime, point to it explicitly:

```bash
export ONNXRUNTIME_LIB_PATH="$(brew --prefix onnxruntime)/lib/libonnxruntime.dylib"
```

### 4. Build the vector store

```bash
go run . build         # -> ../../data/vectors.bin (+ vectors.meta.json)
```

### 5. Use it

```bash
go run . search "elastic plastic strain rate" -k 5
go run . search "anisotropic shell" --category MAT
go run . validate ../../examples/<deck>.k
go run . format   ../../examples/<deck>.k             # to stdout
go run . format   ../../examples/<deck>.k --in-place
```

### 6. Run the tests (optional)

```bash
go test ./...    # golden tests vs the Python reference output
```

---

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
