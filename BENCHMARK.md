# Rust vs Go — speed benchmark

A `bench` subcommand in each port times the core operations with an **identical
workload** (same decks, same deterministic query vectors), so the numbers are
directly comparable. Timing is done *inside* the program, so process-startup
overhead is excluded.

## Run it

Build optimized binaries first, then run each `bench` a couple of times (take
the best run — the first may include cold caches):

```bash
# Rust (must be --release; debug builds are much slower and not representative)
cd rust/dyna_rag
cargo build --release
./target/release/dyna_rag bench

# Go (go build is optimized by default)
cd ../../go/dyna_rag
go build -o bin/dyna_rag .
./bin/dyna_rag bench
```

Both default to `../../examples`, `../../data`, `../../keyword_yaml`, so run
them from their own directories. Requires `data/vectors.bin` (run `build` once)
and, for the embedding pass, the model available to each port.

Flags: `--reps` (parse/validate/format repeats, default 20), `--queries`
(search scan count, default 2000), `--embed-n` (default 256), `--no-embed`
(skip the model pass for a quick CPU-only comparison).

## What each row measures

| Row | What it stresses | Language-dependent? |
|---|---|---|
| `parse+validate` | file I/O + string parsing + YAML lookup + type checks | **Yes** — pure language/runtime |
| `format` | string slicing + column realignment | **Yes** — pure language/runtime |
| `search topk(k=5)` | brute-force dot-product scan over ~2,248×384 floats | **Yes** — tight numeric loop |
| `embed` | ONNX inference of all-MiniLM-L6-v2 | **Mostly not** — both call the same ONNX C runtime; differences here reflect the embedding *library's* threading, not the language |

The fair language-vs-language comparison is the first three rows. `embed`
matters for real-world `build`/query latency, but don't read it as "Rust vs Go"
— read it as "fastembed (Rust, multi-threaded) vs our onnxruntime_go wrapper".

## How to decide

Combine the numbers with the other two factors:

- **Correctness vs Python:** already a tie — both ports match Python byte-for-byte
  on validate/format/prompts, and produce identical retrieval scores. Neither is
  "closer."
- **Maintainability (my assessment):** Rust is the better fit for the
  closed-source *single self-contained binary* goal (Go must ship
  `libonnxruntime` alongside) and had a far smoother embedding path. Go is more
  readable and easier to learn/extend yourself. Pick based on whether the
  priority is the cleanest deliverable (Rust) or your own day-to-day
  approachability (Go).

If the speed rows are close (likely), maintainability/packaging should be the
deciding vote, not raw speed.

## After running

Paste both tables back and I'll summarize the head-to-head and we'll pick one
language to carry into Phase 4 (the chat REPL) — built once, not twice.
