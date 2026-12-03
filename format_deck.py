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
from validate_deck import VARIABLE_LAYER_KEYWORDS, card_absent, field_value

DEFAULT_WIDTH = 10

# ---------------------------------------------------------------------------
# Option-suffix leading cards (pydyna KB only)
# ---------------------------------------------------------------------------
# pydyna keeps _TITLE/_ID/_ID_TITLE DRY: the base keyword's YAML holds only its
# own cards, and the shared leading card(s) that a suffix adds live in
# third_party/pydyna/additional-cards.json. When a deck keyword carries such a
# suffix, we prepend the matching shared card so the title/ID line aligns to a
# wide A-field (and is thus left verbatim) instead of the base card's numeric
# fields. Only applied to docs with ``source: pydyna*`` (every doc in the KB).
_SHARED_CARDS = {
    "TITLE":    [{"name": "TITLE", "type": "A", "width": 80}],
    "ID":       [{"name": "ID", "type": "I", "width": 10}],
    "ID_TITLE": [{"name": "ID", "type": "I", "width": 10},
                 {"name": "TITLE", "type": "A", "width": 80}],
}


def _is_heading_card(card: dict) -> bool:
    """True if `card` is a standalone TITLE/HEADING line: every field is a wide
    string (type A, width >= 16). It holds one free-text line (a part/keyword
    name); the data that follows belongs to the next card."""
    fields = card.get("fields") or []
    if not fields:
        return False
    return all(
        (f.get("type") or "").upper().startswith("A")
        and int(f.get("width") or DEFAULT_WIDTH) >= 16
        for f in fields
    )


def _option_prefix_cards(keyword: str) -> list[dict]:
    """Shared leading card(s) a *KEYWORD's option suffix contributes, or []."""
    name = keyword.lstrip("*").upper()
    if name.endswith("_ID_TITLE"):
        fields = _SHARED_CARDS["ID_TITLE"]
    elif name.endswith("_TITLE"):
        fields = _SHARED_CARDS["TITLE"]
    elif name.endswith("_ID"):
        fields = _SHARED_CARDS["ID"]
    else:
        return []
    return [{"card": "T", "fields": fields}]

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
# instead (inherited from the retired PDF parser). Short lists extend by repeating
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
        A line whose fields are cleanly separated but not all flush to their
        column's right edge (e.g. a value typed into DTMIN one column short)
        is right-justified *per field* — the value stays in its own field
        rather than being repacked leftward.
      - **Tokenise mode** (fallback): when the line is misaligned so a value
        can no longer be attributed to a single field (a slice holds two
        tokens, a value straddles a field boundary, or the line overflows the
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
    # Wide alphanumeric fields (A80 filename / TITLE / HEADING, A16 …) hold free
    # text spanning the whole field. Right-justifying that text would shove a
    # filename or heading to column 80. Leave such lines verbatim. (Short A-codes
    # like A10 element-type strings are still formatted.)
    if any(t.startswith("A") and w >= 16 for t, w in zip(types, widths)):
        return line

    # Try slice mode. Pad to total width so short lines slice cleanly. Measure
    # against the content width (trailing whitespace is fixed-width pad): an
    # already-right-justified value with trailing blanks, or a sparse field with
    # trailing blanks, must be recognised as well-formed and preserved rather
    # than tokenised (which would collapse sparse positioning).
    total = sum(widths)
    core = line.rstrip()
    if len(core) <= total:
        padded = core.ljust(total)
        pos = 0
        slice_ok = True          # every populated slice: single token, flush-right
        clean = True             # every populated slice: single token (maybe not flush)
        per_field: list[tuple[int, str | None]] = []
        for w in widths:
            seg = padded[pos:pos + w]
            pos += w
            stripped = seg.strip()
            if not stripped:
                per_field.append((w, None))
                continue
            # A clean slice holds exactly one whitespace-free token...
            if any(c.isspace() for c in stripped):
                clean = False
                slice_ok = False
                break
            per_field.append((w, stripped))
            # ...and, to be already well-formed, that token must sit flush
            # against the slice's right edge (no trailing whitespace inside the
            # slice). A trailing space means the value isn't right-justified to
            # its field column — fixable in place without moving it to another
            # field, so we don't break here (unlike interior whitespace).
            if seg[-1] == " ":
                slice_ok = False
        if slice_ok:
            # Already well-formed — preserve byte-for-byte (idempotent).
            return line
        if clean:
            # Fields are cleanly separated but at least one value isn't flush to
            # its field's right edge. Right-justify each value *within its own
            # field*, fixing the misalignment while preserving sparse positioning
            # (a value in field 3 stays in field 3 — never repacked leftward).
            # Only trust this when slicing recovered exactly the same token
            # sequence as a plain split; otherwise a value straddled a field
            # boundary and must not be chopped — fall through to tokenise.
            toks = [t for _, t in per_field if t is not None]
            if toks == line.split():
                last = max(i for i, (_, t) in enumerate(per_field) if t is not None)
                return "".join(
                    ("" if t is None else t).rjust(w)
                    for w, t in per_field[:last + 1]
                )

    # Tokenise fallback for misaligned / overflowing lines.
    tokens = line.split()
    if not tokens or len(tokens) > len(widths):
        return line
    return "".join(tok.rjust(w) for tok, w in zip(tokens, widths))


# A token that is purely a number (int/float, optional sign/exponent). Ruler
# labels are field *names* (pid, n1, qr/irid) — never bare numbers. A comment
# whose tokens are all numeric is a commented-out DATA line, not a ruler, and
# must not be realigned even if its token count happens to match a card.
_NUMERIC_TOKEN = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eEdD][+-]?\d+)?$")


