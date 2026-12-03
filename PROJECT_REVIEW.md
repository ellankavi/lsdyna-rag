# PROJECT_REVIEW — flaws, concerns, gaps (2026-07-03)

Full-repo review: Rust (`rust/dyna_rag/src`), Python pipeline, both KBs, vector
store, git state. Ranked by severity; each item has a fix. Implementation plan
at the end. Items already tracked in ROADMAP are only listed where I found new
evidence or new severity.

---

## CRITICAL

### C1. `keyword_yaml2/SET_BEAM.yaml` is a 0-byte file
`*SET_BEAM` is a very common keyword. `find_yaml` hits it as an **exact** match,
so the empty file *shadows* every fallback: validation/digest/explain for
`*SET_BEAM` silently get no schema, and it's absent from the vector store
(3171 embedded vs 3172 files). Root cause is upstream: pydyna's kwd.json entry
or `build_kb_from_pydyna.py` writing an empty doc for it.
**Fix:** make `build_kb_from_pydyna.py` (a) never write a 0-byte/None YAML,
(b) fail loudly listing skipped keywords; regenerate; add a KB sanity check
(see C3). Verify whether other SET_x "bare" names are affected.

### C2. Every record in the vector store has empty `category` → `/search --category` silently returns nothing, and all 3171 embedding texts start with the noise line `* KW (category: )`
`data/vectors.meta.json`: 3171/3171 empty categories. The category filter in
`store.topk` compares `== c` → always false → empty results with no warning.
This is ROADMAP step 2 ("drop category/pages from docs.rs") but the severity is
higher than noted: a **user-visible feature is broken now**, and the embedding
text degradation applies to the *current* vectors.bin.
**Fix:** either derive category from the keyword's first token (MAT, CONTACT,
SET, …) at KB-build time — cheap and restores the filter — or remove the
filter option entirely. Drop the `(category:)`/pages lines from
`build_doc_text` in both `rag.py` and `docs.rs` (keep them byte-identical),
re-embed. Make an empty-filter result print "(no docs in category X)".

### C3. 59% of the new KB has an empty `purpose` (1858/3167)
Old KB: ~25 empty. Purpose is the highest-signal line in the embedding text
and in `keyword_digest` sent to the LLM, so retrieval quality and grounded
answers for most keywords regressed with the KB flip. `merge_our_metadata.py`
covered only 2008 overlaps, and evidently didn't reach doubled/aliased names
(e.g. `NODE_NODE.yaml` has `purpose: ''` even though the old KB has `*NODE`).
**Fix:** extend the merge to resolve old→new via the same resolution rules the
runtime uses (exact, plural, double, alias, prefix), so `*NODE`'s purpose
lands on `NODE_NODE.yaml`, `*SET_PART` on `SET_PART_LIST.yaml`, etc. Then add
a permanent **KB lint** script (`lint_kb.py`): no empty/unparsable files, %
empty purpose, duplicate keywords, width/position consistency per card ≤ 80.
Run it at the end of every KB build. Re-embed after.

