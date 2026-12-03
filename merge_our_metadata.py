#!/usr/bin/env python3
"""merge_our_metadata.py

Paste human-authored metadata from the OLD PDF-derived KB (``keyword_yaml/``)
ON TOP of the pydyna-generated base KB (``keyword_yaml2/``).

Only three human fields are carried (the base is authoritative for structure):
  * ``purpose``  — keyword-level human summary (kept when old is non-empty)
  * ``remarks``  — human remarks block (kept when old is non-empty)
  * ``related``  — UNION of base (link-derived) + old related

``category``/``pages``/``notes`` are intentionally NOT carried:
  * category, pages: dropped by decision (2026-07-02)
  * notes: goes to the user overlay (see extract_notes_overlay.py)

Also emits a divergence report: overlapping keywords whose card-1 field NAMES
differ between old and new — the set to eyeball, since pydyna is generally more
correct but a few may be worth a manual look.

Matching key = keyword name with the leading ``*`` stripped.

Usage:  python merge_our_metadata.py [--report-only]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml

try:  # fast C-backed YAML if available (big speedup on many files)
    from yaml import CSafeLoader as _Loader, CSafeDumper as _Dumper
except ImportError:  # pragma: no cover
    from yaml import SafeLoader as _Loader, SafeDumper as _Dumper

REPO = Path(__file__).resolve().parent
OLD_DIR = REPO / "keyword_yaml"
NEW_DIR = REPO / "keyword_yaml2"

# Kinds for which we trust a 1:1 old->new mapping enough to carry the
# human-authored purpose/remarks. "prefix" is a coarse many->one fallback
# (CONTROL_THERMAL_TIMESTEP -> CONTROL), so a parent's generic purpose must NOT
# land on a specific keyword: for prefix we only union `related` (harmless).
PURPOSE_KINDS = {"exact", "plural", "double", "alias"}

_UNSAFE = re.compile(r"[^A-Za-z0-9_.+-]+")


def safe_filename(name: str) -> str:
    """Mirror build_kb_from_pydyna.safe_filename so we can locate new files
    directly from the keyword name without parsing the whole new KB."""
    return _UNSAFE.sub("_", name).strip("_")


def norm(kw: str) -> str:
    return (kw or "").lstrip("*").strip()


def load(p: Path) -> dict:
    return yaml.load(p.read_text(), Loader=_Loader) or {}


def inherit_purposes() -> int:
    """Second pass: for a keyword still lacking a purpose, inherit the nearest
    ancestor's purpose (strip trailing underscore option-suffixes until a filled
    one is found — e.g. ``MAT_ELASTIC_TITLE`` inherits ``MAT_ELASTIC``). Option
    variants ARE the base keyword plus an option, so the parent purpose applies.
    Traced via ``purpose_inherited_from`` so it's never mistaken for authored.

    pydyna has no keyword-level descriptions and the old PDF KB only has ~1438
    purposes, so this is the only remaining source for option variants.
    """
    docs = {}   # keyword (no '*') -> (path, doc)
    purpose_of = {}
    for p in NEW_DIR.glob("*.yaml"):
        d = load(p)
        kw = norm(d.get("keyword"))
        if not kw:
            continue
        docs[kw] = (p, d)
        purpose_of[kw] = (d.get("purpose") or "").strip()

    def ancestor(kw: str) -> str | None:
        parts = kw.split("_")
        while len(parts) > 1:
            parts = parts[:-1]
            cand = "_".join(parts)
            if purpose_of.get(cand):
                return cand
        return None

    n = 0
    for kw, (p, d) in docs.items():
        if purpose_of.get(kw):
            continue
        anc = ancestor(kw)
        if not anc:
            continue
        d["purpose"] = purpose_of[anc]
        d["purpose_inherited_from"] = "*" + anc
        with p.open("w") as fh:
            yaml.dump(d, fh, Dumper=_Dumper, sort_keys=False,
                      allow_unicode=True, default_flow_style=False, width=100)
        n += 1
    return n


def card1_field_names(doc: dict) -> list:
    cards = doc.get("cards") or []
    if not cards:
        return []
    return [f.get("name") for f in (cards[0].get("fields") or [])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true",
                    help="compute stats + divergence, write nothing")
    args = ap.parse_args()

    # Resolve old->new with the SAME rules the runtime uses (exact, plural,
    # double, alias, prefix) so aliased/doubled names (*NODE->NODE_NODE,
    # *SET_PART->SET_PART_LIST) actually receive their purpose. The old code only
    # tried an exact filename, which left 59% of the KB with an empty purpose.
    from parse_keyfile import find_yaml_kind

    n_old = 0
    n_overlap = 0
    n_purpose = 0
    n_remarks = 0
    n_related_added = 0
    n_by_kind: dict[str, int] = {}
    only_old = []
    diverge = []   # (name, old_names, new_names)

    for op in sorted(OLD_DIR.glob("*.yaml")):
        old = load(op)
        name = norm(old.get("keyword"))
        if not name:
            continue
        n_old += 1
        new_path, kind = find_yaml_kind("*" + name, str(NEW_DIR))
        if not new_path:
            only_old.append(name)
            continue
        np_ = Path(new_path)
        ndoc = load(np_)
        n_overlap += 1
        n_by_kind[kind] = n_by_kind.get(kind, 0) + 1
        carry_text = kind in PURPOSE_KINDS

        changed = False
        op_purpose = (old.get("purpose") or "").strip()
        if carry_text and op_purpose and not (ndoc.get("purpose") or "").strip():
            ndoc["purpose"] = old["purpose"]
            n_purpose += 1
            changed = True
        op_remarks = (old.get("remarks") or "").strip()
        if carry_text and op_remarks and not (ndoc.get("remarks") or "").strip():
            ndoc["remarks"] = old["remarks"]
            n_remarks += 1
            changed = True
        old_rel = old.get("related") or []
        if old_rel:
            merged = sorted(set(ndoc.get("related") or []) | set(old_rel))
            merged = [r for r in merged if norm(r) != name]
            if merged != (ndoc.get("related") or []):
                ndoc["related"] = merged
                n_related_added += 1
                changed = True

        if changed:
            ndoc["source"] = "pydyna+manual"

        # divergence check (card-1 field names)
        on = card1_field_names(old)
        nn = card1_field_names(ndoc)
        if on and nn and on != nn:
            diverge.append((name, on, nn))

        if changed and not args.report_only:
            with np_.open("w") as fh:
                yaml.dump(ndoc, fh, Dumper=_Dumper, sort_keys=False,
                          allow_unicode=True, default_flow_style=False, width=100)

    print(f"old KB files:            {n_old}")
    print(f"overlap with new KB:     {n_overlap}")
    print(f"  by kind:               {n_by_kind}")
    print(f"only in old KB:          {len(only_old)}")
    print(f"purpose merged:          {n_purpose}")
    print(f"remarks merged:          {n_remarks}")
    print(f"related enriched:        {n_related_added}")
    print(f"card-1 name divergence:  {len(diverge)}")

    if not args.report_only:
        n_inherited = inherit_purposes()
        print(f"purpose inherited (parent): {n_inherited}")

    rep = NEW_DIR.parent / "merge_divergence_report.txt"
    lines = [f"only-in-old ({len(only_old)}):", *sorted(only_old), "",
             f"card-1 field-name divergence ({len(diverge)}):"]
    for name, on, nn in sorted(diverge):
        lines.append(f"\n* {name}\n    old: {on}\n    new: {nn}")
    rep.write_text("\n".join(lines))
    print(f"divergence + only-old report -> {rep.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
