# Milestone C handoff — *INCLUDE resolution + Task #40 (card-2 extraction)

Status: **logic validated in Python, ported to Rust, awaiting your compile.**
Per our workflow the sandbox can't run `cargo`; please build/test and paste any
errors (expect at most mechanical port nits).

## What to run

```bash
cd ~/Documents/dynalm_rag/rust/dyna_rag
cargo build --release
cargo test                       # phase4 test now also covers includes + card-2
# quick manual smoke (optional):
./target/release/dyna_rag chat   # then: /load ../../examples/Contact_Overview/main.k
                                 #       /includes
                                 #       /load ../../examples/yaris_dynamic_shock_abs_loading/000_yaris_dynamic_shock_abs_loading_01.k
                                 #       /includes      (shows the TRANSL transform)
```

If git complains about locks: `rm -f .git/*.lock` (then you run the commit).

## What changed

### Scope (your choices)
- Include variants: **plain `*INCLUDE` + `*INCLUDE_TRANSFORM`** (offsets +
  `*DEFINE_TRANSFORMATION`). Other `*INCLUDE_*` variants are still recorded in
  the tree and resolved as plain files; their special semantics are not applied.
- **Task #40 bundled in**: card-2 fields now extracted (section `T1`, fuller
  `*MAT_` props).
- Missing included file → **warn + continue** (tree node marked `resolved:false`,
  a warning recorded, the rest of the model still builds).

### Python (build-time reference + goldens)
- `model_index_ref.py` — rewritten: recursive include resolution, INCLUDE_TRANSFORM
  offset parsing (IDNOFF/IDEOFF/IDPOFF/IDMOFF/IDSOFF/IDFOFF/IDDOFF/IDROFF),
  `*DEFINE_TRANSFORMATION` parse, offset application to part/section/material IDs,
  `src_offsets` provenance, `*INCLUDE_PATH` search dirs, card-2 extraction.
  Backup: `model_index_ref_bak01.py`.
- `make_model_goldens.py` — adds the multi-file decks + a synthetic transform
  fixture; emits `base`, `includes`, `warnings`. Backup: `make_model_goldens_bak01.py`.
- `data/fixtures/include_test/{master.k,child.k}` — **new committed fixture** that
  exercises nonzero offsets, a TRANSL transform (TRANID 9), and a missing include.
  (Both real fixtures — Contact_Overview, yaris — have zero offsets, so this proves
  the offset math.)
- `data/fixtures/model_index_golden.json` — regenerated.

### Rust (the deliverable)
- `src/model.rs` — added `Include`, `TransformOp`, `src_offsets` on
  Part/Material/Section, `includes`/`warnings` on the index, `includes` count on
  `Counts`. New entry points `build_from_path` and `build_with_includes`
  (recursive `process`/`process_block`); old `build(blocks, yaml_dir)` retained as
  a single-file fallback. INCLUDE_TRANSFORM card layout is **hardcoded** (its YAML
  is a parser artifact — duplicated cards, fused names — and untrustworthy).
- `src/chat.rs` — `reground` now resolves includes relative to the loaded deck's
  directory; new `/includes` slash-command + help line.
- `src/tests_phase4.rs` — golden test now uses `build_from_path`, per-deck `base`,
  and asserts includes + warnings + card-2 props.

## Validated in Python (offsets all-zero in real fixtures, so also a synthetic)
- `Contact_Overview/main.k`: 1 plain include resolved (`$mesh.k` correctly ignored
  as a comment), 664 parts / 4 sections / 3 materials, card-2 `T1`/`TS1` captured.
- `yaris …_01.k`: 3 includes; transform include carries `TRANSL 0 0 50` (TRANID 1);
  1.25M nodes / 1.21M elements merged across files.
- `include_test/master.k`: PID 5→105 (IDPOFF 100), SECID 3→503 & MID 7→507
  (IDMOFF 500) — cross-refs stay consistent; missing `missing_file.k` → warning;
  TRANID 9 resolves to its `*DEFINE_TRANSFORMATION`.

## After it's green
Commit (you run git), then next: milestone D (geometry/mesh, bbox, mass) or
nested-include offset composition stress-testing. Note `IDMOFF` is applied to
section/material/EOS IDs (LS-DYNA groups property IDs there); revisit if a real
deck shows section IDs offset separately.
