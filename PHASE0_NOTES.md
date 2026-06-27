# Phase 0 — Spike notes & findings

Goal of Phase 0: de-risk the port by proving the two hard pieces work before
writing real Rust/Go — (a) the vector data can leave ChromaDB intact, and
(b) the embedding model produces identical vectors outside Python.

## Environment constraint discovered

The assistant's build sandbox is **network-restricted to PyPI only** and has
**no Rust or Go toolchain** (and no root to install one). Two consequences:

- The ~80 MB ONNX embedding model (`all-MiniLM-L6-v2`) **cannot be downloaded
  here** — its host and HuggingFace return 403 through the sandbox proxy.
- The literal "compile Rust/Go, embed a sentence, compare to Python" step
  **must run on your machine**, where toolchains and the model live.

This is not a blocker. Everything that does *not* require the model or a
compiler was completed and verified here, which shrinks the remaining on-machine
work to a few short commands (below).

## What was proven here ✅

1. **The vectors survive extraction from ChromaDB.** Your existing `vectordb/`
   store was read directly (no re-embedding needed). All **2,248 vectors**,
   **384-dim**, already **L2-normalized** (norm = 1.0).

2. **A portable, dependency-free data format works** (`export_vectors.py` →
   `data/vectors.bin` + `vectors.meta.json` + `embed_inputs.jsonl`). 3.45 MB
   binary, documented in `data/README.md`. This is the contract both ports read.

3. **Brute-force dot-product search reproduces ChromaDB exactly.** The pure-
   Python `reference_retriever.py` was checked against Chroma on 25 random
   queries (using stored vectors as queries, which avoids needing the model):
   **25/25 top-5 results identical**, including the `category` filter. So the
   ports need no ANN index and no Chroma — a flat scan is correct and instant.

4. **Golden fixtures generated** for validating the ports later
   (`data/fixtures/`):
   - `embed_golden.json` — 8 (input text → expected 384-d vector) pairs. A
     port's ONNX embedder must reproduce these within ~1e-5.
   - `retrieval_golden.json` — 8 (query vector → expected top-5 keywords)
     cases. A port's search must reproduce these exactly, independent of the
     embedder.

## What remains for Phase 0 (≈5 min, on your machine) ⏳

Only the embedder-equivalence check. Once a toolchain is present, this is the
last green light before Phase 1. Suggested order:

1. **Rust spike** — new crate using `fastembed` (bundles the same MiniLM ONNX
   model), embed each `text` in `data/fixtures/embed_golden.json`, assert each
   output vector matches `expected_vector` within 1e-4. If it passes, Rust's
   embedding path is confirmed identical to Python's.
2. **Go spike** — same check using `onnxruntime_go` + the MiniLM tokenizer.
3. Either way, also load `data/vectors.bin` and run the
   `retrieval_golden.json` cases through a dot-product top-k to confirm the
   binary parser is byte-correct.

I (the assistant) will write all of this spike code; it just needs to be
*run* somewhere with toolchains + network. If your company laptop forbids
that, run it on a personal machine — only the build environment needs network,
never the final shipped binary.

## Artifacts added this phase

| File | Purpose | Tracked |
|---|---|---|
| `export_vectors.py` | Chroma store → flat `data/` files | yes |
| `reference_retriever.py` | Spec retriever the ports must match | yes |
| `data/vectors.bin` | 2248×384 float32 matrix | no (regenerable) |
| `data/vectors.meta.json` | per-record metadata, fixed order | yes |
| `data/embed_inputs.jsonl` | embedding input text per record | yes |
| `data/fixtures/embed_golden.json` | embedder golden test | yes |
| `data/fixtures/retrieval_golden.json` | retrieval golden test | yes |

## Open decision for Phase 1

When you're back: confirm you want me to proceed to write the Rust + Go embed
spikes (so you just run them), then move into Phase 1 (the retrieval core in
both languages). No decisions are blocking — this is just the natural next step.
