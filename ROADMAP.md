# dyna_rag — ROADMAP (single source of truth for what's done / open)

> Consolidates PROJECT_STATUS, MODEL_INDEX_PLAN, the milestone handoffs, and
> design ideas captured in conversation, so nothing is forgotten. Update this
> when a milestone lands. Dates are absolute.

Goal: a compiled, closed-source, single-binary LS-DYNA assistant (Rust) that
runs where Claude isn't permitted (company laptop / ollama), grounded in the
per-keyword YAML KB + a structured index of the user's actual deck.

> ▶ **NEXT SESSION: read this file first.** Pick up at "KB migration — next steps"
> (2026-07-02, the active workstream) or "Next up" for the older backlog.

---

## 🔵 KB migration to pydyna (ACTIVE — 2026-07-02)

Adopting Ansys **pydyna `kwd.json`** (MIT) as the authoritative keyword KB so we
track the LS-DYNA developer's own definitions (exact `position`/`width`,
enumerated `options`, per-field `link`). Full plan + rationale in
`FORMATTER_NOTES.md`; details in `KB_MIGRATION_HANDOFF.md`.

### Done this workstream (validated in Python + ported to Rust; awaiting your git commit)
- Vendored pydyna @ commit `591617659` under `third_party/pydyna/` (kwd.json,
  manifest, additional-cards, LICENSE, NOTICE).
- `build_kb_from_pydyna.py` → `keyword_yaml2/` (3168 kw, 60294 fields, options,
  resolved links; no `category`/`pages`). `merge_our_metadata.py` pasted
  purpose/remarks/related onto 2008 overlaps. `notes_overlay.py` → `keyword_notes/`.
- `find_yaml`: `double` (\*NODE→NODE_NODE, \*PART→PART_PART) + `alias`
  (\*SET_PART→SET_PART_LIST) resolution. 128/141 decks resolve (old KB: 123).
- Validator: skips leading TITLE/HEADING card → type-checks the real data card
  (now catches e.g. `PID (I): got '1.0'`).
- Formatter: comment lines emitted verbatim (never realigned); positional
  (title,data) cycling aligns \*PART-style repeating data lines.
- **Default KB flipped to `keyword_yaml2`** (Rust CLI + Python). Regenerated
  format/validate goldens; `cargo test` green (12 tests).

### KB migration — next steps (in order)
1. **Rebuild artifacts on your machine:** `cargo build --release`, then
   `./target/release/dyna_rag build` to re-embed `data/vectors.bin` from
   `keyword_yaml2/` (the fastembed step the assistant sandbox can't run). Until
   then `/search` is stale (vectors still old-KB). **git commit** the migration.
2. **Regolden explain + model-index against the new KB.** `explain_prompt_golden`,
   `model_index_golden`, `embed_golden`, `retrieval_golden` are still old-KB, and
   `tests_phase3/4/5.rs` pin `keyword_yaml`. Point them at `keyword_yaml2`,
   regenerate, and confirm the diffs are sensible. Drop `category`/`pages` from
   `docs.rs` embedding text (now empty). This makes ALL runtime paths consistent.
3. **Validate against `options` (new capability).** Enumerated flag fields (5,796)
   now carry valid values — flag out-of-range values (e.g. `SIDTYP` must be 0/1).
   Multi-card validation is now feasible via exact positions.
4. **Retire `WIDTH_OVERRIDES` / mesh-width hacks** in the formatter in favor of the
   schema's `position`/`width` (the big payoff pydyna unlocks). Re-check the mesh
   path can be simplified now that widths are authoritative.
5. **Decide old-KB retirement.** `keyword_yaml/` + the PDF parser are still present
   (explain/model referenced them until step 2). Once step 2 lands, remove them
   (and Vol I/II/III PDFs) or keep the parser only if page numbers are ever wanted.
6. **Later:** embed the frozen base KB in the binary + on-disk `keyword_notes/`
   overlay (ties into the "Frozen + extensible KB" idea below).

### KB migration — known limitations / deferred
- `/format` aligns columns but **cannot fix a wrong value** (e.g. `1.0`→`1` for an
  integer PID) — that's the validator's job to flag and the user's to correct.
- Link-id resolution uses only pydyna's documented `LinkIdentity` subset;
  undocumented/negative ids are left unresolved (help-text `*KEYWORD` mining fills
  `related`). Revisit if per-field `link` needs to be more complete.
- 13/141 decks still don't fully resolve (DUALCESE chemistry absent from provided
  data; a `*KEYWORD_ID` variant; `*PART_UNKNOWN`; `*PARTS` typo) — edge cases.