### C4. The shipped binary only works when launched from `rust/dyna_rag/`
All defaults are `../../keyword_yaml2`, `../../data` (clap defaults + the
duplicated literal defaults in `main()`'s `unwrap_or`). On the company laptop
(the whole point of the project) a copied binary run from anywhere fails or,
worse, silently finds nothing. There is no env var, no config file, no
exe-relative fallback, and the KB is loose YAML on disk (contradicting the
closed-source intent).
**Fix (near-term):** resolve data/KB dirs in order: explicit flag →
`DYNARAG_HOME` env → directory of the executable → CWD; print which one was
chosen at startup; error early with a clear message if the KB dir is missing.
**Fix (final):** ROADMAP's embed-KB-in-binary (`include_bytes!`/rust-embed) +
`keyword_notes/` overlay. Also deduplicate the `main()` fallback struct — it
will drift from the clap defaults (it nearly has already: it hardcodes
max_tokens 2048).

---

## HIGH

### H1. Truncation is still silent (known bug, several paths)
`llm.rs` discards `stop_reason`/`finish_reason`/`done_reason` in all four
providers, in `read_sse`, and in `anthropic_tools_chat`. Confirmed still
unfixed. Affects plain chat, `/edit` (a truncated JSON block = "no edits"),
`/generate` (partially mitigated by the fence check), and `/ask`.
**Fix:** as specced in ROADMAP — plumb a `StopInfo` out of each reader; on
"length", print the ⚠ notice. Note `/edit`'s hardcoded 4096 and `/generate`'s
hardcoded 8192 should also become configurable.

### H2. Embedding model re-initialized on every query
`embed_query()` calls `make_embedder()` → full fastembed/ONNX init per
`/search`, per chat turn (retrieve_extras), per `/edit`, per `/generate`.
That's seconds of latency and disk churn added to *every* interaction, and a
first-run network download can trigger mid-conversation.
**Fix:** init once (lazy `OnceCell`/`OnceLock` or a field on `ChatSession`)
and reuse. One-line behavioural risk: none — the model is stateless.

### H3. `anthropic_tools_chat` can return an empty answer with no error
If the 8-iteration cap is hit while the model is still requesting tools,
`final_text` is `""` and `/ask` prints an empty line. Also non-streaming: a
long tool loop looks frozen. HTTP client has **no timeout** (reqwest blocking
default) — a stalled connection hangs the REPL forever (applies to all
providers).
**Fix:** set `.timeout()`/`.connect_timeout()` on the client; on loop-cap
exhaustion return an explicit "tool loop did not converge" error; print
tool-loop progress (already partially done via `[tool: …]`).

### H4. Tests validate the retired KB, not the shipping one
`tests_phase3/4/5.rs` pin `keyword_yaml` (old KB); goldens
`explain_prompt_golden`, `model_index_golden`, `embed_golden`,
`retrieval_golden` are old-KB. Runtime defaults are `keyword_yaml2`. So the
green test suite exercises a code path the product no longer uses — the KB
flip is effectively untested end-to-end. (ROADMAP step 2; confirming nothing
has landed yet.)
**Fix:** point tests + golden generators at `keyword_yaml2`, regenerate,
review diffs. Add one test that runs against the *default* dirs the binary
resolves, so tests can't diverge from production defaults again.

### H5. Chat context grows without bound and duplicates retrieval into history
Every turn appends retrieved keyword digests into the stored user message, and
the full system prompt (deck view up to 60k chars + all digests) is resent
every call. Long sessions will hit context limits (silent quality loss, or API
errors) and cost grows quadratically.
**Fix:** keep retrieval extras out of `history` (attach to the outgoing
request only); cap history (drop oldest turns beyond N, or summarize); surface
"(context trimmed)" when it happens.

### H6. 803 MB of example decks are committed to git (repo is 5.5 GB with rust/target)
Concerns: (a) clone/backup weight; (b) **IP/licensing** — if any decks are
company or third-party models, they're now in history permanently, which
collides with the closed-source/commercial intent; (c) `rust/target` 4.2 GB on
disk (ignored, fine, but worth a periodic `cargo clean`).
**Fix:** audit deck provenance. If any are not freely redistributable, rewrite
history (`git filter-repo`) before the repo ever leaves your machine. Consider
Git LFS or an untracked `examples_local/` for big/proprietary decks, keeping a
small curated test set in-repo (the goldens only need those).

---

## MEDIUM

### M1. Both KBs (2248 + 3169 files) are tracked; Python tools disagree on the default
`parse_keyfile.py` defaults to `keyword_yaml` (old), `rag.py`/`format_deck.py`
to `keyword_yaml2`. A `parse_keyfile.py` sanity check now tests a different KB
than the product. ~5,400 tracked YAML files also slow git operations.
**Fix:** single `DEFAULT_KB` constant imported everywhere (Python) mirroring
the Rust default; retire `keyword_yaml/` per ROADMAP step 5 once goldens flip.

### M2. Backup-file clutter is tracked in git
`format_deck_bak01–03.py`, `model_index_ref_bak01–03.py`,
`make_model_goldens_bak01–03.py`, `parse_lsdyna_keywords.py.bak`,
`merge_divergence_report.txt` (104 KB). Git *is* the backup.
**Fix:** delete them (git keeps history); add `*_bak[0-9][0-9].*` to
.gitignore. Same for `test/dyna_sls_rope.key.bak`.

### M3. One env var `DYNARAG_API_KEY` for all providers
Switching `/provider anthropic` → `/provider openai` mid-session reuses
whatever key is in the env — wrong key sent to the wrong vendor (harmless but
confusing 401s; mild leak-adjacent smell).
**Fix:** prefer provider-specific vars (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
`GEMINI_API_KEY`) with `DYNARAG_API_KEY` as fallback; re-resolve on
`/provider`.

### M4. `load_store` panics on a truncated/corrupt `vectors.bin`
Direct slicing with no length checks (`bin[o..o+4]`, row loop) → index panic
instead of an error message. A half-written file (interrupted build) bricks
every command that touches the store.
**Fix:** validate `bin.len() == 16 + count*dim*4` after the header; `bail!`
with "rebuild with `build`" guidance. Write to a temp file + rename in
`write_store` for atomicity.

### M5. Prompt-injection surface: deck contents go into the system prompt
Deck comments/titles are user-file text pasted into grounding. A malicious or
merely weird deck (`$ IGNORE PREVIOUS INSTRUCTIONS…`) can steer answers, and
`/edit` acts on model output (mitigated by preview+confirm — keep that
mandatory). Low likelihood on a personal tool, higher if colleagues feed it
arbitrary decks.
**Fix:** wrap deck excerpts in clearly delimited fences with a "data, not
instructions" note; never auto-apply edits without the confirm step (already
true — add a test so it stays true).

