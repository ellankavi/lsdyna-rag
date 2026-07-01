# dyna_rag — session log (compacted)

Running, compacted record of work sessions so a fresh session can rebuild context
fast. Newest first. The live status/next-steps list is **ROADMAP.md** (read that
first); this is the narrative + decisions behind it.

---

## Session 2026-06-28 → 06-29

Goal of the arc: extend the model index (what *this* deck contains) and the LLM
layer, all as the Rust port `rust/dyna_rag/`.

### Shipped (all compiled, tested green, committed)
- **Milestone C — includes.** Resolve `*INCLUDE` / `*INCLUDE_TRANSFORM`: apply
  IDxOFF offsets, parse `*DEFINE_TRANSFORMATION`, build the include tree, warn +
  continue on missing files. **+ Task #40**: card-2 extraction (section `T1`,
  fuller `*MAT_` props). INCLUDE_TRANSFORM card layout is **hardcoded** — its YAML
  is a parser artifact (fused names).
- **Milestone D1 — geometry I.** Bounding box from `*NODE` (raw coords; transforms
  intentionally not applied) + per-part element counts (IDPOFF-applied).
- **Milestone D2 — geometry II / mass.** Element→node connectivity, **exact
  per-part node count** (closed the gap where the LLM was *guessing* node counts),
  and **estimated mass**: shell = area×thickness×ρ, solid = hex-6tet volume×ρ,
  beam = length×A×ρ, `*ELEMENT_MASS` lumped. Honors `*ELEMENT_SHELL_THICKNESS` /
  nodal thickness, else section `T1`. Elements missing data → counted
  "unsupported" (never silently wrong). Geometry formulas smoke-tested on unit
  shapes (unit cube vol = 1, etc.) and a hand-checked fixture.
- **Anti-guessing guardrail.** Chat grounding now states the model index is exact
  and forbids extrapolating any absent number.
- **Milestone E — tool-calling.** `/ask <q>` runs an Anthropic tool-use loop;
  the model calls deterministic tools (`tools.rs`) to fetch exact index data and
  answers from results. Tools: get_counts, list_parts, get_part, get_material,
  get_section, get_bounding_box, get_mass, list_includes. Handlers are pure
  functions of `ModelIndex` → **unit-tested offline** (`tests_phase5.rs`); the
  Anthropic wire loop lives in `llm.rs` behind a generic dispatch closure.
- **REPL UX (rustyline).** History, arrow-keys, Tab-completion of commands +
  `/query` topics + `/load`/`/save` paths; **List**-mode completion (fixed the
  Circular-mode "Tab reverts to original / won't descend into dirs" issue).
- **Command consolidation.** Seven inspection commands folded into one
  deterministic `/query [summary|parts|part <id>|materials|mat <id>|sections|
  includes|bbox|mass]` (no LLM, offline-capable). `/ask` is the NL layer.

### Key decisions (so we don't relitigate)
- **Deterministic first, LLM second.** Index/tools produce exact facts; the LLM
  only phrases them. `/query` (instant, offline, no key) kept alongside `/ask`
  precisely because the company laptop may lack a reachable LLM.
- **Mass coverage = all element types, graceful N/A.** Wrong mass is worse than
  none → unsupported elements are counted and excluded, beam area is approximate
  (CST-dependent), reported as an estimate.
- **Anthropic first for tool-calling; GitHub Copilot (OpenAI-compatible) is the
  real backup deployment** → next adapter is `openai_tools_chat` + a spec wrapper,
  reusing the same handlers.
- **Big idea captured: reference/dependency graph** (entities as vertices, ID refs
  as typed + reverse edges) for impact analysis. Insights: *sets are the
  connective tissue*; *keep the mesh out of the graph*; *flag-dependent refs are
  the real cost*. See ROADMAP "Reference / dependency graph".

### Workflow constraints (still true)
- Assistant **cannot compile Rust** (sandbox = pip-only network). Pattern: validate
  logic in Python against real `examples/` decks → golden fixtures → port to Rust →
  **user** runs `cargo build`/`cargo test`. Golden parity is numeric (mass uses
  epsilon). User runs all git (sandbox leaves stale `.git/*.lock`; `rm -f` them).
- Python files at repo root are now build-time reference + golden generators;
  backups made as `*_bak0N.py` before edits (kept local, not committed).

### Stopped here / open
- 🐞 **Generation truncates.** Asking chat for a "simple solid mesh of a sphere"
  streamed node/element enumeration then stopped mid-token (`… n8=`). Almost
  certainly **max_tokens cutoff** (model narrates every entity). Fix next time:
  raise max_tokens for `/generate` + chat, and/or steer the prompt to emit compact
  `*NODE`/`*ELEMENT_SOLID` blocks (or a parametric generator) rather than narrating
  each entity; detect `stop_reason == "length"` and warn/offer to continue.
- Live `/ask` not yet exercised against a real Anthropic key (sandbox can't).
- Handoff docs (`MILESTONE_*_HANDOFF.md`) still show old `/parts`,`/bbox` examples;
  cosmetic, update if desired.

Per-milestone detail: `MILESTONE_C_HANDOFF.md`, `MILESTONE_D_HANDOFF.md`,
`MILESTONE_D2_HANDOFF.md`, `MILESTONE_E_HANDOFF.md`.
