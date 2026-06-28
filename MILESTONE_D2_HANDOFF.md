# Milestone D2 handoff — connectivity + estimated mass

Status: **logic validated in Python (incl. smoke-tested geometry formulas),
ported to Rust, awaiting your compile.** Full element coverage, honoring
per-element/nodal shell thickness, graceful "unsupported" where data is missing.

## What to run

```bash
cd ~/Documents/dynalm_rag/rust/dyna_rag
cargo build --release
cargo test                 # phase4 test now also checks geometry (mass, epsilon)

# smoke test:
./target/release/dyna_rag chat
#   /load ../../examples/mat_spring.belted-dummy.k
#   /mass            -> total + heaviest parts
#   /part 1          -> now shows exact node count + estimated mass
#   /summary         -> total mass line + #nodes/mass columns
```

## What it answers now
- **Exact per-part node count** (dedup of node IDs over the part's elements) —
  this closes the "how many nodes in part N" gap the LLM was *guessing* before.
- **Estimated mass**: per element, per part, and total.
  - shell = area × thickness × ρ  (area: tri / quad-as-two-tris)
  - solid = volume × ρ  (hex 6-tet decomposition; tets/wedges = collapsed hexes)
  - beam = length × A × ρ  (A from *SECTION_BEAM: `A`, or rect/tubular from TS/TT)
  - *ELEMENT_MASS = lumped mass added directly
  - thickness source: *ELEMENT_SHELL_THICKNESS / nodal T1–T4 if present, else
    section T1
- New `/mass` command; node count + mass in `/part`; mass + `#nodes` in `/summary`.

## Correctness evidence (Python)
- **Geometry formulas smoke-tested on unit shapes:** unit quad area = 1, 2×3
  quad = 6, unit tri = 0.5, unit cube vol = 1, 2×3×4 box = 24, unit tet = 1/6,
  beam length(3,4,0)=5. All exact.
- **Hand check:** include_test single shell = 6 (area) × 1.5 (T1) × 7.83e-6 (ρ)
  = 7.047e-5 — matches.
- **mat_spring:** total ≈ 335.0, 0 unsupported, all parts resolve.
- **Contact_Overview/main.k:** shells+solids computed (≈0.0392); the 152 beams
  are flagged unsupported because `main.k` includes `mesh_largerSolids.k` but
  those beams reference nodes from the *other* mesh variant (dangling refs) —
  correct, honest behaviour, not a bug.
- **mesh.k alone:** all 760 unsupported (no materials defined in that file
  standalone → no density) — correct.

## What changed
### Python (reference + goldens)
- `model_index_ref.py` — connectivity (`_parse_node_full`, `_parse_elem_conn`,
  `_collect_elements`), geometry (`shell_area`, `solid_volume`, vector helpers),
  mass (`_build_geometry`, `_beam_area`, compact-float `_f`). Summary shows total
  mass + per-part #nodes/mass. Backup: `model_index_ref_bak03.py`.
- `make_model_goldens.py` — emits `geometry`. Backup `_bak03.py`.
- `data/fixtures/model_index_golden.json` — regenerated (now ~453 KB).

### Rust (deliverable)
- `src/model.rs` — `PartGeo`/`Geometry` + `geometry` on the index; node map +
  element collection in `process_block`/`collect_geom_elements`; `compute_geometry`;
  shape/vector/compact-float helpers. Summary updated.
- `src/chat.rs` — `/mass` command; node count + mass in `/part`; mass/#nodes in
  `/summary`; help + tab-completion.
- `src/tests_phase4.rs` — `geometry_eq` compares mass with 1e-9 epsilon (areas/
  volumes are computed, so numeric compare not exact struct eq).

## Caveats / known limits
- **Memory on huge decks.** D2 stores the node-coordinate map + full element
  connectivity (String IDs). Fine for normal decks; a yaris-scale model (1.2M
  elements) could use significant RAM. **Recommended follow-up:** intern node/part
  IDs as integers (u64) to cut memory ~5–10×. Isolated, doesn't change results.
- **Beam mass is approximate** (CST-dependent area from TS/TT; resultant beams use
  `A`). Unusual sections → "unsupported", flagged in the count.
- **Mass excludes** any structural element missing density/thickness/area or with
  unresolved node coords; the count is reported so totals are never silently wrong.
- Bbox still raw coords (D1 decision); transforms not applied.

## After green + commit
Next per the agreed order: LLM behaviour — the anti-guessing prompt guardrail,
then Milestone E (tool-calling), then the reference/dependency graph.
