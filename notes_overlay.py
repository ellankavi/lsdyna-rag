#!/usr/bin/env python3
"""notes_overlay.py — user-editable notes overlay for the frozen KB.

The base KB (``keyword_yaml/``, generated from pydyna) is regenerable and must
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
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

try:
    from yaml import CSafeLoader as _Loader
except ImportError:  # pragma: no cover
    from yaml import SafeLoader as _Loader

REPO = Path(__file__).resolve().parent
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

