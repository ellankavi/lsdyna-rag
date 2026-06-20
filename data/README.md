# data/ — handoff from the Python pipeline to the compiled ports

This folder is the **contract** between the build-time Python pipeline (at the
repo root) and the two compiled runtime ports (`rust/`, `go/`).

The Python side produces these artifacts; the Rust and Go binaries consume them.
Both ports must read identical bytes so their behaviour is comparable.

## Artifacts

| File | Producer | Consumer | Tracked in git? |
|---|---|---|---|
| `vectors.bin` | `export_vectors.py` (to be written, replaces `build_vectordb.py`) | rust/, go/ | No — regenerable, gitignored |
| `vectors.meta.json` | same | rust/, go/ | Yes (small, fixes record order) |
| `keyword_yaml/` (at repo root) | `parse_lsdyna_keywords.py` | rust/, go/ (embedded at compile time) | Yes |

## `vectors.bin` format (planned)

Flat binary, little-endian:

```
magic     : 4 bytes  "DYRV"
version   : uint32
n_records : uint32
dim       : uint32   (384 for all-MiniLM-L6-v2)
matrix    : n_records × dim × float32   (row-major, L2-normalized)
```

Record `i` in the matrix corresponds to entry `i` in `vectors.meta.json`
(`{keyword, category, filename, pages}`), so the two files are read together.

The compiled tool embeds the query text → 384-d vector with the same ONNX
model, then does a cosine (dot, since normalized) top-k scan over the matrix.
