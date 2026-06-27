# Phase 0 spike — how to run (on your Mac)

Four checks across two languages. Run them in this order; the first two are
low-risk and need no special setup. Each prints `GREEN ✅` on success.

All commands assume you start in the repo root: `cd ~/Documents/dynalm_rag`

---

## 1. Go retrieval check — stdlib only, no setup (start here)

Validates that `data/vectors.bin` parses and search matches Python in Go.

```bash
cd go/retrieval_spike
go run . ../../data
cd ../..
```

Expect: `loaded 2248 vectors, dim=384` then `retrieval: 8/8 ... GREEN ✅`.

---

## 2. Rust check — retrieval + embedder together

First run downloads the ~80 MB model (needs internet once), then runs both the
retrieval and embedder checks.

```bash
cd rust/embed_spike
cargo run --release -- ../../data
cd ../..
```

Expect: `retrieval: 8/8`, then per-keyword `cos=0.9xxxx PASS`, then
`PHASE 0 (Rust): GREEN ✅`.

Note on the embedder numbers: cosine similarity of ~0.99+ against the Python
vectors is a **pass** — tiny differences come from ONNX build/quantization, and
retrieval ranking is unaffected (the retrieval check confirms this). If any
cosine is well below 0.99, copy the output to me.

---

## 3. Go embedder check — needs onnxruntime (the finicky one)

This is the one with setup friction (the trade-off I flagged for Go). It wraps
the onnxruntime C library via fastembed-go.

```bash
# install the onnxruntime shared library once
brew install onnxruntime

cd go/embed_spike
go mod tidy           # resolves fastembed-go; may bump the version in go.mod
go run . ../../data
cd ../..
```

If you get an error like *"cannot find onnxruntime"* or *"library not loaded"*,
that's the ORT library path, not a logic bug. Try, in order:

1. Find the lib: `brew --prefix onnxruntime` → e.g.
   `/opt/homebrew/opt/onnxruntime/lib/libonnxruntime.dylib`
2. Point to it:
   `export ONNXRUNTIME_LIB_PATH="$(brew --prefix onnxruntime)/lib/libonnxruntime.dylib"`
   then re-run `go run . ../../data`.

If it still fails after that, **paste me the full error** — fastembed-go's API
or ORT-discovery may have changed since I wrote this, and I'll adjust the code.
Don't spend more than a few minutes fighting it; checks 1–2 already prove the
core approach, and this only confirms the Go embedding path specifically.

---

## What each result tells us

| Check | If GREEN, proves |
|---|---|
| 1 Go retrieval | Go reads our data format and reproduces search exactly |
| 2 Rust retrieval | same, in Rust |
| 2 Rust embedder | Rust's ONNX MiniLM == Python's vectors → Rust port viable end-to-end |
| 3 Go embedder | Go's ONNX MiniLM == Python's vectors → Go port viable end-to-end |

Checks 1, 2 passing = **the Rust port is fully de-risked** and we can start
Phase 1 in Rust immediately. Check 3 passing extends that green light to Go.

## After running

Just tell me the four results (or paste the console output). Then I'll start
Phase 1 — porting the retrieval core into whichever language(s) came back green.
