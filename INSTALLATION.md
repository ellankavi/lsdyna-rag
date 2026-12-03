# Installation — dyna_rag (Python)

## 1. Python environment

Python 3.9+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` includes all four LLM SDKs. If you only use one provider you
can skip the others — only `chromadb` and `pyyaml` are required for search,
validation, formatting and the model index.

On Windows, set `PYTHONUTF8=1` so YAML/deck files are read as UTF-8.

## 2. Build the vector store

```bash
python build_vectordb.py
```

This embeds every YAML in `keyword_yaml2/` into `vectordb/` (wiped and rebuilt
each run). The first run downloads the `all-MiniLM-L6-v2` ONNX model (~80 MB)
into `~/.cache/chroma/onnx_models/`. Re-run it whenever the KB changes.

## 3. LLM settings (only for `explain_deck.py`)

| Env var | Meaning |
|---|---|
| `DYNARAG_PROVIDER` | `anthropic` \| `openai` \| `google` \| `ollama` (default `anthropic`) |
| `DYNARAG_MODEL` | model id; each provider has a default |
| `DYNARAG_API_KEY` | API key (not needed for `ollama`) |
| `DYNARAG_BASE_URL` | optional endpoint override, e.g. a local Ollama host |

The same settings are available as `--provider` / `--model` flags.
`--show-prompt` prints the assembled prompt without calling any API.

## 4. Rebuilding the KB (maintainers only)

```bash
python build_kb_from_pydyna.py     # third_party/pydyna/kwd.json -> keyword_yaml2/
python merge_our_metadata.py       # add purpose/remarks/related from keyword_yaml/
python lint_kb.py                  # sanity check
python build_vectordb.py           # re-embed
```

`third_party/pydyna/NOTICE.md` explains how to refresh the vendored `kwd.json`.
