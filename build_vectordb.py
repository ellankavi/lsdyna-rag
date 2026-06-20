"""(Re)build the LS-DYNA YAML vector DB.

Usage:
    python build_vectordb.py
"""

import time
from rag import build, DB_DIR, EMBED_MODEL


def main():
    print(f"Building vector DB at {DB_DIR}/  (embedder: {EMBED_MODEL})")
    t0 = time.time()
    n = build()
    dt = time.time() - t0
    print(f"\nDone. Indexed {n} keyword YAMLs in {dt:.1f}s.")


if __name__ == "__main__":
    main()
