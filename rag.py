"""Vector DB layer for the LS-DYNA YAML knowledge base.

Backed by ChromaDB (persistent on disk) and Chroma's bundled ONNX
MiniLM-L6-v2 embedder — same model as sentence-transformers but ships
with chromadb and has no torch/transformers dependency. One document per
YAML keyword file.

The embedded text is a compact summary (keyword name, category, purpose,
remarks, related, field names) — enough for semantic recall without
overloading short-context embedders. The full YAML is reloaded from disk
on retrieval, so the DB stays small and stays in sync with `keyword_yaml/`
across regenerations as long as filenames are stable.
"""

from __future__ import annotations

import functools
import os
from pathlib import Path
from typing import Iterable

import chromadb
import yaml
from chromadb.utils import embedding_functions

YAML_DIR = "keyword_yaml2"   # pydyna-derived KB is now the default (see FORMATTER_NOTES.md)
DB_DIR = os.environ.get("DYNARAG_VECTORDB_DIR") or "vectordb"
COLLECTION = "lsdyna_keywords"
EMBED_MODEL = "onnx-all-MiniLM-L6-v2"


def _client():
    return chromadb.PersistentClient(path=DB_DIR)


def _embedder():
    return embedding_functions.ONNXMiniLM_L6_V2()


def get_collection(create: bool = False):
    client = _client()
    if create:
        try:
            client.delete_collection(COLLECTION)
        except Exception:
            pass
        return client.create_collection(COLLECTION, embedding_function=_embedder())
    return client.get_collection(COLLECTION, embedding_function=_embedder())


# ---------------------------------------------------------------------------
# Document construction
# ---------------------------------------------------------------------------

def _field_names(cards) -> list[str]:
    names = []
    for card in cards or []:
        for f in card.get("fields", []) or []:
            n = f.get("name")
            if n:
                names.append(n)
    return names


def build_doc_text(data: dict) -> str:
    """Build the embeddable text blob for a YAML keyword doc."""
    parts = []
    kw = data.get("keyword", "")
    # Only the keyword name — the old "(category: )" suffix embedded a noise line
    # (categories were empty), degrading every vector. Category still lives in the
    # store metadata (docs.rs Record.category) for the --category filter.
    parts.append(kw)

    purpose = (data.get("purpose") or "").strip()
    if purpose:
        parts.append(f"Purpose: {purpose}")

    remarks = (data.get("remarks") or "").strip()
    if remarks:
        # Truncate very long remarks — embedders cap around 256-512 tokens.
        parts.append(f"Remarks: {remarks[:1500]}")

    related = data.get("related") or []
    if related:
        parts.append("Related: " + ", ".join(related))

    fnames = _field_names(data.get("cards"))
    if fnames:
        parts.append("Fields: " + " ".join(fnames))

    notes = (data.get("notes") or "").strip()
    if notes:
        parts.append(f"Notes: {notes}")

    return "\n".join(parts)


def iter_yaml_docs(yaml_dir: str = YAML_DIR) -> Iterable[tuple[str, dict]]:
    """Yield (filename, parsed_yaml) for every YAML in the corpus."""
    for path in sorted(Path(yaml_dir).glob("*.yaml")):
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except Exception as e:
            print(f"  skipping {path.name}: {e}")
            continue
        if not isinstance(data, dict):
            continue
        yield path.name, data


# ---------------------------------------------------------------------------
# Build & query
# ---------------------------------------------------------------------------

def build(yaml_dir: str = YAML_DIR, batch_size: int = 256) -> int:
    """(Re)build the vector DB from scratch. Returns count of docs added."""
    coll = get_collection(create=True)

    ids: list[str] = []
    docs: list[str] = []
    metas: list[dict] = []

    def flush():
        if not ids:
            return
        coll.add(ids=ids, documents=docs, metadatas=metas)
        ids.clear(); docs.clear(); metas.clear()

    n = 0
    for fname, data in iter_yaml_docs(yaml_dir):
        kw = data.get("keyword", "")
        if not kw:
            continue
        text = build_doc_text(data)
        meta = {
            "keyword": kw,
            "category": data.get("category", "") or "",
            "filename": fname,
            "pages": ",".join(str(p) for p in (data.get("pages") or [])),
        }
        ids.append(kw)
        docs.append(text)
        metas.append(meta)
        n += 1
        if len(ids) >= batch_size:
            flush()
            print(f"  embedded {n} docs...")
    flush()
    return n


def query(text: str, k: int = 5, category: str | None = None) -> list[dict]:
    """Return top-k YAML-doc hits for a free-text query.

    Each hit: {keyword, category, filename, distance, snippet, yaml_path}.
    """
    coll = get_collection()
    where = {"category": category} if category else None
    res = coll.query(query_texts=[text], n_results=k, where=where)
    out = []
    for kw, meta, dist, doc in zip(
        res["ids"][0], res["metadatas"][0], res["distances"][0], res["documents"][0]
    ):
        out.append({
            "keyword": kw,
            "category": meta.get("category", ""),
            "filename": meta.get("filename", ""),
            "distance": dist,
            "snippet": doc[:300],
            "yaml_path": os.path.join(YAML_DIR, meta.get("filename", "")),
        })
    return out


@functools.lru_cache(maxsize=4096)
def load_yaml(path: str) -> dict:
    """Load and cache a YAML file. Return empty dict for empty/invalid files."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ---------------------------------------------------------------------------
# Knowledge base façade
# ---------------------------------------------------------------------------

class KnowledgeBase:
    """Unified access layer for the LS-DYNA YAML corpus + vector DB.

    Wraps three previously separate concerns:
      - filename resolution (``find_yaml`` in parse_keyfile)
      - YAML loading (``load_yaml``)
      - semantic vector search (``query``)

    Callers configure once and pass a single object around — useful when
    you want a non-default yaml_dir (e.g. running tests against a fixture
    corpus) or to inject a different KB into a Deck for analysis.

    Typical use::

        kb = KnowledgeBase()
        data = kb.get("*MAT_ELASTIC")          # full YAML doc, or None
        hits = kb.search("hourglass control")  # top-k vector hits
        if "*CONTROL_TIMESTEP" in kb: ...
    """

    def __init__(self, yaml_dir: str = YAML_DIR):
        self.yaml_dir = yaml_dir

    def path_for(self, keyword: str) -> str | None:
        """Resolve a *KEYWORD reference to a YAML filename in this KB.

        Returns None if no YAML matches (after singular/plural and prefix
        fallbacks). See ``parse_keyfile.find_yaml`` for the lookup order.
        """
        # Lazy import keeps rag.py free of a parse_keyfile dependency at
        # module-load time (parse_keyfile is the lower-level module).
        from parse_keyfile import find_yaml
        return find_yaml(keyword, self.yaml_dir)

    def get(self, keyword: str) -> dict | None:
        """Return the parsed YAML doc for `keyword`, or None if absent."""
        path = self.path_for(keyword)
        return load_yaml(path) if path else None

    def search(self, text: str, k: int = 5,
               category: str | None = None) -> list[dict]:
        """Semantic vector search. Hit format matches ``query``."""
        return query(text, k=k, category=category)

    def __contains__(self, keyword: str) -> bool:
        return self.path_for(keyword) is not None