### M6. Google/OpenAI stream extractors take only the first part/choice
`parts[0]` (Gemini) and `choices[0]` — multi-part deltas are dropped; Gemini
also occasionally emits multiple parts per event. Minor today, silent text
loss when it happens.
**Fix:** iterate all parts; join.

### M7. `/format`+`/edit` backups cap at `_bak99` then silently overwrite
`next_backup_path` falls through to `_bak99` and `save_deck` overwrites it.
Edge case, but the function exists precisely to never lose data.
**Fix:** timestamp suffix fallback instead of reuse.

### M8. `deck_eol` round-trip inconsistency
`load_deck` normalizes CRLF and remembers it, but `reground()` re-parses text
joined with the *original* EOL while `parse_keyfile_text` re-normalizes —
harmless now, but `deck_view` line numbers vs `/edit` anchors depend on two
code paths staying aligned. A CRLF deck edited and saved keeps CRLF (good) but
any future code that splits on `'\n'` only will mis-index.
**Fix:** store lines + EOL, always join with `'\n'` for parsing, only apply
EOL at save time (single choke point).

## LOW

- **L1.** `cmd_validate` uses `process::exit(1)` (skips destructors) — return a
  code instead.
- **L2.** `default_model` pins `claude-sonnet-4-6`, `gpt-4o`, `llama3.1` —
  models age; move to a single table at top of `llm.rs` with a comment, and
  print the resolved model at startup (already done via status — fine).
- **L3.** `requirements.txt` has no upper bounds and still requires `chromadb`
  even though the Rust path doesn't need it; split runtime vs pipeline deps.
- **L4.** Licensing for the closed-source binary: pydyna (MIT) NOTICE must
  ship with distributed binaries; fastembed (Apache-2.0), all-MiniLM-L6-v2
  (Apache-2.0), rustyline (MIT) likewise need attribution. Already a ROADMAP
  Phase-5 item — keep NOTICE.md aggregation as a build artifact.