---

## ✅ Done and committed
- **Build-time pipeline (Python):** PDF → ~2,248 keyword YAMLs, vector DB build,
  keyfile parser, validator, explainer, golden generators.
- **Phase 0–3 (Rust):** flat-file vector retrieval (`build`/`search`), deck
  layer (`validate`/`format`, byte-exact), provider-agnostic streaming LLM
  (`explain`/`generate`; ollama/openai/anthropic/google/custom).
- **Phase 4 (Rust):** `chat` REPL with memory, `/edit` + `/save`, `bench`.
- **Model index B:** parts / materials / sections / counts (single file).
- **Milestone C — includes:** `*INCLUDE` / `*INCLUDE_TRANSFORM` (IDxOFF offsets +
  `*DEFINE_TRANSFORMATION`), include tree, warn+continue on missing. `+ Task #40`
  card-2 extraction (section `T1`, fuller `*MAT_`). `MILESTONE_C_HANDOFF.md`.
- **Milestone D1 — geometry:** `*NODE` bbox (raw coords) + per-part element counts
  (IDPOFF-applied). `MILESTONE_D_HANDOFF.md`.
- **Milestone D2 — connectivity + mass:** element→node connectivity, exact per-part
  node count (closed the node-count-guessing gap), estimated mass (shell/solid/
  beam/lumped, honors nodal shell thickness, graceful "unsupported"). Geometry
  smoke-tested on unit shapes. `MILESTONE_D2_HANDOFF.md`.
- **Anti-guessing guardrail:** chat grounding states the index is exact; forbids
  extrapolating absent values (the "35 nodes" guess).
- **Milestone E — tool-calling:** `/ask` runs an Anthropic tool-use loop over
  deterministic tools (`tools.rs`: get_counts / list_parts / get_part /
  get_material / get_section / get_bounding_box / get_mass / list_includes);
  handlers unit-tested offline (`tests_phase5.rs`). `MILESTONE_E_HANDOFF.md`.
- **REPL UX:** `rustyline` history / arrow-keys / Tab-completion (commands, `/query`
  topics, `/load` paths), List-mode. New dep `rustyline = 14` (MIT — log for Phase 5).
- **Command consolidation:** deck inspection folded into one deterministic
  `/query [summary|parts|part <id>|materials|mat <id>|sections|includes|bbox|mass]`
  (no LLM, offline). `/ask` = natural-language layer over the same data.

Current chat commands: `/load /query /ask /search /validate /format /edit /save
/generate /provider /llm-model /clear /status /help /quit`.

---

## 🔲 Open work (backlog)

### 🐞 Known bug — generation truncates silently (noticed 2026-06-29)
When asked to "create a simple solid mesh of a sphere", the model streamed node/
element enumeration and **stopped mid-token** (`... n8=` then prompt returned).
Cause: **max_tokens cutoff** (chat default is 2048; `main.rs` Command::Chat), made
worse by the model narrating every node/element longhand. Not a crash, not the
mesh code.

**Required fix (user, 2026-06-29): the user MUST be told when output was cut off by
the token limit — never end/return to the prompt silently.** Detect
`stop_reason == "length"` (Anthropic) / `finish_reason == "length"` (OpenAI) /
ollama `done_reason`, and on truncation print a clear notice (e.g.
"⚠ response truncated at the token limit — raise --max-tokens or ask to continue").
Applies to the streaming `ask`/`generate` paths AND the `/ask` tool loop.
- Plumb `stop_reason` out of the SSE readers in `llm.rs` (currently discarded).
Also worth doing: (a) raise the chat `max_tokens` default; (b) steer generation to
emit compact `*NODE`/`*ELEMENT_SOLID` blocks (or a parametric loop) rather than
narrating each entity. Repro: `chat` → ask for a sphere solid mesh.

