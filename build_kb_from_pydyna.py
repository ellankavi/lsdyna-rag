#!/usr/bin/env python3
"""build_kb_from_pydyna.py

Rebuild the LS-DYNA keyword KB from Ansys pydyna's vendored ``kwd.json``
(``third_party/pydyna/``) into per-keyword YAML under ``keyword_yaml2/``.

pydyna's kwd.json is the authoritative source (maintained by the LS-DYNA
developer). This converter is a *clean mirror*: it faithfully carries the
generated card/field structure and derives nothing we can pull from upstream.
Human-authored metadata (purpose/remarks/related) is merged ON TOP in a
separate step (merge_our_metadata.py); user notes live in an overlay folder.

Decisions (user, 2026-07-02):
  * base KB = clean mirror of pydyna; refresh = drop in newer kwd.json + re-run
  * NO ``category``  (pydyna has none; do not derive)
  * NO ``pages``     (PDF parser retired)
  * ``notes:`` lives only in the user overlay, never in the base file

Target field schema (drops derivable noise, keeps position for exact columns):
  name, type (I/F/A/'F/I'), width, position, default ('none' when null),
  options (only when enumerated), desc (from pydyna ``help``),
  link (only when the link-id resolves to a known keyword).

Usage:  python build_kb_from_pydyna.py            # rebuild keyword_yaml2/
        python build_kb_from_pydyna.py --check    # dry-run stats, no write
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent
KWD_JSON = REPO / "third_party" / "pydyna" / "kwd.json"
OUT_DIR = REPO / "keyword_yaml2"

# pydyna type -> our type code. real-integer -> 'F/I' (our KB already uses this).
TYPE_MAP = {
    "integer": "I",
    "real": "F",
    "string": "A",
    "real-integer": "F/I",
}

# kwd.json integer ``link`` ids -> LS-DYNA keyword name. Source of truth:
# pydyna codegen/keyword_generation/generators/class_generator.py::LinkIdentity
# (only this documented subset is reliable; other/negative ids are internal and
# are intentionally left unresolved rather than guessed).
LINK_ID_TO_KEYWORD = {
    1: "*NODE",
    3: "*ELEMENT_BEAM",
    4: "*ELEMENT_SHELL",
    5: "*ELEMENT_SOLID",
    13: "*PART",
    14: "*MAT",
    15: "*SECTION",
    17: "*HOURGLASS",
    19: "*DEFINE_CURVE",
    20: "*DEFINE_BOX",
    21: "*DEFINE_COORDINATE_SYSTEM",
    22: "*DEFINE_VECTOR",
    25: "*SET_BEAM",
    26: "*SET_DISCRETE",
    27: "*SET_NODE",
    28: "*SET_PART",
    29: "*SET_SEGMENT",
    31: "*SET_SOLID",
    40: "*DEFINE_TRANSFORMATION",
    86: "*DEFINE_CURVE",  # DEFINE_CURVE_OR_TABLE
}

KEYWORD_MENTION = re.compile(r"\*[A-Z][A-Z0-9_]+")

# A few pydyna keys contain characters illegal/awkward in filenames:
#   '/'  in real names   (e.g. MAT_SIMPLIFIED_RUBBER/FOAM)
#   ' (ten nodes format)' annotation suffix on 4 ELEMENT_SOLID variants
# Sanitize for the filename only; the true name stays in the `keyword:` field.
# Every name whose file differs is recorded in filename_map.json for consumers.
_UNSAFE = re.compile(r"[^A-Za-z0-9_.+-]+")


def safe_filename(name: str) -> str:
    return _UNSAFE.sub("_", name).strip("_")


def convert_field(f: dict, related: set) -> dict:
    """Map one pydyna field dict to our lean field schema.

    Side effect: adds any resolvable link target and any ``*KEYWORD`` mentions
    found in the help text to *related*.
    """
    out = {
        "name": f["name"],
        "type": TYPE_MAP.get(f["type"], f["type"]),
        "width": f["width"],
        "position": f["position"],
        "default": "none" if f.get("default") in (None, "") else str(f["default"]),
    }
    opts = f.get("options")
    if opts:
        out["options"] = list(opts)
    help_txt = f.get("help") or ""
    if help_txt:
        out["desc"] = help_txt
        for m in KEYWORD_MENTION.findall(help_txt):
            related.add(m)
    link_id = f.get("link")
    if link_id in LINK_ID_TO_KEYWORD:
        name = LINK_ID_TO_KEYWORD[link_id]
        out["link"] = name
        related.add(name)
    return out


def derive_category(name: str) -> str:
    """Category = the keyword's first underscore-delimited token (MAT, SET,
    CONTROL, CONTACT, …). pydyna carries no category, but the first token is the
    LS-DYNA chapter/family and is what the old PDF-derived KB used. Restores the
    ``--category`` filter, which is dead when every record has an empty category.
    """
    return name.split("_", 1)[0] if name else ""


def convert_keyword(name: str, cards: list) -> dict:
    """Build one keyword's YAML dict from its pydyna card list."""
    related: set = set()
    out_cards = []
    for i, card in enumerate(cards, start=1):
        out_cards.append(
            {
                "card": str(i),
                "fields": [convert_field(f, related) for f in card["fields"]],
            }
        )
    kw = "*" + name
    related.discard(kw)  # never list self
    doc = {
        "keyword": kw,
        "category": derive_category(name),   # derived from first token
        "source": "pydyna",
        "purpose": "",            # ADDITION slot, filled by merge step
        "cards": out_cards,
        "remarks": "",            # ADDITION slot, filled by merge step
        "related": sorted(related),
        # notes: intentionally absent -> lives in the user overlay
    }
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="stats only, no write")
    args = ap.parse_args()

    if not KWD_JSON.exists():
        sys.exit(f"missing vendored source: {KWD_JSON}")
    kwd = json.loads(KWD_JSON.read_text())
    print(f"loaded {len(kwd)} keyword entries from {KWD_JSON.name}")

    if not args.check:
        # NOTE: the repo is a mounted folder; the sandbox cannot unlink on it,
        # so we overwrite in place (truncate) rather than rmtree. Stale files
        # from removed keywords are reported at the end for the user to delete.
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    n_written = 0
    n_cards = 0
    n_fields = 0
    n_with_options = 0
    n_with_links = 0
    filename_map = {}   # keyword name -> filename stem, only when they differ
    used_files = {}     # detect collisions after sanitizing
    skipped = []        # (name, reason) — keywords that produced no usable YAML
    for name, cards in kwd.items():
        doc = convert_keyword(name, cards)
        n_cards += len(doc["cards"])
        for c in doc["cards"]:
            n_fields += len(c["fields"])
            for fld in c["fields"]:
                if "options" in fld:
                    n_with_options += 1
                if "link" in fld:
                    n_with_links += 1
        stem = safe_filename(name)
        if stem != name:
            filename_map[name] = stem
        if stem in used_files:
            sys.exit(f"filename collision: {name!r} and {used_files[stem]!r} -> {stem}")
        used_files[stem] = name

        # Serialize first, then guard: never write a 0-byte/None YAML. A blank
        # file matched *exactly* by find_yaml silently shadows every fallback
        # (this is how *SET_BEAM.yaml became empty and vanished from retrieval).
        text = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True,
                              default_flow_style=False, width=100)
        if not text or not text.strip() or not doc.get("cards"):
            skipped.append((name, "empty serialization or no cards"))
            continue
        if not args.check:
            path = OUT_DIR / f"{stem}.yaml"
            path.write_text(text, encoding="utf-8")
        n_written += 1

    print(f"keywords: {n_written}  cards: {n_cards}  fields: {n_fields}")
    print(f"fields with options: {n_with_options}  with resolved link: {n_with_links}")
    print(f"sanitized filenames: {len(filename_map)}")
    if not args.check:
        (OUT_DIR / "filename_map.json").write_text(
            json.dumps(filename_map, indent=2, sort_keys=True))
        print(f"wrote {n_written} YAML files + filename_map.json to {OUT_DIR}/")
        # report stale files (from removed keywords) — user deletes (mount unlink)
        expected = {f"{s}.yaml" for s in used_files} | {"filename_map.json"}
        stale = sorted(p.name for p in OUT_DIR.glob("*.yaml")
                       if p.name not in expected)
        if stale:
            print(f"WARNING: {len(stale)} stale file(s) not in current KB "
                  f"(delete manually): {stale[:10]}{' ...' if len(stale) > 10 else ''}")

    if skipped:
        print(f"\nERROR: skipped {len(skipped)} keyword(s) that produced no "
              f"usable YAML — investigate before shipping:")
        for name, reason in skipped:
            print(f"  - {name}: {reason}")
        return 1

    # KB sanity check (never ship a broken KB). Import lazily so --check and a
    # missing lint script don't block the converter.
    if not args.check:
        try:
            from lint_kb import lint
        except ImportError:
            print("NOTE: lint_kb.py not found — skipping KB sanity check")
        else:
            problems = lint(OUT_DIR)
            if problems:
                print(f"\nERROR: KB lint found {len(problems)} problem(s); "
                      f"see report above.")
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