- **L5.** Docs sprawl: 15+ top-level .md files with overlapping status
  (PROJECT_STATUS, PHASE*_*, MODEL_INDEX_PLAN, handoffs). ROADMAP already
  supersedes them — move superseded ones to `docs/archive/`.
- **L6.** `.abacusai/` directory tracked? (present at repo root — verify it's
  intentional; looks like tool droppings.)

---

## What's in good shape (for balance)
Deterministic-first architecture (model index + tools, LLM phrasing only);
byte-exact port discipline with goldens; `/edit` preview+confirm+backup flow;
provider-agnostic LLM layer without vendor SDKs; the pydyna KB move itself
(authoritative widths/positions/options) is the right call; ROADMAP hygiene is
genuinely excellent.

---

# Remediation plan

Grouped so each phase ends in a state you can compile, test, and commit.
Division of labor per our workflow: **I do Python + Rust edits and validate in
Python; you compile Rust and run git.**

### Phase R1 — KB integrity (fixes C1, C3, part of C2) — Python only, no compile
1. `lint_kb.py`: empty/unparsable files, empty-purpose %, per-card width sanity,
   duplicate keywords. Wire into the end of `build_kb_from_pydyna.py`.
2. Fix the SET_BEAM 0-byte write; regenerate `keyword_yaml2/`.
3. Extend `merge_our_metadata.py` to resolve old→new names with the runtime's
   resolution rules (exact/plural/double/alias/prefix); rerun; target
   empty-purpose ≲ 15%.
4. Derive `category` from keyword first token at build time (restores
   `--category`).
   **You:** eyeball the lint report; commit.

### Phase R2 — vectors + goldens consistency (C2 rest, H4) — needs your compile
1. Drop `(category:)`/pages noise from `build_doc_text` in `rag.py` **and**
   `docs.rs` (keep byte-identical); keep derived category in metadata for the
   filter.
2. Flip `tests_phase3/4/5.rs` + golden generators to `keyword_yaml2`;
   regenerate all goldens; align `parse_keyfile.py` default (M1).
3. **You:** `cargo build --release && cargo test`, `dyna_rag build` to
   re-embed, spot-check `/search` (incl. `--category MAT`), commit.

### Phase R3 — runtime robustness (C4, H1, H2, H3, M3, M4, M6, M7) — one Rust PR
1. Path resolution: flag → `DYNARAG_HOME` → exe-dir → CWD; startup banner;
   dedupe `main()` defaults.
2. Truncation surfacing (`StopInfo` through all providers + tool loop).
3. Shared lazy embedder.
4. HTTP timeouts; tool-loop exhaustion error; provider-specific key vars;
   store bounds-check + atomic write; multi-part SSE; backup fallback.
   **You:** compile, `cargo test`, a live `/ask` + `/search` smoke, commit.
   (This also clears ROADMAP "Next up" item 2 and the live-`/ask` debt.)

### Phase R4 — repo hygiene (H6, M2, L5, L6) — mostly your git calls
1. I audit `examples/` provenance and produce a keep/relocate list + exact
   `git filter-repo`/LFS commands; delete `*_bak*` clutter; archive stale docs.
2. **You:** run the history rewrite (only worth it before the repo is ever
   pushed anywhere shared) and commit.

### Phase R5 — continue ROADMAP proper
With the above landed, the existing ROADMAP order stands: options-based
validation (step 3) → retire WIDTH_OVERRIDES (step 4) → old-KB retirement
(step 5) → deterministic mesh gen → embedded-KB packaging (fixes C4
permanently) → Phase 5 thin packaging with the L4 license NOTICE.

### Suggested sequencing
R1 (today, no compile needed) → R2+R3 as your next compile session (one
build/test cycle covers both) → R4 whenever, before any push → R5 as planned.