### Model / geometry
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
- Guardrail + Milestone E are **done & committed** (see top). Remaining:
- **E follow-up — OpenAI/GitHub-Copilot tool adapter (your backup deployment).**
  Same tool registry + handlers; add `openai_tools_chat` + a spec wrapper
  (`{"type":"function","function":{...}}`), route `/ask` by provider. Recipe in
  `MILESTONE_E_HANDOFF.md`.
- Later: add graph lookups (`affected_by`, `uses`) as tools once the graph exists.
- **Live `/ask` test still pending** — needs an Anthropic key (couldn't run from
  the assistant sandbox). Worth a quick manual check.

### `/generate` writes to file + deterministic mesh generation (2026-06-29)
Root cause of the "generation breaks mid-way / dumps cards on screen" problem:
**`/generate` only streams text to stdout — it cannot write files** (unlike
`/edit`/`/save`). So the model has nowhere to put the keyfile but the screen, and
the token limit truncates it. Prompting ("don't show the contents") can't fix this
— it's the only output channel the command has.
- **Fix 1 — `/generate` writes to a file — DONE (awaiting compile).** New form
  `/generate <outfile> <spec>`: shows only the model's plan, writes the complete
  deck (split out of the fenced block) to `<outfile>` (backup if it exists), warns
  if the block wasn't closed (truncation) or `*END` is missing, then **loads the
  file as the current deck** so `/edit`/`/save`/`/validate`/`/query` work on it.
  This also closes the "no way to create a deck from scratch" gap. (chat.rs:
  `generate_to_file`, `split_generated`, `GENERATE_SYSTEM`.) The standalone CLI
  `dyna_rag generate` still streams to stdout (fine for `> file.k` redirection).
  NOTE: still bounded by `max_tokens` (8192) — big meshes still truncate; that's
  Fix 2's job.
- **Fix 2 (the real one) — deterministic mesh/geometry generation.** Don't make
  the LLM emit `*NODE`/`*ELEMENT_*` cards at all; it's the wrong tool (slow,
  token-limited, error-prone, truncates as mesh grows). Instead: LLM reasons +
  picks parameters → a Rust routine expands the mesh deterministically and writes
  the `.k`. Expose as a built-in command (e.g. `/mesh sphere r=100 dx=30
  out=solid_sphere.k`) and/or a `generate_mesh` tool the `/ask` model can call.
  Matches "deterministic first, LLM second"; removes truncation for meshes.

### 🐞 Formatter can't reflow mesh cards; generation widths unchecked (2026-06-29)
Generated `*ELEMENT_SOLID` came out at ~9-char columns (92-col lines > LS-DYNA's
80). Diagnosis:
- **Source:** the LLM emitted wrong widths in `/generate`; we write its text
  verbatim. The YAML schema is correct (EID/PID/N1–N8 all I8 = 80).
- **`/format` can't fix it:** `format.rs` is **card-by-card** and matches a data
  line to ONE card by field count (`realign_data` bails when
  `tokens.len() > widths.len()`). `*ELEMENT_SOLID` packs 10 fields (EID+PID+N1–N8)
  on one physical line, but the YAML splits it into two cards (2 + 8). 10 tokens
  match neither → line returned unchanged. So the formatter no-ops on ALL
  `*NODE`/`*ELEMENT_*` data (correct or not).
- **Why tests didn't catch it:** phase-2 goldens assert Rust formatter == Python
  formatter byte-exact over already-valid `examples/` decks (port parity), NOT
  correction of malformed input; generation output has no correctness test.
