"""Reference retriever over data/vectors.bin — the spec for the Rust/Go ports.

Pure Python, no ChromaDB. Loads the flat vector file produced by
export_vectors.py and does a brute-force cosine (dot-product on L2-normalized
vectors) top-k scan. This is intentionally simple: ~2,250 vectors x 384 dims is
a sub-millisecond scan, so no ANN index is needed.

The Rust and Go ports must reproduce `topk()` exactly (same ordering, same
keywords) given the same query vector. Query *embedding* (text -> vector) is the
ONNX model's job and is validated separately against embed_inputs.jsonl.

Usage as a library:
    r = Retriever("data")
    hits = r.topk(query_vec, k=5, category="MAT")   # query_vec: list[float] len=dim
"""

from __future__ import annotations

import json
import os
import struct

MAGIC = b"DYRV"


class Retriever:
    def __init__(self, data_dir: str = "data"):
        with open(os.path.join(data_dir, "vectors.bin"), "rb") as f:
            magic = f.read(4)
            if magic != MAGIC:
                raise ValueError(f"bad magic {magic!r}, expected {MAGIC!r}")
            version, count, dim = struct.unpack("<III", f.read(12))
            buf = f.read(count * dim * 4)
        self.version = version
        self.count = count
        self.dim = dim
        # Flat list of rows; each row is a tuple of floats.
        self.matrix = [
            struct.unpack_from(f"<{dim}f", buf, i * dim * 4) for i in range(count)
        ]
        with open(os.path.join(data_dir, "vectors.meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
        self.records = meta["records"]
        if len(self.records) != count:
            raise ValueError("meta/record count mismatch with vectors.bin")

    def topk(self, query_vec, k: int = 5, category: str | None = None):
        if len(query_vec) != self.dim:
            raise ValueError(f"query dim {len(query_vec)} != {self.dim}")
        # Normalize query so the dot product is a true cosine.
        n = sum(x * x for x in query_vec) ** 0.5 or 1.0
        q = [x / n for x in query_vec]
        scored = []
        for i, row in enumerate(self.matrix):
            if category and self.records[i].get("category") != category:
                continue
            dot = 0.0
            for a, b in zip(q, row):
                dot += a * b
            scored.append((dot, i))
        scored.sort(key=lambda t: (-t[0], t[1]))  # high similarity first, stable
        out = []
        for dot, i in scored[:k]:
            rec = self.records[i]
            out.append({
                "keyword": rec["keyword"],
                "category": rec["category"],
                "filename": rec["filename"],
                "score": dot,                 # cosine similarity in [-1, 1]
                "distance": 2.0 - 2.0 * dot,  # equivalent L2^2 on unit vectors
            })
        return out