def _labels_are_rulerish(labels: list[str]) -> bool:
    """True if `labels` look like column headers rather than commented data."""
    if not labels:
        return False
    return not all(_NUMERIC_TOKEN.match(t) for t in labels)


_MARKER_RE = re.compile(r"^\$+#?")


def _comment_marker(stripped: str) -> str:
    """The leading comment marker of a ``$`` line: the run of ``$`` plus an
    optional trailing ``#`` (so ``$``, ``$#``, ``$$$$``, ``$$$#`` all normalise)."""
    m = _MARKER_RE.match(stripped)
    return m.group(0) if m else "$"


def _norm_label(s: str) -> str:
    return s.strip().lower()


def _labels_match_fields(labels: list[str], card: dict) -> bool:
    """True if `labels` are this card's column ruler: enough of them equal the
    card's field names. Real pre-processor rulers reproduce the manual field
    names (pid, secid, qr/irid, n1 …); banners ($$$$ ...), prose, and
    commented-out data do not. Threshold is lenient (>= half) to tolerate the
    odd renamed label while still rejecting non-rulers."""
    names = {_norm_label(f.get("name") or "") for f in (card.get("fields") or [])}
    names.discard("")
    if not names:
        return False
    hits = sum(1 for lb in labels if _norm_label(lb) in names)
    return hits * 2 >= len(labels)  # at least half the labels are real field names


def _realign_header(line: str, widths: list[int], marker: str = "$#") -> str:
    """Right-align labels in `line` (a ``$``/``$#`` ruler comment) to `widths`.

    The original comment marker (``$#`` or plain ``$``) is preserved. The first
    label ends at the same column as the first data field; subsequent labels are
    right-justified in their own widths. Extra labels (more than `widths` has
    slots for) fall back to ``DEFAULT_WIDTH`` rather than being dropped.
    """
    body = line.lstrip()
    if not body.startswith("$"):
        return line
    labels = body[len(marker):].split()
    if not labels:
        return line
    first_w = widths[0] if widths else DEFAULT_WIDTH
    parts: list[str] = []
    w0 = max(0, first_w - len(marker))
    parts.append(marker + labels[0].rjust(w0))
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


