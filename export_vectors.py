"""Export the Chroma vector store to a portable, dependency-free format.

Build-time tool. Replaces nothing in the existing pipeline — it reads the
already-built `vectordb/` Chroma store and emits flat files that the compiled
Rust/Go ports consume (they cannot link ChromaDB).

Outputs (into --out, default `data/`):
  vectors.bin         magic+header + N x dim float32 matrix (L2-normalized,
                      row-major, little-endian). See data/README.md.
  vectors.meta.json   {dim, count, records:[{keyword,category,filename,pages}]}
                      Record i in the matrix == records[i].
  embed_inputs.jsonl  {filename, text} per record, same order — the exact text
                      each vector was embedded from (golden input for port
                      embedder tests).

Records are sorted by filename for a stable, reproducible order across runs.

Usage:
    python export_vectors.py                       # reads vectordb/ -> data/
    python export_vectors.py --db vectordb --out data
"""

from __future__ import annotations

import argparse
import json
import os
import struct

MAGIC = b"DYRV"
VERSION = 1
COLLECTION = "lsdyna_keywords"


def export(db_dir: str, out_dir: str) -> None:
    import chromadb  # local import so the rest of the repo doesn't need it loaded

    os.makedirs(out_dir, exist_ok=True)
    client = chromadb.PersistentClient(path=db_dir)
    col = client.get_collection(COLLECTION)
    count = col.count()
    got = col.get(include=["embeddings", "metadatas", "documents"])

    rows = list(zip(got["embeddings"], got["metadatas"], got["documents"]))
    # Deterministic order: sort by filename (falls back to keyword).
    rows.sort(key=lambda r: (r[1].get("filename", ""), r[1].get("keyword", "")))

    dim = len(rows[0][0])
    for emb, _, _ in rows:
        if len(emb) != dim:
            raise SystemExit(f"inconsistent embedding dim: {len(emb)} != {dim}")

    bin_path = os.path.join(out_dir, "vectors.bin")
    with open(bin_path, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<III", VERSION, len(rows), dim))
        for emb, _, _ in rows:
            # Re-normalize defensively; Chroma stores normalized already.
            n = sum(float(x) * float(x) for x in emb) ** 0.5 or 1.0
            f.write(struct.pack(f"<{dim}f", *[float(x) / n for x in emb]))

    meta = {
        "dim": dim,
        "count": len(rows),
        "distance": "cosine (dot product on L2-normalized vectors)",
        "records": [
            {
                "keyword": m.get("keyword", ""),
                "category": m.get("category", ""),
                "filename": m.get("filename", ""),
                "pages": m.get("pages", ""),
            }
            for _, m, _ in rows
        ],
    }
    with open(os.path.join(out_dir, "vectors.meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=0)

    with open(os.path.join(out_dir, "embed_inputs.jsonl"), "w", encoding="utf-8") as f:
        for _, m, doc in rows:
            f.write(json.dumps({"filename": m.get("filename", ""), "text": doc},
                               ensure_ascii=False) + "\n")

    print(f"wrote {len(rows)} records (dim={dim}) to {out_dir}/")
    print(f"  vectors.bin       {os.path.getsize(bin_path)} bytes")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default="vectordb", help="Chroma store path")
    ap.add_argument("--out", default="data", help="output directory")
    args = ap.parse_args()
    export(args.db, args.out)


if __name__ == "__main__":
    main()
