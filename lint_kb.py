#!/usr/bin/env python3
"""lint_kb.py — KB sanity check for keyword_yaml2/.

Run at the end of every KB build (wired into build_kb_from_pydyna.py) and
standalone:  python lint_kb.py [keyword_yaml2]

Hard problems (returned, and gate the build):
  * empty / 0-byte YAML files      — an exact match shadows every find_yaml
                                      fallback and vanishes from retrieval
                                      (this is the *SET_BEAM.yaml bug)
  * unparsable YAML                — silent load_yaml -> {} everywhere
  * missing `keyword:` field
  * duplicate `keyword:` values across files

Soft findings (printed, do not fail the build):
  * % of files with an empty `purpose`
  * cards whose field extent (max position+width) exceeds 80 columns
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import yaml

try:
    from yaml import CSafeLoader as _Loader
except ImportError:  # pragma: no cover
    from yaml import SafeLoader as _Loader

CARD_MAX_COLS = 80


def card_extent(card: dict) -> int:
    """Rightmost column consumed by a card (max position + width)."""
    extent = 0
    for f in (card.get("fields") or []):
        pos = f.get("position")
        w = f.get("width")
        if isinstance(pos, int) and isinstance(w, int):
            extent = max(extent, pos + w)
    return extent


def lint(kb_dir) -> list[str]:
    """Return a list of HARD problems (empty string list == clean).

    Prints a full report (hard problems + soft findings) as a side effect.
    """
    kb_dir = Path(kb_dir)
    files = sorted(kb_dir.glob("*.yaml"))

    hard: list[str] = []
    empty_purpose = 0
    n_docs = 0
    wide_cards: list[str] = []
    by_keyword: dict[str, list[str]] = defaultdict(list)

    for p in files:
        raw = p.read_text(encoding="utf-8")
        if not raw.strip():
            hard.append(f"EMPTY FILE: {p.name} (0-byte/whitespace — shadows fallbacks)")
            continue
        try:
            doc = yaml.load(raw, Loader=_Loader)
        except Exception as e:
            hard.append(f"UNPARSABLE: {p.name}: {e}")
            continue
        if not isinstance(doc, dict):
            hard.append(f"NOT A MAPPING: {p.name}")
            continue
        kw = (doc.get("keyword") or "").strip()
        if not kw:
            hard.append(f"MISSING keyword: {p.name}")
            continue
        by_keyword[kw].append(p.name)
        n_docs += 1
        if not (doc.get("purpose") or "").strip():
            empty_purpose += 1
        for card in (doc.get("cards") or []):
            ext = card_extent(card)
            if ext > CARD_MAX_COLS:
                wide_cards.append(
                    f"{p.name} card {card.get('card', '?')}: extent {ext} > {CARD_MAX_COLS}")

    for kw, names in by_keyword.items():
        if len(names) > 1:
            hard.append(f"DUPLICATE keyword {kw}: {names}")

    # ---- report ----
    print(f"\n=== KB lint: {kb_dir} ({len(files)} files, {n_docs} docs) ===")
    if hard:
        print(f"HARD PROBLEMS ({len(hard)}):")
        for h in hard:
            print(f"  ✗ {h}")
    else:
        print("HARD PROBLEMS: none ✓")

    if n_docs:
        pct = 100.0 * empty_purpose / n_docs
        print(f"empty purpose: {empty_purpose}/{n_docs} ({pct:.1f}%)")
    if wide_cards:
        print(f"cards wider than {CARD_MAX_COLS} cols: {len(wide_cards)} "
              f"(showing first 10)")
        for w in wide_cards[:10]:
            print(f"  ! {w}")
    else:
        print(f"cards wider than {CARD_MAX_COLS} cols: none ✓")

    return hard


def main() -> int:
    kb_dir = sys.argv[1] if len(sys.argv) > 1 else "keyword_yaml2"
    problems = lint(kb_dir)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
