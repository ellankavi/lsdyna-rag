# Phase 1 (Go) — bring Go to parity with Rust

The Go port in `go/dyna_rag/` mirrors Rust: same `build`/`search` commands, same
`data/` format, same all-MiniLM-L6-v2 model — now via a **direct onnxruntime
embedder** (`embed.go`), not fastembed-go.

## Why not fastembed-go

fastembed-go pools only the `[CLS]` token and adds a nonstandard epsilon in
normalization, so it produces a *different* vector space than Rust's fastembed
and your original Chroma build — the two ports could not share a `vectors.bin`.
Its model-download URL is also dead (the 403 you hit). So we use
onnxruntime_go + the same tokenizer directly, with correct attention-masked
**mean pooling** and standard L2 normalization, matching Rust exactly.

## Model files: already seeded (no download)

The model (`model.onnx`, `tokenizer.json`, `config.json`,
`tokenizer_config.json`, `special_tokens_map.json`) has been copied into
`go/dyna_rag/model/` from what Rust already downloaded. So there is no network
download step for Go anymore. (This dir is gitignored — ~90 MB.)

## Steps (on your Mac)

```bash
# 1. onnxruntime shared library (once)
brew install onnxruntime

# 2. resolve the new deps (drops fastembed-go, adds tokenizer + onnxruntime_go)
cd go/dyna_rag
go mod tidy

# 3. build the vector store (mean-pooled, matches Rust)
go run . build

# 4. search
go run . search "elastic plastic material with strain rate"
go run . search "hourglass control" -k 8
go run . search "anisotropic shell" --category MAT
```

If onnxruntime isn't found, set the path explicitly and re-run:

```bash
export ONNXRUNTIME_LIB_PATH="$(brew --prefix onnxruntime)/lib/libonnxruntime.dylib"
```

## Cross-check Go vs Rust (the parity test)

Run the same query in both and compare the top-k lists:

```bash
# Go
cd go/dyna_rag && go run . search "hourglass control" -k 8
# Rust
cd ../../rust/dyna_rag && cargo run --release -- search "hourglass control" -k 8
```

With mean pooling on both sides they should match (or differ only trivially in
score, not ordering). If the ordering differs noticeably, paste both outputs.

Note: `go run . build` and `cargo run -- build` both write `data/vectors.bin`;
whichever ran last owns it. Search only reads, so to compare fairly, build with
one and search with both — or build with each and confirm the searches agree.

## Things that may need a fix (I can't compile Go here)

1. **onnxruntime_go / sugarme tokenizer API** — I mirrored fastembed-go's exact
   usage (which compiled for you), so this should be fine, but if `go run`
   throws a compile error about a method/field, paste it.
2. **ONNX input/output names** — I used `input_ids`, `attention_mask`,
   `token_type_ids` → `last_hidden_state` (the standard MiniLM names, same as
   fastembed-go). If the run errors with an unknown input/output name, paste it
   and I'll adjust.

Once Go `build` + `search` work and agree with Rust, both languages are at the
end of Phase 1 and we move to Phase 2 (the deck layer).
