# Milestone D1 handoff — geometry layer (bbox + per-part element counts)

Status: **logic validated in Python, ported to Rust, awaiting your compile.**
Mass estimation was deferred to a future D2 (your call); bbox uses raw node
coords (INCLUDE_TRANSFORM geometry transforms NOT applied, noted in output).

## What to run

```bash
cd ~/Documents/dynalm_rag/rust/dyna_rag
cargo build --release
cargo test                 # phase4 test now also covers bbox + part_elements

# smoke test:
./target/release/dyna_rag chat
#   /load ../../examples/Contact_Overview/main.k
#   /bbox            -> x/y/z extents + spans
#   /part 30032000   -> now shows "elements: N (...)"
#   /summary         -> bbox line + #elem column in the parts table
```

## What it answers now
- Model bounding box (extent) from `*NODE` coordinates.
- Per-part element counts, broken down by element type, with `*INCLUDE_TRANSFORM`
  `IDPOFF` applied so counts attribute to the correct (offset) part IDs.
- `#elem` column in `/summary`, element breakdown in `/part`, new `/bbox` command.

## What changed

### Python (reference + goldens)
- `model_index_ref.py` — added `_parse_node_xyz` (mesh-style 8/16/16/16 + comma
  free-format), `_elem_pid` (IDPOFF-applied), incremental bbox, `part_elements`
  (pid → {element_kw → count}); summary shows bbox + a `#elem` column.
  Backup: `model_index_ref_bak02.py`.
- `make_model_goldens.py` — emits `bbox` + `part_elements`. Backup `_bak02.py`.
- `data/fixtures/include_test/child.k` — gained 4 nodes + 1 shell element so the
  golden exercises bbox and offset-applied per-part counts (element PID 5 → 105
  via IDPOFF 100). `data/fixtures/model_index_golden.json` regenerated.

### Rust (deliverable)
- `src/model.rs` — `Bbox` struct, `bbox: Option<Bbox>` + `part_elements` on the
  index; `parse_node_xyz`/`elem_pid` helpers; bbox/per-part accumulation in
  `process_block`; `part_element_count()`; summary shows bbox + `#elem`.
- `src/chat.rs` — new `/bbox` command, element breakdown in `/part`, `#elem` in
  `/summary`; `/bbox` added to help + tab-completion.
- `src/tests_phase4.rs` — asserts `part_elements` exactly and `bbox` with a
  1e-9 epsilon (bbox values are input-derived f64s, so this is belt-and-braces).

## Validated in Python (sum(part_elements) == total elements on all fixtures)
- Contact_Overview/main.k: bbox x[-15.5, 89.62] y[-14.62, 90.5] z[-2.56, 8.06];
  664 parts, 760 elements all attributed.
- mat_spring: 130 parts, 2058 elements attributed; bbox computed.
- yaris (manual, too big for a golden): 1,212,954 elements all attributed,
  per-part sum matches total exactly; bbox computed over 1.25M nodes.
- include_test: element PID 5 → 105 (IDPOFF 100); bbox x[0,2] y[0,3] z[0,0].

## Caveats / next
- Bbox is **raw coords** — for INCLUDE_TRANSFORM super-models the extent is in
  pre-transform space (flagged in `/bbox` and `/summary`). Applying transforms is
  a later option.
- **D2 (deferred):** estimated mass — solids = volume·density, shells =
  area·thickness·density, beams = length·area·density (needs section T1 + material
  RO, both already extracted). Full per-element node connectivity (for volume/area)
  not yet stored; D2 would add it.
- After green + commit (you run git), candidates: D2 mass, milestone E
  (LLM tool-calling), or thin Phase 5 to dogfood on the company laptop.
