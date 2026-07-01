"""Re-align ``$#`` column-header comments in an LS-DYNA deck.

LS-DYNA cards are strict fixed-width. Pre-processors emit a ``$# ...`` comment
above each card whose labels sit directly over the data columns underneath —
the visual ruler the user reads to spot misaligned fields. When a deck is
hand-written or LLM-generated those labels often drift, which makes
formatting errors hard to see. This script reformats every ``$#`` comment so
that each field name is right-aligned within the YAML-declared field width.

It mutates only ``$#`` comment lines; data lines, plain ``$`` comments, and
keyword lines are passed through verbatim. The N-th ``$#`` line within a
keyword block is aligned against the N-th card in that keyword's YAML.

Usage:
    python format_deck.py deck.k                 # print to stdout
    python format_deck.py deck.k --in-place      # rewrite in place (.bak kept)
    python format_deck.py deck.k -o fixed.k      # write to a new path
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys

from rag import KnowledgeBase

DEFAULT_WIDTH = 10
# Fortran-format types like "E20.0", "F10.3", "I8", "A16" — the number after the
# letter is the column width. Authoritative when the YAML's separate ``width``
# field disagrees (some parser entries store ``width: 10`` for ``type: E20.0``).
_FMT_WIDTH = re.compile(r"^[EFGIAL](\d+)", re.IGNORECASE)


def _field_width(f: dict) -> int:
    t = (f.get("type") or "").strip()
    m = _FMT_WIDTH.match(t)
    if m:
        return int(m.group(1))
    return int(f.get("width") or DEFAULT_WIDTH)


def _card_widths(card: dict) -> list[int]:
    return [_field_width(f) for f in (card.get("fields") or [])]


def _card_header_widths(card: dict) -> list[int]:
    # ``$#`` label widths come from YAML ``width`` only, ignoring any wider
    # Fortran-format width on the type. Real LS-DYNA decks treat the header
    # comment as a visual ruler aligned to the *nominal* card columns
    # (typically 10), not the underlying data field width (which may be 20
    # for E20.0 cards like *DEFINE_CURVE card 2). This keeps the header
    # compact and matches what pre-processors emit.
    return [int(f.get("width") or DEFAULT_WIDTH) for f in (card.get("fields") or [])]


def _card_types(card: dict) -> list[str]:
    return [(f.get("type") or "").upper() for f in (card.get("fields") or [])]


# Mesh-style keywords pack EID/PID/N1..N8 (or NID/X/Y/Z) onto ONE physical line,
# but their YAML schema splits them across multiple cards — so the card-by-card
# formatter can't realign them (a 10-token *ELEMENT_SOLID line matches neither the
# 2-field nor the 8-field card). These keywords use a flat per-field width vector
# instead, mirroring the parser's WIDTH_OVERRIDES. Short lists extend by repeating
# the last width (e.g. *ELEMENT_SOLID: all I8 for however many node IDs).
_MESH_BASE = {
    "*NODE":             [8, 16, 16, 16, 8, 8],
    "*ELEMENT_BEAM":     [8],
    "*ELEMENT_SHELL":    [8],
    "*ELEMENT_SOLID":    [8],
    "*ELEMENT_TSHELL":   [8],
    "*ELEMENT_DISCRETE": [8, 8, 8, 8, 8, 16, 8, 8],
    "*ELEMENT_MASS":     [8, 8, 16, 8],
    "*ELEMENT_INERTIA":  [8, 8, 16, 16, 16, 8],
    "*ELEMENT_SPH":      [8, 8, 16],
    "*ELEMENT_SEATBELT": [8],
    "*ELEMENT_PLOTEL":   [8],
}


def _mesh_widths(kw: str, line: str) -> list[int] | None:
    """Flat field widths for a mesh-style data line, or None if `kw` isn't one.
    Sized to cover the line (max of token count and 8-col slice count) so the
    slice-mode idempotency check in _realign_data sees the whole line."""
    kw = kw.upper()
    if kw == "*NODE":
        return list(_MESH_BASE["*NODE"])
    if kw.startswith("*ELEMENT_"):
        base = list(_MESH_BASE.get(kw, [8]))   # unlisted *ELEMENT_ variants → all I8
        # Size to cover the FULL line (incl. trailing padding) so the slice-mode
        # idempotency check in _realign_data sees the whole line and preserves an
        # already-valid 8-col line — even when EID/PID run together with no space
        # (whitespace-tokenising such a line would corrupt it).
        ntok = len(line.split())
        nslice = (len(line) + 7) // 8
        n = max(ntok, nslice, len(base))
        if len(base) < n:
            base = base + [base[-1]] * (n - len(base))
        return base[:n]
    return None


def _realign_data(line: str, widths: list[int], types: list[str]) -> str:
    """Right-align whitespace-separated tokens in a data line to `widths`.

    Two-mode strategy:
      - **Slice mode** (preferred): slice the line into per-field windows and
        right-justify each. Idempotent on well-formed decks AND preserves
        sparse fields — a value that sits in field 7 with fields 1-6 blank
        stays in field 7. Detected when every slice's stripped content holds
        at most one whitespace-free token AND the line fits in sum(widths).
      - **Tokenise mode** (fallback): when the line is misaligned (slice
        produces a chunk with interior whitespace, or the line overflows the
        expected total width), repack tokens left-to-right into the widths.
        Loses sparse positioning, but rescues LLM-mangled lines.

    Returns the original line unchanged when neither is safe:
      - free-format card (commas in line)
      - any field's type contains 'C' (Fortran character) — those slots hold
        free text that whitespace-tokenisation would shred.
      - token count exceeds field count (probably a different card)
      - empty line
    """
    if not widths or not types or not line.strip():
        return line
    if "," in line:
        return line
    if any("C" in t for t in types):
        return line

    # Try slice mode. Pad to total width so short lines slice cleanly.
    total = sum(widths)
    if len(line) <= total:
        padded = line.ljust(total)
        pos = 0
        slice_ok = True
        for w in widths:
            seg = padded[pos:pos + w]
            pos += w
            stripped = seg.strip()
            if not stripped:
                continue
            # A clean slice holds exactly one whitespace-free token...
            if any(c.isspace() for c in stripped):
                slice_ok = False
                break
            # ...and that token must sit flush against the slice's right edge,
            # i.e. no trailing whitespace inside the slice. A trailing space
            # means the value isn't right-justified to its field column.
            if seg[-1] == " ":
                slice_ok = False
                break
        if slice_ok:
            # Already well-formed — preserve byte-for-byte (idempotent).
            return line

    # Tokenise fallback for misaligned / overflowing lines.
    tokens = line.split()
    if not tokens or len(tokens) > len(widths):
        return line
    return "".join(tok.rjust(w) for tok, w in zip(tokens, widths))


def _realign_header(line: str, widths: list[int]) -> str:
    """Right-align labels in `line` (a ``$# ...`` comment) to `widths`.

    The first label is rendered as ``"$#" + label.rjust(widths[0] - 2)`` so it
    ends at the same column as the first data field. Subsequent labels are
    right-justified in their own widths. Extra labels (more than `widths`
    has slots for) fall back to ``DEFAULT_WIDTH`` rather than being dropped.
    """
    body = line.lstrip()
    if not body.startswith("$#"):
        return line
    labels = body[2:].split()
    if not labels:
        return line
    parts: list[str] = []
    w0 = max(0, widths[0] - 2) if widths else max(0, DEFAULT_WIDTH - 2)
    parts.append("$#" + labels[0].rjust(w0))
    for i, label in enumerate(labels[1:], start=1):
        w = widths[i] if i < len(widths) else DEFAULT_WIDTH
        parts.append(label.rjust(w))
    return "".join(parts)


def _match_card(labels: list[str], cards: list[dict], start: int) -> int | None:
    """Find the next card (>= `start`) whose field count equals len(labels)."""
    n = len(labels)
    for i in range(start, len(cards)):
        if len(cards[i].get("fields") or []) == n:
            return i
    return None


def format_deck(path: str, kb: KnowledgeBase) -> str:
    """Return the deck text with all ``$#`` column-headers re-aligned and
    numeric data lines right-justified to the schema field widths.

    ``$#`` headers map to cards by **label count** (not source order). That
    matters because pre-processors often emit no ``$#`` for free-text cards
    (e.g. ``*PART``'s HEADING line, ``*INCLUDE``'s filename), so a positional
    counter would put the header on the wrong card. Free-text data lines are
    detected via field type (any 'C') and left untouched."""
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        raw_text = f.read()
    # Preserve the original line terminator (LF vs CRLF) so we don't silently
    # convert a Windows-edited deck on every format.
    eol = "\r\n" if "\r\n" in raw_text else "\n"
    lines = raw_text.replace("\r\n", "\n").split("\n")
    # split() on a trailing "\n" produces a phantom empty last element — drop it
    # so we don't emit an extra blank line.
    if lines and lines[-1] == "":
        lines.pop()

    out: list[str] = []
    cards: list[dict] = []
    active: dict | None = None
    cur_kw: str = ""
    next_search = 0

    for raw in lines:
        stripped = raw.lstrip()

        if stripped.startswith("*"):
            kw = stripped.split()[0].upper()
            cur_kw = kw
            data = kb.get(kw)
            cards = (data or {}).get("cards") or []
            active = cards[0] if cards else None
            next_search = 0
            out.append(raw)
            continue

        if stripped.startswith("$#"):
            labels = stripped[2:].split()
            match = _match_card(labels, cards, next_search) if labels else None
            if match is not None:
                widths = _card_header_widths(cards[match])
                if widths:
                    out.append(_realign_header(raw, widths))
                    active = cards[match]
                    next_search = match + 1
                    continue
            out.append(raw)
            continue

        if stripped.startswith("$"):
            out.append(raw)
            continue

        # Data line. Mesh-style keywords (*NODE/*ELEMENT_*) use a flat per-field
        # width vector (their data spans one line but multiple YAML cards);
        # everything else reformats against the active card.
        mesh = _mesh_widths(cur_kw, raw) if cur_kw else None
        if mesh is not None:
            out.append(_realign_data(raw, mesh, ["I"] * len(mesh)))
        elif active is not None:
            out.append(_realign_data(raw, _card_widths(active), _card_types(active)))
        else:
            out.append(raw)

    return eol.join(out) + eol


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", help="Deck file (.k/.key/.inc)")
    ap.add_argument("-o", "--output", help="Write to this path instead of stdout")
    ap.add_argument("--in-place", action="store_true",
                    help="Rewrite the input file; original saved as <path>.bak")
    ap.add_argument("--yaml-dir", default="keyword_yaml")
    args = ap.parse_args()

    if not os.path.exists(args.path):
        print(f"missing: {args.path}", file=sys.stderr)
        sys.exit(2)

    kb = KnowledgeBase(yaml_dir=args.yaml_dir)
    text = format_deck(args.path, kb)

    if args.in_place:
        shutil.copyfile(args.path, args.path + ".bak")
        with open(args.path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print(f"rewrote {args.path} (original → {args.path}.bak)", file=sys.stderr)
    elif args.output:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
