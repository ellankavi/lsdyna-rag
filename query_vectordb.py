"""Query the LS-DYNA YAML vector DB from the command line.

Usage:
    python query_vectordb.py "hourglass control coefficient"
    python query_vectordb.py "elastic-plastic material with strain rate" -k 8
    python query_vectordb.py "shell element formulation" --category SECTION
"""

import argparse
import sys

from rag import query


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("text", help="Free-text query")
    ap.add_argument("-k", type=int, default=5, help="Number of hits (default 5)")
    ap.add_argument("--category", help="Filter to one category (e.g. MAT, CONTROL)")
    args = ap.parse_args()

    hits = query(args.text, k=args.k, category=args.category)
    if not hits:
        print("(no matches)")
        sys.exit(1)

    for i, h in enumerate(hits, 1):
        print(f"\n[{i}] {h['keyword']}  ({h['category']})  dist={h['distance']:.3f}")
        print(f"    {h['yaml_path']}")
        snippet = h["snippet"].replace("\n", " | ")
        print(f"    {snippet[:240]}{'...' if len(h['snippet']) > 240 else ''}")


if __name__ == "__main__":
    main()