def format_deck(path: str, kb: KnowledgeBase,
                warnings: list | None = None) -> str:
    """Return the deck text with all ``$#`` column-headers re-aligned and
    numeric data lines right-justified to the schema field widths.

    ``$#`` headers map to cards by **label count** (not source order). That
    matters because pre-processors often emit no ``$#`` for free-text cards
    (e.g. ``*PART``'s HEADING line, ``*INCLUDE``'s filename), so a positional
    counter would put the header on the wrong card. Free-text data lines are
    detected via field type (any 'C') and left untouched.

    If a ``warnings`` list is supplied, every data line the formatter could not
    confidently handle is appended as ``(line_no, reason, text)`` — non-
    destructively (the line is still emitted unchanged). Warned cases:
      - a data line with more tokens than its card has fields ("not understood
        — does not match card <keyword>");
      - any emitted line wider than 80 columns ("exceeds 80 columns")."""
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
    active_idx: int | None = None
    cards0_heading = False   # pydyna keyword whose card 0 is a TITLE/HEADING line
    part_ircs = ""           # IRCS of the current *PART_INERTIA part
    rest_verbatim = False    # past the first part of a composite/stacked block
    cur_kw: str = ""
    next_search = 0

    def warn(idx: int, reason: str, text: str):
        if warnings is not None:
            warnings.append((idx + 1, reason, text.rstrip("\r\n")))

    for idx, raw in enumerate(lines):
        stripped = raw.lstrip()

        if stripped.startswith("*"):
            kw = stripped.split()[0].upper()
            cur_kw = kw
            data = kb.get(kw)
            cards = (data or {}).get("cards") or []
            # pydyna KB: prepend the shared _TITLE/_ID leading card(s) the deck
            # keyword's suffix implies (see _option_prefix_cards). The old KB
            # bakes headings into each keyword, so leave it untouched.
            src_pydyna = str((data or {}).get("source", "")).startswith("pydyna")
            if src_pydyna:
                cards = _option_prefix_cards(kw) + cards
            active = cards[0] if cards else None
            active_idx = 0 if cards else None
            # (title, data) cycling only for the pydyna KB, whose *PART-style
            # keywords model a leading TITLE/HEADING card. The old KB bakes
            # headings into card 1, so it is left exactly as before.
            cards0_heading = src_pydyna and bool(cards) and _is_heading_card(cards[0])
            part_ircs = ""
            rest_verbatim = False
            next_search = 0
            out.append(raw)
            continue

        # Comment lines ($#, $, $$$$ …) are ALWAYS emitted verbatim. Preprocessor
        # ruler conventions vary too much to realign reliably, so we never rewrite
        # them. They are still read (read-only) to SELECT the active card that the
        # data lines below align to — e.g. a `$  dt/cycl  lcdt` ruler tells us the
        # data belongs to card 1 of *DATABASE_BINARY (card 0 is the A80 FNAME).
        if stripped.startswith("$#"):
            # Legacy `$#` ruler: select the active card by label COUNT.
            labels = stripped[2:].split()
            match = _match_card(labels, cards, next_search) if labels else None
            if match is not None and _card_header_widths(cards[match]):
                active = cards[match]
                active_idx = match
                next_search = match + 1
            out.append(raw)
            continue

        if stripped.startswith("$"):
            # Plain `$` (or `$$$$`) ruler: select the active card by NAME match (a
            # ruler is a comment whose tokens are this card's field names). Banners,
            # prose, and commented-out data fail the match and simply don't move the
            # pointer. Either way the line itself is emitted unchanged.
            marker = _comment_marker(stripped)
            labels = stripped[len(marker):].split()
            if labels and _labels_are_rulerish(labels):
                match = _match_card(labels, cards, next_search)
                if (match is not None and _labels_match_fields(labels, cards[match])
                        and _card_header_widths(cards[match])):
                    active = cards[match]
                    active_idx = match
                    next_search = match + 1
            out.append(raw)
            continue

        # Data line. Mesh-style keywords (*NODE/*ELEMENT_*) use a flat per-field
        # width vector (their data spans one line but multiple YAML cards);
        # everything else reformats against the active card.
        mesh = _mesh_widths(cur_kw, raw) if cur_kw else None
        if mesh is not None:
            formatted = _realign_data(raw, mesh, ["I"] * len(mesh))
        elif rest_verbatim:
            # Composite/stacked layers repeat a variable number of times, so after
            # the first part a title can't be told from a layer line: leave as is.
            formatted = raw
        else:
            # pydyna keywords whose card 0 is a TITLE/HEADING (e.g. *PART) list
            # repeating card groups: each entity is one title line (card 0, wide-A,
            # left verbatim) followed by its data line(s). LS-DYNA lays these out in
            # strict card order, so we cycle the active card POSITIONALLY (mod the
            # card count) rather than guessing from content — which correctly keeps
            # a part name that contains digits (e.g. "spring 101") on the title card.
            # Blank lines count too: a blank title (or an all-default card) is
            # still one card.
            if cards0_heading and active_idx is not None:
                active = cards[active_idx]
            if active is not None:
                formatted = _realign_data(raw, _card_widths(active), _card_types(active))
            else:
                formatted = raw
            if cards0_heading and active_idx is not None and cards:
                # Advance to the next card of this part. *PART_INERTIA's XL card
                # only exists when IRCS = 1; after the last card a new part starts.
                part_ircs = field_value(formatted, active, "IRCS") or part_ircs
                active_idx += 1
                if active_idx < len(cards) and card_absent(cards[active_idx], part_ircs):
                    active_idx += 1
                if active_idx >= len(cards):
                    active_idx = 0
                    part_ircs = ""
                    rest_verbatim = cur_kw.startswith(VARIABLE_LAYER_KEYWORDS)
        out.append(formatted)
        # The one reliable "this line is wrong" signal the formatter can give
        # without full multi-card tracking: an LS-DYNA card must fit in 80
        # columns. A wider line is malformed (bad widths, fused fields, a mesh
        # line written too wide) and is flagged for inspection. Generic
        # "line not understood" flagging needs per-card tracking of which card a
        # data line belongs to (flag-value semantics) — out of scope here.
        # Measure content width only — trailing whitespace is fixed-width pad,
        # not data, so it must not trip the 80-column check.
        if len(formatted.rstrip()) > 80:
            warn(idx, "exceeds 80 columns — inspect (bad field widths?)", formatted)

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
    warnings: list = []
    text = format_deck(args.path, kb, warnings=warnings)
    if warnings:
        print(f"⚠ {len(warnings)} line(s) need inspection:", file=sys.stderr)
        for lineno, reason, txt in warnings:
            print(f"  line {lineno}: {reason}", file=sys.stderr)
            print(f"    {txt}", file=sys.stderr)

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
