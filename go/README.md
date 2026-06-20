# go/ — Go port of the dyna_rag runtime

Compiled, single-binary, closed-source terminal tool. One of two parallel ports
(see `../rust/`); both implement the same spec against `../data/` so they can be
compared. Go is the more readable of the two — useful while you learn.

## Status

Scaffold only. Implementation follows the phases in `../PORTING_PLAN.md`.

## Planned packages

- `onnxruntime_go` — run all-MiniLM-L6-v2 (ships the ORT shared lib alongside
  the binary; the one ergonomic cost vs Rust).
- `gopkg.in/yaml.v3` — load the keyword YAML knowledge base.
- `net/http` — streaming calls to Ollama / OpenAI / Anthropic / Google.
- `embed` (stdlib) — bake `keyword_yaml/` + `vectors.bin` into the binary.

## Build (once implemented)

```bash
go build -o bin/dyna_rag ./cmd/dyna_rag
go test ./...                  # golden tests vs Python reference
```
