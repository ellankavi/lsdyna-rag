# KB Migration — Session Handoff (2026-07-02, overnight)

Executed the Python side of the pydyna KB migration (FORMATTER_NOTES.md steps 1–5)
autonomously. Everything below is built + tested. **Nothing has been committed** —
git and the Rust port are left for you.

## What was done

1. **Vendored latest pydyna** → `third_party/pydyna/`
   (`kwd.json`, `manifest.json`, `additional-cards.json`, `LICENSE`, `NOTICE.md`).
   Pinned commit `591617659061978cefd3ee3faeec3d1ea9c62591` (latest `main`, MIT).
   `NOTICE.md` documents the one-command refresh procedure.

2. **Built `build_kb_from_pydyna.py`** → generates `keyword_yaml2/`.
   - 3,168 keywords, 10,519 cards, 60,294 fields.
   - 5,796 fields carry enumerated `options`; 8,133 carry a resolved `link`.
   - New per-field data: `position` (exact start column), `options`, `link`.
   - **No `category`, no `pages`, no `notes`** in the base (per decisions).
   - Link-id → keyword resolution uses pydyna's own documented `LinkIdentity`
     table; undocumented/negative ids are left unresolved (not guessed), and
     `related` is additionally mined from `*KEYWORD` mentions in help text.
   - 12 keys with `/` or `(ten nodes format)` are sanitized for filenames;
     mapping saved in `keyword_yaml2/filename_map.json` (true name stays in
     the `keyword:` field).

3. **Merged our human metadata** (`merge_our_metadata.py`): pasted
   `purpose`/`remarks`/`related` from old `keyword_yaml/` onto the base.
   - 2,008 overlapping keywords; 46 purposes + 33 remarks + 40 related merged.
   - `source:` flips to `pydyna+manual` where anything was added.
   - **714 card-1 field-name divergences** logged to
     `merge_divergence_report.txt` (~36%, as predicted; pydyna is generally the
     more correct side — worth eyeballing a handful).

4. **Notes overlay** (`notes_overlay.py`): the 2 user-authored notes extracted
   to `keyword_notes/`. `apply_overlay(doc)` merges overlay onto a base doc at
   read time (notes attached, overlay remarks appended). Regeneration never
   touches `keyword_notes/`. Round-trip verified.

5. **Coverage audit** (against all 141 example decks):

   | KB | decks fully resolved | notes |
   |----|---------------------|-------|
   | old `keyword_yaml/` | 123 / 141 | misses: CONTROL_DAMPING, IGA, DUALCESE |
   | new `keyword_yaml2/` (raw) | 33 / 141 | regressions on base-name conventions |
   | new + thin alias layer | **128 / 141** | beats old KB |

   The new KB **closes every documented gap** (CONTROL_DAMPING, all IGA, most
   DUALCESE). The raw 33/141 is NOT a KB defect — it's a `find_yaml` resolution
   issue from pydyna's naming conventions (see below).

## The one real follow-up: base-keyword resolution (`find_yaml`)

pydyna names some base keywords differently than decks write them:
- **Doubled-name bases:** `*HOURGLASS`→`HOURGLASS_HOURGLASS`,
  `*KEYWORD`→`KEYWORD_KEYWORD`, `*PARAMETER`→`PARAMETER_PARAMETER`.
- **Bases stored only as option variants:** `*SET_PART`→`SET_PART_LIST`,
  `*SET_NODE`→`SET_NODE_LIST`, and `*PART`/`*NODE`/`*INCLUDE` (base card lives
  under a variant, no bare entry).

A thin alias map (validated in the audit) recovers 128/141. This is step 6 of
FORMATTER_NOTES ("rewire `find_yaml`"). It touches both Python and Rust, so I
left it for a working session with you rather than guessing at it overnight.
Remaining misses after aliasing are genuine edge cases: a `*KEYWORD_ID`
variant, DUALCESE chemistry absent from the provided data, a `*PARTS` typo,
`*PART_UNKNOWN`, `*HOURGLASS_TITLE`.

## New files (review, then you commit)
- `build_kb_from_pydyna.py`, `merge_our_metadata.py`, `notes_overlay.py`
- `third_party/pydyna/*`  (vendored, ~19 MB)
- `keyword_yaml2/`  (3,168 YAML + `filename_map.json`)  — the new KB
- `keyword_notes/`  (2 overlay files)
- `merge_divergence_report.txt`

## Cleanup for you (sandbox can't unlink on the mount)
Delete 4 stale files from a crashed first run (superseded by sanitized names):
```
keyword_yaml2/ELEMENT_SOLID (ten nodes format).yaml
keyword_yaml2/ELEMENT_SOLID_DOF (ten nodes format).yaml
keyword_yaml2/ELEMENT_SOLID_ORTHO (ten nodes format).yaml
keyword_yaml2/ELEMENT_SOLID_ORTHO_DOF (ten nodes format).yaml
```

## Suggested next steps (not started)
- Finalize the `find_yaml` alias rules (Python first, then port to Rust).
- Re-embed the vector DB from the richer text (purpose + per-field help +
  options) — `build_vectordb.py` / `rag.py` embedding text (step 6).
- Validator: type-check across ALL cards using `position`/`width`, and validate
  enumerated fields against `options` (new capability).
- Formatter: use `position`/`width` from schema; retire `WIDTH_OVERRIDES` +
  mesh-width hacks (step 6 — the big payoff).
- When happy, swap consumers from `keyword_yaml/` → `keyword_yaml2/`, regolden,
  run tests, port to Rust (you compile), commit.
