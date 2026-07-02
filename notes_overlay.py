#!/usr/bin/env python3
"""notes_overlay.py — user-editable notes overlay for the frozen KB.

The base KB (``keyword_yaml2/``, generated from pydyna) is regenerable and must
never hold hand-edited content. User notes live HERE instead, in a separate
folder the regeneration never touches:

    keyword_notes/<SAFE_KEYWORD>.yaml   # one optional file per keyword

Each overlay file holds ONLY user additions, e.g.::

    keyword: "*SET_NODE_LIST"
    notes: |
      The *SET_NODE_LIST keyword must be repeated for each distinct node set...
    # optional: extra remarks/examples the user wants to append

The KB loader calls ``apply_overlay(doc)`` at read time to merge the overlay
onto a freshly loaded base doc (notes attached; overlay remarks appended).

This module is also a CLI:
    python notes_overlay.py extract   # one-time: pull notes: from old keyword_yaml/
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

try:
    from yaml import CSafeLoader as _Loader, CSafeDumper as _Dumper
except ImportError:  # pragma: no cover
    from yaml import SafeLoader as _Loader, SafeDumper as _Dumper

REPO = Path(__file__).resolve().parent
OLD_DIR = REPO / "keyword_yaml"
NOTES_DIR = REPO / "keyword_notes"

_UNSAFE = re.compile(r"[^A-Za-z0-9_.+-]+")


def safe_filename(name: str) -> str:
    return _UNSAFE.sub("_", (name or "").lstrip("*")).strip("_")


def _load(p: Path) -> dict:
    return yaml.load(p.read_text(), Loader=_Loader) or {}


def overlay_path(keyword: str) -> Path:
    return NOTES_DIR / f"{safe_filename(keyword)}.yaml"


def apply_overlay(doc: dict) -> dict:
    """Merge the user overlay (if any) onto a base KB doc, in place.

    - ``notes``: taken from the overlay (base never has notes).
    - ``remarks``: overlay remarks are appended to base remarks (not replaced).
    """
    kw = doc.get("keyword")
    if not kw:
        return doc
    op = overlay_path(kw)
    if not op.exists():
        return doc
    ov = _load(op)
    if ov.get("notes"):
        doc["notes"] = ov["notes"]
    extra = (ov.get("remarks") or "").strip()
    if extra:
        base = (doc.get("remarks") or "").strip()
        doc["remarks"] = f"{base}\n\n{extra}".strip() if base else extra
    return doc


def extract_from_old() -> int:
    """One-time migration: pull every non-empty ``notes:`` out of the old KB
    into overlay files so nothing the user wrote is lost."""
    NOTES_DIR.mkdir(exist_ok=True)
    n = 0
    for p in sorted(OLD_DIR.glob("*.yaml")):
        d = _load(p)
        note = str(d.get("notes") or "").strip()
        if not note:
            continue
        kw = d.get("keyword") or ("*" + p.stem)
        out = {"keyword": kw, "notes": d["notes"]}
        with overlay_path(kw).open("w") as fh:
            yaml.dump(out, fh, Dumper=_Dumper, sort_keys=False,
                      allow_unicode=True, default_flow_style=False, width=100)
        print(f"  overlay <- {kw}")
        n += 1
    print(f"extracted {n} note(s) into {NOTES_DIR}/")
    return n


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "extract":
        extract_from_old()
    else:
        sys.exit("usage: python notes_overlay.py extract")
