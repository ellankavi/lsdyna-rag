# dyna_rag — ROADMAP (single source of truth for what's done / open)

> Consolidates PROJECT_STATUS, MODEL_INDEX_PLAN, the milestone handoffs, and
> design ideas captured in conversation, so nothing is forgotten. Update this
> when a milestone lands. Dates are absolute.

Goal: a compiled, closed-source, single-binary LS-DYNA assistant (Rust) that
runs where Claude isn't permitted (company laptop / ollama), grounded in the
per-keyword YAML KB + a structured index of the user's actual deck.

---

## ✅ Done and committed
- **Build-time pipeline (Python):** PDF → ~2,248 keyword YAMLs, vector DB build,
  keyfile parser, validator, explainer, golden generators.
- **Phase 0–3 (Rust):** flat-file vector retrieval (`build`/`search`), deck
  layer (`validate`/`format`, byte-exact), provider-agnostic streaming LLM
  (`explain`/`generate`; ollama/openai/anthropic/google/custom).
- **Phase 4 (Rust):** `chat` REPL with memory, `/edit` + `/save`, `bench`.
- **Model index milestone B:** parts / materials / sections / counts (single
  file), `/summary /parts /part /materials /mat`.

## 🟡 Done this session — AWAITING USER COMPILE/COMMIT (2026-06-28)
Verify with `cargo build --release && cargo test` in `rust/dyna_rag`, then commit.
- **Milestone C — includes:** resolve `*INCLUDE` / `*INCLUDE_TRANSFORM` (IDxOFF
  offsets + `*DEFINE_TRANSFORMATION`), include tree, `/includes`, warn+continue
  on missing files. See `MILESTONE_C_HANDOFF.md`.
- **Task #40 — card-2 extraction:** section `T1`, fuller `*MAT_` props.
- **Milestone D1 — geometry:** `*NODE` bounding box (raw coords) + per-part
  element counts (IDPOFF-applied); `/bbox`, `#elem` in `/summary` and `/part`.
  See `MILESTONE_D_HANDOFF.md`. **[C+D1 confirmed green + committed.]**
- **Milestone D2 — connectivity + mass:** element→node connectivity, exact
  per-part node count (closes the node-count gap), estimated mass (shell/solid/
  beam/lumped, honoring nodal shell thickness, graceful "unsupported"); `/mass`,
  node count + mass in `/part` and `/summary`. Geometry formulas smoke-tested on
  unit shapes. See `MILESTONE_D2_HANDOFF.md`. **[awaiting compile]**
- **REPL UX:** `rustyline` — history, arrow-keys, Tab-completion of slash-commands
  + filename completion for `/load`/`/save`, List-mode completion. New dep
  `rustyline = 14` (MIT — **log for Phase 5 license audit**).

---

## 🔲 Open work (backlog)

### Model / geometry
- **D2 — DONE (awaiting compile).** Connectivity + exact per-part node count +
  estimated mass. See "Done this session".
- **D2 follow-up — memory.** Intern node/part IDs as u64 to cut RAM on
  yaris-scale decks (~5–10×). Isolated optimization, no result change.
- **Bbox transforms.** Optionally apply `*DEFINE_TRANSFORMATION` to node coords
  for true assembled extent (D1 uses raw coords on purpose).

### Reference / dependency graph (NEW — big idea, 2026-06-28)
A typed graph of the deck: entities as vertices, ID references as edges, with
reverse "used-by" edges, for impact analysis ("change this BC → which parts are
affected through ties/contacts"). Third leg alongside vector RAG (meaning) and
model index (contents). Design notes captured in conversation; see "Design
insights" below. Suggested increments:
- **Graph-A — backbone + reverse index.** `*SET_*` membership resolution (incl.
  `_GENERATE` ranges, `_ADD` unions), per-part node/element sets, reverse index.
  `/uses <entity>`, exact per-part node count.
- **Graph-B — loads/BCs/constraints via sets.** `*BOUNDARY_* *LOAD_* *INITIAL_*
  *CONSTRAINED_*`. Targeted, high-frequency first.
- **Graph-C — contacts.** Flag-dependent SSID/MSID edges (SSTYP/MSTYP).
- **Graph-D — traversal / impact analysis.** `/affects <bc>`, part view of
  loads/BCs/contacts, feed affected-chain to the LLM.
- Enabler idea: encode reference rules as **data** (a per-keyword table: field →
  referenced entity type, flag-aware) so B/C are mostly data entry, user-extensible.

### LLM behaviour
- **Prompt guardrail (anti-guessing) — DONE (committed/awaiting per your note).**
  Chat grounding now states the index is exact and forbids extrapolating absent
  values.
- **Milestone E — tool-calling — DONE (awaiting compile/live test).** `/ask`
  runs an Anthropic tool-use loop over deterministic tools (`tools.rs`:
  get_counts/list_parts/get_part/get_material/get_section/get_bounding_box/
  get_mass/list_includes). Handlers unit-tested (`tests_phase5.rs`). See
  `MILESTONE_E_HANDOFF.md`.
  - **E follow-up:** OpenAI/GitHub-Copilot tool adapter (your backup deployment)
    — same schema + handlers, ~one new `openai_tools_chat` + spec wrapper.
  - Later: add graph lookups (`affected_by`, `uses`) as tools once the graph exists.

### Phase 5 — packaging + licensing (final)
- **Thin (unblocks dogfooding on the company laptop):** release binary for the
  work OS + offline embedding-model handling (no-network smoke test), minimal
  install note.
- **Full:** Windows cross-compile, dependency + embedding-model license audit
  (incl. `rustyline` MIT), packaging/signing.

### Known parser quirks (from CLAUDE.md, low priority)
- ~5 bloated descs (`CONTROL_FORMING_*`); ~25 empty `purpose`; ~63 defaults parse
  as `"Rem 1"` not `"see Remark 1"`; `notes:` wiped on every parser regen
  (a `--merge` mode would preserve user notes).

### Coverage gaps (decks that don't fully resolve)
- IGA keywords, some DUALCESE chemistry/EOS variants, `*CONTROL_DAMPING` — not in
  the provided R12 volumes.

---

## Verification debt
- ❓ Confirm `cargo build`/`cargo test` green for Milestone C + D1 batch, then
  commit (user runs git). Build already pulled `rustyline` (Cargo.lock changed).

## Design insights to preserve (so we don't relitigate)
- **Sets are the connective tissue** — loads/BCs/contacts reference `*SET_*`, not
  parts directly; set resolution is the highest-leverage enabler.
- **Keep the mesh out of the graph** — graph vertices are definition-level
  entities (parts, sets, materials, sections, curves, loads, BCs, contacts);
  node/element connectivity stays in compact arrays. Keeps the graph small/fast.
- **Flag-dependent references are the real cost** — same wall as multi-card
  validation; scope high-value keywords first, degrade gracefully on unknowns.
- **Deterministic first, LLM second** — graph/index produce facts; the LLM only
  phrases them. Keeps answers trustworthy.

## Suggested priority (proposed — to confirm)
1. Land C + D1 (compile/test/commit) — clears verification debt.
2. Prompt guardrail — tiny, immediately makes the tool more trustworthy.
3. Reference-graph **Graph-A** — also delivers the exact node count; proves set
   resolution that B/C/E all depend on.
4. Then branch by goal: graph B/C (impact analysis) vs thin Phase 5 (dogfood) vs
   D2 mass. Milestone E after the graph.
