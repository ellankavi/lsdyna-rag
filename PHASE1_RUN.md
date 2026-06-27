# Phase 1 — Rust retrieval core: how to run

The real port lives in `rust/dyna_rag/` (the earlier `rust/embed_spike/` was a
throwaway). It replaces ChromaDB + `rag.py` + `build_vectordb.py` with one
self-contained binary: no Python, no Chroma.

Two commands: `build` (embed the corpus once) and `search` (query it).

## 1. Build the vector store with fastembed

This re-embeds all ~2,248 YAML docs with the same all-MiniLM-L6-v2 model and
writes `data/vectors.bin` + `data/vectors.meta.json`. It **overwrites** the
Chroma-derived files in `data/` — intentional: fastembed becomes the single
source of truth, so query and corpus vectors are always self-consistent (this
is what makes the long-doc cosine differences from Phase 0 irrelevant).

```bash
cd rust/dyna_rag
cargo run --release -- build
```

Expect: `... 2248 keyword docs`, `embedded 2248 docs, dim=384`, then
`wrote ../../data/vectors.bin`.

(The model is already cached from the Phase 0 spike, so no re-download.)

## 2. Search

```bash
# still in rust/dyna_rag
cargo run --release -- search "elastic plastic material with strain rate"
cargo run --release -- search "hourglass control" -k 8
cargo run --release -- search "anisotropic shell" --category MAT
```

Each hit prints: rank, keyword, [category], cosine score, and the purpose line.

## 3. Sanity-check relevance (Phase 1 sign-off)

Because the embedder is provably identical to the old one (Phase 0: 5/8 docs
bit-identical, the rest differing only by long-doc truncation), the main thing
to confirm is that results *look right*. Try these and eyeball the top hits:

| Query | Expect near the top |
|---|---|
| `elastic plastic material strain rate` | `*MAT_PIECEWISE_LINEAR_PLASTICITY`, other `*MAT_*` plasticity |
| `define a set of nodes` | `*SET_NODE*` |
| `spotweld connection` | `*MAT_SPOTWELD`, `*CONSTRAINED_SPOTWELD*` |
| `contact between parts` | `*CONTACT_*` |
| `output time history` | `*DATABASE_*` |

If the top results are on-topic, Phase 1 is done. If anything looks clearly
wrong, paste me the query + output.

## Optional cross-check against the old Chroma results

If you still have the original Python env working, compare side by side:

```bash
# from repo root, old pipeline
python query_vectordb.py "hourglass control" -k 5
# vs the new binary
cd rust/dyna_rag && cargo run --release -- search "hourglass control" -k 5
```

The keyword sets should be the same or nearly so (minor reordering only on
long-`remarks` keywords is expected and harmless).

## What's next (Phase 2)

The deck layer: port `parse_keyfile.py` → `validate_deck.py` → `format_deck.py`
→ `deck.py` into Rust. These are pure fixed-width string logic (no model), so
they port cleanly and we reuse `examples/` as the regression suite.
