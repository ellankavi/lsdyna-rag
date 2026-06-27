"""Generate Phase 3 prompt goldens (explain command, retrieval disabled).

With the chromadb stub on PYTHONPATH, KnowledgeBase.search() fails and
build_grounding() falls back to no retrieval — equivalent to RETRIEVED_K=0. So
the assembled prompt is a pure function of the deck + YAMLs and needs no model.

Output: data/fixtures/explain_prompt_golden.json
  [ {deck, question, system, user}, ... ]

Run from repo root:  PYTHONPATH=<stub> python make_phase3_goldens.py
"""

from __future__ import annotations

import json
from pathlib import Path

from deck import Deck
from explain_deck import build_prompt

QUESTION = "Explain what this deck simulates and the key keywords used."
VALIDATE_GOLDEN = Path("data/fixtures/validate_golden.jsonl")
OUT = Path("data/fixtures/explain_prompt_golden.json")
N = 6


def main() -> None:
    decks = []
    for line in open(VALIDATE_GOLDEN, encoding="utf-8"):
        line = line.strip()
        if line:
            decks.append(json.loads(line)["deck"])
    decks = decks[:N]

    out = []
    for rel in decks:
        path = str(Path("examples") / rel)
        ctx = Deck(path).grounding(QUESTION)  # retrieval skipped via stub
        assert ctx["retrieved"] == [], f"retrieval not disabled for {rel}"
        system, user = build_prompt(path, QUESTION, ctx)
        out.append({"deck": rel, "question": QUESTION, "system": system, "user": user})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(out)} explain-prompt goldens to {OUT}")


if __name__ == "__main__":
    main()
