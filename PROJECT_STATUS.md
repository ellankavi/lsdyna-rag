# dyna_rag — project status (resume here)

## Goal
Convert the Python LS-DYNA keyword RAG into a **compiled, closed-source, single
binary**. **Rust was chosen** (see BENCHMARK.md); the Go port was built, reached
parity, then **retired** (cleaner single-binary packaging, no cgo/onnxruntime
DLL, and a macOS launch-signing footgun). The Python files at the repo root are
now only the **build-time pipeline** + golden-fixture generators.

## Where the code is
- `rust/dyna_rag/` — the Rust crate (the deliverable).
- `keyword_yaml/` — ~2,248 keyword YAML docs (corpus, in git).
- `data/` — `vectors.bin` (gitignored, regen via `build`), `vectors.meta.json`,
  and `data/fixtures/` golden files.
- `examples/` — ~127 test decks.

## Phases done (all in Rust, golden-tested vs Python)
- **0** de-risk: embedder identical to Chroma; dropped ChromaDB for flat
  `vectors.bin` + brute-force cosine.
- **1** retrieval: `build` (re-embed corpus with fastembed all-MiniLM-L6-v2),
  `search`.
- **2** deck layer: `validate`, `format` — byte-exact vs Python over 112 decks.
- **3** LLM: `explain`, `generate`; provider-agnostic streaming HTTP client
  (ollama / openai / anthropic / google / custom), no SDKs. Multi-turn capable.
- **4** terminal: `chat` REPL (conversation memory), `/edit` (LLM line-edits +
  backup-and-save), `/save`, and the **Model Index milestone B** (parts /
  materials / sections / counts, single-file) with `/summary /parts /part
  /materials /mat`. Also a `bench` command.

## CLI commands
`build`, `search`, `validate`, `format`, `explain`, `generate`, `chat`, `bench`.
Chat slash-commands: `/load /summary /parts /part /materials /mat /search
/validate /format /edit /save /generate /provider /llm-model /clear /status
/help /quit`.

## Tests (run `cargo test` in rust/dyna_rag)
- phase2: validate + format + second-pass vs Python goldens.
- phase3: explain prompt vs Python golden.
- phase4: model index vs Python golden (`data/fixtures/model_index_golden.json`).
Python references that generate goldens: `make_phase2_goldens.py`,
`make_phase3_goldens.py`, `model_index_ref.py` + `make_model_goldens.py`.

## Operating constraints / gotchas
- The assistant's sandbox **cannot compile Rust** (no toolchain, network = pip
  only). User runs `cargo build`/`cargo test`; assistant validates logic in
  Python first, then ports.
- The repo folder is mounted such that git **write** ops from the sandbox leave
  a stale lock — user runs git; if "index.lock"/"HEAD.lock" errors:
  `rm -f .git/*.lock`.
- `data/vectors.bin` + the fastembed model cache are gitignored; a fresh clone
  runs `build` once (downloads ~90 MB model via fastembed).

## ⚠️ Uncommitted as of this checkpoint
A lot is uncommitted: Phase 3/4 Rust (`llm.rs` multi-turn, `chat.rs`,
`explain.rs` edit prompt, `model.rs`, `tests_phase3/4.rs`, command wiring), the
`/llm-model` rename, plan docs (`PHASE3_PLAN`, `MODEL_INDEX_PLAN`,
`PROJECT_STATUS`, `BENCHMARK`), `INSTALLATION.md` (Rust-only) update, the model
fixtures + python refs, and the **Go removal**. To commit:
```
cd ~/Documents/dynalm_rag
rm -f .git/*.lock
git rm -r go/ 2>/dev/null; rm -rf go/        # if not already removed
git add -A
git commit -m "Rust: phases 3-4 (LLM, chat, edit/save, model index); retire Go"
```

## Pending verification
User has NOT yet confirmed `cargo build`/`cargo test` is green for the latest
batch (model index + chat edits + `/llm-model` rename). First action next
session: build, run tests, paste any errors.

## Next up
- **Milestone C** — resolve `*INCLUDE` / `*INCLUDE_TRANSFORM` (apply IDxOFF
  offsets + `*DEFINE_TRANSFORMATION`) so a master deck (e.g. Contact_Overview
  `main.k`) pulls parts/mesh from included files. See `MODEL_INDEX_PLAN.md`.
- **Task #40** — multi-card property extraction (section thickness T1, full
  material cards). Bundle with C (same extraction code).
- Later: milestone D (geometry/mesh, bbox, mass), E (LLM tool-calling),
  then **Phase 5** (package single binary incl. Windows; dependency + model
  license audit; the license you choose).
