# dyna-rag

Ask questions about LS-DYNA input decks and get answers grounded in the keyword
manual. Pure Python.

The knowledge base is one YAML file per LS-DYNA keyword. The default KB,
`keyword_yaml2/` (~3,170 keywords), is generated from Ansys pydyna's `kwd.json`
and carries exact field positions, widths, defaults and allowed values. A
ChromaDB vector store on top of it gives semantic keyword search.

## Quickstart

```bash
pip install -r requirements.txt

python build_vectordb.py                                   # one-time, ~1–2 min on CPU
python query_vectordb.py "elastic plastic strain rate" -k 5

python parse_keyfile.py   examples/<deck>.k                # list keywords + matched YAMLs
python validate_deck.py   examples/<deck>.k                # lint the deck
python format_deck.py     examples/<deck>.k                # realign $# column rulers
python model_index_ref.py examples/<deck>.k                # parts, materials, sections, mass

export DYNARAG_PROVIDER=anthropic DYNARAG_API_KEY=sk-ant-...
python explain_deck.py examples/<deck>.k "what is being simulated?"
```

See [INSTALLATION.md](INSTALLATION.md) for setup details and LLM providers.

## File layout

| Path | Purpose |
|---|---|
| `keyword_yaml2/` | Default KB, built from pydyna by `build_kb_from_pydyna.py` |
| `keyword_yaml/` | Older KB parsed from the R12 PDFs (`parse_lsdyna_keywords.py`) |
| `keyword_notes/` | Your own notes per keyword, merged on read (`notes_overlay.py`) |
| `third_party/pydyna/` | Vendored pydyna `kwd.json` (MIT) |
| `rag.py` | KB + vector search (`KnowledgeBase`, `build`, `query`, `load_yaml`) |
| `build_vectordb.py` / `query_vectordb.py` | Build / query the vector store in `vectordb/` |
| `parse_keyfile.py` / `deck.py` | Parse `.k`/`.key`/`.inc` decks; `Deck` wrapper |
| `validate_deck.py` | Type-check deck cards against the KB |
| `format_deck.py` | Realign `$#` comment rulers over the data columns |
| `model_index_ref.py` | Model index: includes/transforms, parts, materials, geometry, mass |
| `explain_deck.py` / `llm_client.py` | Grounded LLM explainer, multi-provider client |
| `extension_api.py` | JSON CLI used by the VS Code extension |
| `lint_kb.py` | Sanity checks for the generated KB |
| `audit_examples.py` / `summarize_examples.py` | Coverage report / summaries over `examples/` |
| `merge_our_metadata.py` | Merges purpose/remarks/related from the old KB into the new one |
| `tests/` | Formatter + validator tests, include-test fixture |
| `examples/` | Real decks used for testing |
| `docs/archive_rust_port/` | Notes from the retired Rust port (history only) |

## Tests

```bash
python tests/formatter/test_formatter.py
python tests/formatter/test_validate.py
python tests/formatter/run_harness.py
```
