"""Generate model-index golden fixtures from the validated Python reference.
The Rust model.rs port must reproduce these.

Output: data/fixtures/model_index_golden.json
Run from repo root: python make_model_goldens.py
"""

from __future__ import annotations

import json
from pathlib import Path

from model_index_ref import build_index

# (relative path, base dir) — most decks live under examples/; the synthetic
# include fixture lives under data/fixtures/include_test/ and exercises the
# milestone-C offset math + transform parse + missing-file warning.
DECKS = [
    ("mat_spring.belted-dummy.k", "examples"),
    ("Contact_Overview/mesh.k", "examples"),
    ("Contact_Overview/main.k", "examples"),          # plain *INCLUDE resolution
    ("include_test/master.k", "data/fixtures"),       # *INCLUDE_TRANSFORM offsets
]
OUT = Path("data/fixtures/model_index_golden.json")


def main() -> None:
    out = []
    for rel, base in DECKS:
        idx = build_index(str(Path(base) / rel))
        out.append({
            "deck": rel,
            "base": base,
            "counts": idx["counts"],
            "includes": idx["includes"],
            "warnings": idx["warnings"],
            "bbox": idx["bbox"],
            "part_elements": idx["part_elements"],
            "geometry": idx["geometry"],
            "parts": idx["parts"],
            "materials": idx["materials"],
            "sections": idx["sections"],
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(out)} model-index goldens to {OUT}")
    for o in out:
        print(f"  {o['deck']}: {o['counts']}")


if __name__ == "__main__":
    main()
