"""Generate golden outputs for the Phase 2 deck-layer ports.

Runs the Python validate_deck + format_deck over every deck in examples/ and
writes the results as fixtures the Rust/Go ports must reproduce byte-for-byte.

Outputs:
  data/fixtures/validate_golden.jsonl     {deck, issues:[{line,severity,keyword,message}]}
  data/fixtures/format_golden/<relpath>   formatted deck text

Run from repo root:  python make_phase2_goldens.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from rag import KnowledgeBase
from deck import Deck
from format_deck import format_deck

EXAMPLES = Path("examples")
OUT_VALIDATE = Path("data/fixtures/validate_golden.jsonl")
OUT_FORMAT = Path("data/fixtures/format_golden")
# Second pass: Python's format applied to the once-formatted output. Python's
# format is NOT idempotent, so this captures the real expected second-pass
# output for the ports to match (a fidelity check on already-formatted input).
OUT_FORMAT2 = Path("data/fixtures/format2_golden")

# Treat these as decks; skip anything else (READMEs, etc.).
DECK_EXTS = {".k", ".key", ".inc", ".i", ".rk", ".dyn", ".kx"}

# Skip giant mesh decks (up to 170 MB) — they're pure *NODE/*ELEMENT data where
# the format/validate logic is uninteresting, and golden copies would be huge.
# The hand-written decks that exercise the interesting paths are all well under
# this. Big decks can be spot-checked separately later.
MAX_BYTES = 1_000_000


def is_deck(p: Path) -> bool:
    if not p.is_file():
        return False
    if p.stat().st_size > MAX_BYTES:
        return False
    if p.suffix.lower() in DECK_EXTS:
        return True
    # Handle odd names like "model.k 2" (suffix parsing fails) by sniffing.
    name = p.name.lower()
    return any(f".{e.strip('.')} " in name + " " for e in DECK_EXTS)


def main() -> None:
    kb = KnowledgeBase()
    OUT_FORMAT.mkdir(parents=True, exist_ok=True)
    OUT_VALIDATE.parent.mkdir(parents=True, exist_ok=True)

    decks = sorted(p for p in EXAMPLES.rglob("*") if is_deck(p))
    n_val, n_fmt, n_err = 0, 0, 0

    with open(OUT_VALIDATE, "w", encoding="utf-8") as vf:
        for p in decks:
            rel = p.relative_to(EXAMPLES).as_posix()
            try:
                deck = Deck(str(p), kb=kb)
                issues = deck.validate()
                vf.write(json.dumps({
                    "deck": rel,
                    "issues": [
                        {"line": i.line, "severity": i.severity,
                         "keyword": i.keyword, "message": i.message}
                        for i in issues
                    ],
                }, ensure_ascii=False) + "\n")
                n_val += 1
            except Exception as e:
                print(f"  validate FAILED {rel}: {e}")
                n_err += 1
                continue

            try:
                text = format_deck(str(p), kb)
                outp = OUT_FORMAT / rel
                outp.parent.mkdir(parents=True, exist_ok=True)
                with open(outp, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                # Second pass: format the once-formatted file again.
                text2 = format_deck(str(outp), kb)
                outp2 = OUT_FORMAT2 / rel
                outp2.parent.mkdir(parents=True, exist_ok=True)
                with open(outp2, "w", encoding="utf-8", newline="") as f:
                    f.write(text2)
                n_fmt += 1
            except Exception as e:
                print(f"  format FAILED {rel}: {e}")
                n_err += 1

    print(f"decks: {len(decks)}  validate goldens: {n_val}  "
          f"format goldens: {n_fmt}  errors: {n_err}")


if __name__ == "__main__":
    main()