Fixes:
1. **Deterministic mesh generator** (Fix 2 above) — correct columns by construction. [OPEN]
2. **Mesh-aware formatter — DONE (awaiting compile).** `format_deck.py` +
   `format.rs` now flatten `*NODE`/`*ELEMENT_*` data lines to per-field fixed
   widths (`_mesh_widths`/`mesh_widths`, mirroring `WIDTH_OVERRIDES`), sized to the
   full line so the slice-mode idempotency check preserves already-valid lines
   (incl. EID/PID running together with no space — a naive split would corrupt
   them). Verified **no change** on all ~111 example decks ≤1 MB (so format
   goldens are untouched) and repairs the malformed sphere. New test
   `format_repairs_malformed_mesh` (fixture `data/fixtures/format_malformed/`).
   Backup `format_deck_bak01.py`.
   ALSO: chat `/format` now **writes back + reloads** (backup kept) instead of
   printing — that was the other half of why the file "stayed wrong" (it never saved).
3. **Auto-validate after `/generate`:** run validate / mesh-aware format on the
   written file; warn on any line > 80 cols so a bad deck never lands silently. [OPEN]

### Frozen + extensible KB — user overlays (idea, 2026-06-29)
Ship the ~2,248-YAML knowledge base **frozen and invisible** to the user (embedded
in the binary, not loose files — closed-source intent), while still letting the
user **extend** any keyword. Mechanism: a user-writable overlay dir (e.g.
`~/.dyna_rag/kb_user/` or configurable) holding per-keyword files named
`<keyword>_user.yaml` (e.g. `NODE_user.yaml` for `*NODE`). At load, the resolver
**merges base (frozen) + user overlay** for that keyword.

Design decisions to settle when we build it:
- **Embedding the base KB.** `include_bytes!`/`rust-embed`/a packed blob baked at
  build time so there are no loose YAMLs to read or tamper with. (Pairs with
  Phase 5 packaging; also lets us drop the on-disk `keyword_yaml/` at runtime.)
- **Merge semantics — the key fork.** Safe default: overlays may **add**
  `notes`, `remarks`, `related`, examples (annotations) but the **card/field
  schema stays authoritative** (frozen), so the deterministic validator/extractor/
  mass code can't be silently broken by an overlay. Optionally allow explicit
  field overrides (to let an expert fix a parser quirk like the fused
  `BEAMDF SHELLDF SOLIDDF` names) — but gate/flag those so it's clear the schema
  was user-modified. Decide: annotations-only vs. full override-with-precedence.
- **Which consumers honor overlays.** (a) vector retrieval — fold user notes into
  the embedding text so they're searchable; (b) `keyword_digest` in LLM prompts;
  (c) validator/extractor schema — only if field overrides are allowed.
- **Discoverability** (KB is invisible). Need: a way to resolve a `*KEYWORD` to its
  canonical filename, and a command to scaffold an empty `<keyword>_user.yaml`
  stub for editing (e.g. `dyna_rag kb-edit *NODE`).
- **Bonus:** this permanently fixes the "`notes:` wiped on every parser regen"
  quirk (see Known parser quirks) — user content lives in separate overlay files
  the parser never touches.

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
- All Rust through Milestone E + command consolidation is **compiled, tested
  green, committed** (committed under the old `/show` name).
- ⏳ The `/show` → `/query` **rename is edited but not yet rebuilt/committed** —
  build + commit next.
- Only functional check left: a **live `/ask`** run with an Anthropic key.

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

## Next up (when you return — agreed order)
1. **(quick)** Live-test `/ask` with an Anthropic key; eyeball the `[tool: …]` calls.
2. **Generation-truncation bug** (see 🐞 above) — likely a small max_tokens / prompt
   fix; high annoyance-to-effort ratio, good warm-up task.
3. Then pick the next big rock (your call):
   - **OpenAI/GitHub-Copilot tool adapter** — unblocks the real laptop deployment.
   - **Reference/dependency graph (Graph-A → B/C/D)** — the impact-analysis vision.
   - **Thin Phase 5** — package a runnable binary to start dogfooding.
   Earlier lean: graph after E; but Copilot adapter is the shortest path to using
   it where it matters. Decide based on whether you want to *deploy* or *deepen*.
