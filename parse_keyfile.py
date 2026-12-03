"""
LS-DYNA keyfile (input deck) parser.

A deck is a sequence of keyword blocks. Each block starts with a line whose
first non-whitespace character is "*" and runs until the next such line.
Lines starting with "$" are comments and do NOT belong to the data of the
preceding keyword (they're just annotations). All other lines — including
blank lines — are data lines and are preserved verbatim (LS-DYNA cards are
strict fixed-width).

Special markers:
  *KEYWORD  — file header, no data
  *END      — explicit end-of-file marker

This module is the shared foundation for the whole pipeline. All other scripts
import `parse_keyfile`, `find_yaml`, `unique_keywords`, `deck_title`, and
`SKIP_KEYWORDS` from here.
"""

import functools
import os
import re
from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class KeywordBlock:
    keyword: str               # canonical *UPPERCASE form
    raw_keyword: str           # exactly as written in the file
    line_number: int           # 1-based line of the keyword line
    comments: List[Tuple[int, str]] = field(default_factory=list)   # (line_no, text)
    data_lines: List[Tuple[int, str]] = field(default_factory=list) # (line_no, raw_line_no_newline)

    def data_text(self) -> str:
        return "\n".join(d for _, d in self.data_lines)


def parse_keyfile(path: str) -> List[KeywordBlock]:
    blocks: List[KeywordBlock] = []
    current: KeywordBlock | None = None

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for i, raw in enumerate(f, start=1):
            line = raw.rstrip("\n").rstrip("\r")
            stripped = line.lstrip()

            if stripped.startswith("*"):
                kw_token = stripped.split()[0] if stripped.split() else stripped
                current = KeywordBlock(
                    keyword=kw_token.upper(),
                    raw_keyword=kw_token,
                    line_number=i,
                )
                blocks.append(current)
                continue

            if stripped.startswith("$"):
                if current is not None:
                    current.comments.append((i, line))
                continue

            if current is not None:
                current.data_lines.append((i, line))

    return blocks


@functools.lru_cache(maxsize=2048)
def find_yaml_kind(keyword: str, yaml_dir: str) -> tuple[str | None, str]:
    """Resolve a *KEYWORD to (yaml_path, match_kind).

    match_kind is one of:
      "exact"  — the keyword's own YAML exists (CONTROL_THERMAL_TIMESTEP.yaml)
      "plural" — matched only after a singular/plural toggle of the last token
                 (DEFINE_COORDINATE_NODE ↔ DEFINE_COORDINATE_NODES; also absorbs
                 deck-side typos like *PARTS → *PART)
      "double" — matched via pydyna's doubled-name base convention
                 (*PART → PART_PART, *HOURGLASS → HOURGLASS_HOURGLASS, also
                 KEYWORD/PARAMETER/NODE/INCLUDE). Only fires against the pydyna
                 KB; harmless against the old KB where no such file exists.
      "alias"  — a *SET_x base resolved to its list variant (*SET_PART →
                 SET_PART_LIST), pydyna's storage form for the bare SET keyword.
      "prefix" — matched only by dropping trailing underscore segments
                 (CONTROL_THERMAL → CONTROL; a coarse fallback for un-expanded
                 option variants)
      "none"   — no YAML found

    Resolution stays lenient (RAG/formatter still work on messy decks); callers
    that care about strictness (e.g. the validator) can warn when the kind is not
    "exact". Cached per (keyword, yaml_dir).
    """
    name = keyword.lstrip("*").upper()

    def _try(stem: str) -> str | None:
        p = os.path.join(yaml_dir, f"{stem}.yaml")
        return p if os.path.exists(p) else None

    # 1. Exact.
    hit = _try(name)
    if hit:
        return hit, "exact"

    # 2. Singular/plural toggle of the last token.
    alt = name + "S" if not name.endswith("S") else name[:-1]
    hit = _try(alt)
    if hit:
        return hit, "plural"

    # 3. pydyna base-name conventions (no-op against the old PDF-derived KB):
    #    3a. doubled name  *PART → PART_PART, *HOURGLASS → HOURGLASS_HOURGLASS.
    hit = _try(f"{name}_{name}")
    if hit:
        return hit, "double"
    #    3b. bare *SET_x stored as its list variant  *SET_PART → SET_PART_LIST.
    if name.startswith("SET_"):
        hit = _try(f"{name}_LIST")
        if hit:
            return hit, "alias"

    # 4. Progressively shorter underscore prefixes, each with singular/plural.
    parts = name.split("_")
    while len(parts) > 1:
        parts.pop()
        stem = "_".join(parts)
        hit = _try(stem) or _try(stem + "S" if not stem.endswith("S") else stem[:-1])
        if hit:
            return hit, "prefix"
    return None, "none"


def find_yaml(keyword: str, yaml_dir: str) -> str | None:
    """Resolve a *KEYWORD to a YAML path (or None). Thin wrapper over
    :func:`find_yaml_kind` that discards the match kind — preserves the original
    signature used across the codebase."""
    return find_yaml_kind(keyword, yaml_dir)[0]


# ---------------------------------------------------------------------------
# Deck-level helpers used by multiple scripts
# ---------------------------------------------------------------------------

# Keywords that are file-structure markers, not simulation content.
SKIP_KEYWORDS = {"*KEYWORD", "*END", "*TITLE"}


def unique_keywords(blocks: List[KeywordBlock],
                    skip: set = SKIP_KEYWORDS) -> List[str]:
    """Return distinct keyword strings in first-encounter order, omitting `skip`.

    Used by summarize_examples, explain_deck, and audit_examples to collect
    the set of simulation keywords without structural markers.
    """
    seen: set = set()
    result: List[str] = []
    for b in blocks:
        if b.keyword in skip or b.keyword in seen:
            continue
        seen.add(b.keyword)
        result.append(b.keyword)
    return result


def deck_title(blocks: List[KeywordBlock]) -> str:
    """Return the first data line of a *TITLE block, or '' if absent."""
    for b in blocks:
        if b.keyword == "*TITLE" and b.data_lines:
            return b.data_lines[0][1].strip()
    return ""


# ---------------------------------------------------------------------------
# Pretty-print helpers (CLI demo / __main__)
# ---------------------------------------------------------------------------


def summarize(path: str, yaml_dir: str = "keyword_yaml2"):
    blocks = parse_keyfile(path)
    print(f"\n{'=' * 78}")
    print(f"DECK: {path}")
    print(f"{'=' * 78}")
    print(f"Total keyword blocks: {len(blocks)}")

    seen = {}
    for b in blocks:
        seen.setdefault(b.keyword, []).append(b)

    print(f"Unique keywords: {len(seen)}")
    print()
    for kw, blks in seen.items():
        n = len(blks)
        yaml_path = find_yaml(kw, yaml_dir)
        marker = "✓" if yaml_path else "✗"
        suffix = f"  → {os.path.basename(yaml_path)}" if yaml_path else "  (no YAML found)"
        print(f"  {marker} {kw:45s} ×{n}{suffix}")


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        summarize(path)
