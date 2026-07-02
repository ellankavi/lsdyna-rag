"""LS-DYNA deck validator.

Checks a `.k`/`.key`/`.inc` deck against the YAML knowledge base:

  1. Every *KEYWORD resolves to a YAML.
  2. For each non-comment data line, the field count matches the YAML schema.
  3. Each field's value parses as the declared type (I=int, F=float, A=string).

Designed to be pragmatic, not a full LS-DYNA syntax checker:
  - Only checks the FIRST card listed in the YAML for keywords with multiple
    cards (the most common card; full multi-card matching is not done because
    cards 2a/2b/3+ depend on flags whose semantics live in prose).
  - Free-format decks (commas in data lines) skip the fixed-width check —
    the field count check still runs.
  - Empty fields (whitespace) are accepted as "use default".
  - Field widths come from each YAML field's `width` (e.g. 10 for most cards,
    8/16 for *NODE, 8 for *ELEMENT_*).

Usage:
    python validate_deck.py path/to/deck.k
    python validate_deck.py examples/*.k
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

from parse_keyfile import KeywordBlock, SKIP_KEYWORDS
from rag import KnowledgeBase

DEFAULT_FIELD_WIDTH = 10  # fallback if a YAML field is missing `width`

# *COMMENT joins the structural-marker set since it carries no schema either.
SKIP = SKIP_KEYWORDS | {"*COMMENT"}


@dataclass
class Issue:
    severity: str   # "error" | "warn"
    line: int
    keyword: str
    message: str

    def __str__(self):
        tag = "E" if self.severity == "error" else "W"
        return f"  [{tag}] line {self.line:>5}  {self.keyword:<35s} {self.message}"


def _split_fixed(line: str, widths: list[int]) -> list[str]:
    """Slice a card line into chunks of the given per-field widths."""
    chunks = []
    pos = 0
    for w in widths:
        chunks.append(line[pos : pos + w])
        pos += w
    return chunks


def _check_value(raw: str, ftype: str) -> str | None:
    """Return an error message if `raw` doesn't match the declared type;
    None on success or empty (default)."""
    s = raw.strip()
    if not s:
        return None  # blank = use default
    # *PARAMETER reference (&name): resolved at solver-load time, accept as any type.
    if s.startswith("&"):
        return None
    t = (ftype or "").upper()
    if t == "I":
        if not re.fullmatch(r"[+-]?\d+", s):
            return f"expected integer, got {s!r}"
    elif t == "F":
        # Accept standard floats AND LS-DYNA's compact form (no "E"):
        # "7.85000-9" == 7.85e-9, "2.00000+5" == 2.0e+5.
        if not re.fullmatch(
            r"[+-]?(\d+\.?\d*|\.\d+)([eE]?[+-]?\d+)?",
            s,
        ):
            return f"expected float, got {s!r}"
    elif t == "A":
        pass  # any string OK
    return None


def _is_heading_card(card: dict) -> bool:
    """True if `card` is a standalone TITLE/HEADING line: every field is a wide
    string (type A, width >= 16). Such a card holds free text (a part/keyword
    name) — a data line to skip, not a card to type-check. A card mixing an A
    field with numerics (real data) is not a heading."""
    fields = card.get("fields") or []
    if not fields:
        return False
    return all(
        (f.get("type") or "").upper().startswith("A")
        and int(f.get("width") or DEFAULT_FIELD_WIDTH) >= 16
        for f in fields
    )


def validate_block(blk: KeywordBlock, data: dict | None) -> list[Issue]:
    """Validate one keyword block against the loaded YAML doc.

    `data` is the YAML doc dict (or None if the keyword didn't resolve).
    """
    issues: list[Issue] = []
    if not data:
        issues.append(Issue("error", blk.line_number, blk.keyword,
                            "no matching YAML found in knowledge base"))
        return issues

    cards = data.get("cards") or []
    if not cards:
        return issues  # nothing to check (e.g. *PART_LIST style cards)

    # _TITLE adds an 80-char title line before card 1.
    # _ID adds an ID + 70-char heading line before card 1.
    # The two can combine (e.g. *CONTACT_..._ID_TITLE). Strip in reverse order
    # so _ID_TITLE works: strip _TITLE first, then check what's left for _ID.
    skip_prefix_lines = 0
    kw_stripped = blk.keyword.upper()
    for suffix in ("_TITLE", "_ID"):
        if kw_stripped.endswith(suffix):
            skip_prefix_lines += 1
            kw_stripped = kw_stripped[:-len(suffix)]

    # pydyna KB models an inherent leading TITLE/HEADING (e.g. *PART) as its own
    # card of a single wide-A field. That card consumes one data line (the part
    # name) and is NOT the card to type-check — advance past it to the first
    # real data card. (Old PDF KB baked the heading into card 1, so this is a
    # no-op there: gated on source ``pydyna``.)
    card_idx = 0
    if str(data.get("source", "")).startswith("pydyna"):
        while card_idx < len(cards) and _is_heading_card(cards[card_idx]):
            card_idx += 1
            skip_prefix_lines += 1
    if card_idx >= len(cards):
        return issues

    first_card = cards[card_idx]
    fields = first_card.get("fields") or []
    if not fields or not blk.data_lines:
        return issues

    n_expected = len(fields)
    widths = [int(f.get("width") or DEFAULT_FIELD_WIDTH) for f in fields]

    if len(blk.data_lines) <= skip_prefix_lines:
        return issues

    line_no, line = blk.data_lines[skip_prefix_lines]

    if "," in line:
        # Free-format (comma-separated). Field count check only.
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < n_expected:
            issues.append(Issue("warn", line_no, blk.keyword,
                                f"free-format card has {len(parts)} value(s), schema expects {n_expected}"))
        for f, val in zip(fields, parts):
            err = _check_value(val, f.get("type", ""))
            if err:
                issues.append(Issue("error", line_no, blk.keyword,
                                    f"field {f.get('name')} ({f.get('type')}): {err}"))
        return issues

    # Fixed-width path. Widths come from YAML; mesh keywords like *NODE use
    # 8/16/16/16/8/8/8, *ELEMENT_* use I8s, most others use 10s.
    chunks = _split_fixed(line, widths)
    for f, raw in zip(fields, chunks):
        err = _check_value(raw, f.get("type", ""))
        if err:
            issues.append(Issue("error", line_no, blk.keyword,
                                f"field {f.get('name')} ({f.get('type')}): {err}"))
    return issues


def validate_blocks(blocks: list[KeywordBlock], kb: KnowledgeBase) -> list[Issue]:
    """Validate every non-skip block in `blocks` against the knowledge base.

    Used by ``Deck.validate()``. Filters out structural markers
    (*KEYWORD/*END/*TITLE/*COMMENT), looks up each remaining keyword in
    `kb`, and runs ``validate_block`` per block.
    """
    from parse_keyfile import find_yaml_kind

    issues: list[Issue] = []
    for blk in blocks:
        if blk.keyword in SKIP:
            continue
        data = kb.get(blk.keyword)
        # Flag keywords that only resolved via a singular/plural toggle
        # (e.g. *PARTS → *PART) — the reliable typo signal. Prefix-shortening
        # matches are deliberately NOT warned: they are mostly legitimate
        # option-suffixed keywords (*..._ID / _TITLE / _SET / _GENERATE) that the
        # KB doesn't store as separate files, so warning on them is noisy and
        # mislabels valid keywords. Resolution itself stays lenient.
        path, kind = find_yaml_kind(blk.keyword, kb.yaml_dir)
        if data and kind == "plural":
            resolved = os.path.splitext(os.path.basename(path))[0] if path else "?"
            issues.append(Issue(
                "warn", blk.line_number, blk.keyword,
                f"keyword not found exactly; resolved to *{resolved} "
                f"via singular/plural toggle — possible typo"))
        issues.extend(validate_block(blk, data))
    return issues


def n_checked_blocks(blocks: list[KeywordBlock]) -> int:
    """Count of blocks that would be validated (i.e. not in SKIP)."""
    return sum(1 for b in blocks if b.keyword not in SKIP)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)

    from deck import Deck

    total_errors = 0
    total_warns = 0
    for path in sys.argv[1:]:
        if not os.path.exists(path):
            print(f"  (missing: {path})")
            continue
        print(f"\n{'='*78}\nDECK: {path}\n{'='*78}")
        deck = Deck(path)
        issues = deck.validate()
        n_checked = n_checked_blocks(deck.blocks)
        errors = [i for i in issues if i.severity == "error"]
        warns = [i for i in issues if i.severity == "warn"]
        for i in issues:
            print(i)
        print(f"\n  checked {n_checked} block(s)  →  {len(errors)} error(s), {len(warns)} warning(s)")
        total_errors += len(errors)
        total_warns += len(warns)

    print(f"\n{'='*78}\nTOTAL: {total_errors} error(s), {total_warns} warning(s)")
    sys.exit(1 if total_errors else 0)


if __name__ == "__main__":
    main()
