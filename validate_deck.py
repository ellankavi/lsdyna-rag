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

    # Some keywords start with a title line (a single wide text card). For the
    # *PART family a block holds one or more parts, each written as: title line,
    # then its data cards — check every part. For other keywords skip the title
    # line(s) and check the first data card.
    has_title = (str(data.get("source", "")).startswith("pydyna")
                 and _is_heading_card(cards[0]))
    if has_title and is_part_keyword(blk.keyword):
        return issues + _check_parts(blk, cards, skip_prefix_lines)

    card_idx = 0
    if has_title:
        while card_idx < len(cards) and _is_heading_card(cards[card_idx]):
            card_idx += 1
            skip_prefix_lines += 1
    if card_idx >= len(cards):
        return issues

    card = cards[card_idx]
    if not card.get("fields") or len(blk.data_lines) <= skip_prefix_lines:
        return issues
    line_no, line = blk.data_lines[skip_prefix_lines]
    return issues + _check_line(line_no, line, card, blk.keyword)


def is_part_keyword(keyword: str) -> bool:
    kw = keyword.upper()
    return kw == "*PART" or kw.startswith("*PART_")


def _check_line(line_no: int, line: str, card: dict, keyword: str) -> list[Issue]:
    """Type-check one data line against one card."""
    issues: list[Issue] = []
    fields = card.get("fields") or []

    if "," in line:
        # Free-format (comma-separated). Field count check only.
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < len(fields):
            issues.append(Issue("warn", line_no, keyword,
                                f"free-format card has {len(parts)} value(s), schema expects {len(fields)}"))
        values = parts
    else:
        # Fixed-width. Widths come from the YAML (10 for most cards, 8/16 for mesh).
        widths = [int(f.get("width") or DEFAULT_FIELD_WIDTH) for f in fields]
        values = _split_fixed(line, widths)

    for f, raw in zip(fields, values):
        err = _check_value(raw, f.get("type", ""))
        if err:
            issues.append(Issue("error", line_no, keyword,
                                f"field {f.get('name')} ({f.get('type')}): {err}"))
    return issues


def field_value(line: str, card: dict, name: str) -> str:
    """Raw text of field `name` on a data line of `card` (fixed or free format)."""
    fields = card.get("fields") or []
    if "," in line:
        values = [p.strip() for p in line.split(",")]
    else:
        values = _split_fixed(line, [int(f.get("width") or DEFAULT_FIELD_WIDTH) for f in fields])
    for f, raw in zip(fields, values):
        if f.get("name") == name:
            return raw.strip()
    return ""


# Keywords whose last card repeats a variable number of times (composite layers,
# stacked-element layers). The next part's title can't be told apart from another
# layer line, so only the first part of these blocks is handled.
VARIABLE_LAYER_KEYWORDS = ("*PART_COMPOSITE", "*PART_STACKED_ELEMENTS")


def card_absent(card: dict, ircs: str) -> bool:
    """*PART_INERTIA's XL/YL/ZL card is only present when the part's IRCS = 1."""
    names = [f.get("name") for f in card.get("fields") or []]
    return names[:1] == ["XL"] and ircs != "1"


def _check_parts(blk: KeywordBlock, cards: list[dict], start: int) -> list[Issue]:
    """Check every part in a *PART-style block.

    Each part is a title line (free text, never checked) followed by one line per
    remaining card. Blank lines count as a card (all defaults). *PART_INERTIA's
    XL/YL/ZL card is only present when that part's IRCS = 1.
    """
    issues: list[Issue] = []
    lines = blk.data_lines
    first_part_only = blk.keyword.upper().startswith(VARIABLE_LAYER_KEYWORDS)
    i = start
    while i < len(lines):
        ircs = ""
        for card in cards:
            if i >= len(lines):
                break
            if card_absent(card, ircs):
                continue
            line_no, line = lines[i]
            i += 1
            if _is_heading_card(card):
                continue
            issues += _check_line(line_no, line, card, blk.keyword)
            ircs = field_value(line, card, "IRCS") or ircs
        if first_part_only:
            break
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
