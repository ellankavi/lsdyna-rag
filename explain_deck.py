"""LS-DYNA deck explainer.

Parse a deck, retrieve grounding YAMLs (exact lookup for keywords in the
deck + vector search for the question terms), and ask Claude to answer
the user's question grounded in that context.

Usage:
    export ANTHROPIC_API_KEY=sk-ant-...
    python explain_deck.py examples/airbag.deploy.k "what is being simulated?"
    python explain_deck.py examples/mat24-table.k "what material is used and why?"
    python explain_deck.py examples/damping.tire.k "explain the damping setup"
"""

from __future__ import annotations

import argparse
import os
import sys

from parse_keyfile import KeywordBlock, deck_title, unique_keywords
from rag import KnowledgeBase, load_yaml
from llm_client import make_client, DEFAULT_MODELS

MODEL = "claude-sonnet-4-6"
MAX_DECK_LINES = 4000        # cap on raw-deck excerpt
MAX_DATA_LINES_PER_BLOCK = 4 # how many data lines per block to keep
MAX_FIELDS_IN_DIGEST = 6     # how many fields to include per keyword
RETRIEVED_K = 5              # how many extra YAMLs the vector search pulls in

SKIP = {"*KEYWORD", "*END", "*COMMENT", "*TITLE"}


# ---------------------------------------------------------------------------
# Context building
# ---------------------------------------------------------------------------

def deck_excerpt(blocks, max_lines: int = MAX_DECK_LINES,
                 max_data_per_block: int = MAX_DATA_LINES_PER_BLOCK) -> str:
    """Compact view of the deck: each keyword + its first few data lines.
    Mesh data (huge *NODE / *ELEMENT_* blocks) is collapsed to a count."""
    out = []
    line_count = 0
    for blk in blocks:
        if blk.keyword in SKIP:
            continue
        out.append(f"\n{blk.raw_keyword}    [line {blk.line_number}]")
        line_count += 1
        is_mesh = blk.keyword.startswith(("*NODE", "*ELEMENT_"))
        if is_mesh:
            out.append(f"  ... {len(blk.data_lines)} mesh data lines (elided) ...")
            line_count += 1
            continue
        for ln, data in blk.data_lines[:max_data_per_block]:
            out.append(f"  {data}")
            line_count += 1
            if line_count >= max_lines:
                out.append("\n  ... (deck excerpt truncated) ...")
                return "\n".join(out)
        if len(blk.data_lines) > max_data_per_block:
            out.append(f"  ... ({len(blk.data_lines) - max_data_per_block} more data lines)")
            line_count += 1
    return "\n".join(out)


def keyword_digest(data: dict) -> str:
    """One-keyword summary: name, category, purpose, top fields."""
    lines = [f"### {data.get('keyword', '')}  (category: {data.get('category', '')})"]
    purpose = (data.get("purpose") or "").strip()
    if purpose:
        lines.append(f"Purpose: {purpose}")
    cards = data.get("cards") or []
    if cards:
        first = cards[0]
        fields = (first.get("fields") or [])[:MAX_FIELDS_IN_DIGEST]
        if fields:
            lines.append(f"Card 1 fields:")
            for f in fields:
                name = f.get("name") or "?"
                ftype = f.get("type") or "?"
                desc = (f.get("desc") or "").strip().replace("\n", " ")
                if len(desc) > 140:
                    desc = desc[:137] + "..."
                line = f"  {name:<10s} {ftype:<2s}"
                if "default" in f:
                    line += f"  default={f['default']}"
                if desc:
                    line += f"  — {desc}"
                lines.append(line)
        if len(cards) > 1:
            lines.append(f"  (+{len(cards) - 1} more card(s) defined in YAML)")
    return "\n".join(lines)


def build_grounding(blocks: list[KeywordBlock], kb: KnowledgeBase,
                    question: str, k: int = RETRIEVED_K) -> dict:
    """Build LLM grounding context for a question about a parsed deck.

    Used by ``Deck.grounding()``. For each unique keyword in `blocks`,
    looks up the YAML in `kb`. Then performs a vector search on
    `question` to surface up to `k` additional YAMLs that aren't in the
    deck but may be relevant.

    Returns a dict::

        {
            "title":      <str>,        # *TITLE block content (or "")
            "blocks":     <list>,       # the input blocks (passed through)
            "deck_yamls": {kw: data},   # one entry per resolved deck keyword
            "unresolved": [<kw>, ...],  # deck keywords with no YAML match
            "retrieved":  [data, ...],  # extra YAMLs from vector search
        }
    """
    in_deck_kws = unique_keywords(blocks, skip=SKIP)

    deck_yamls: dict[str, dict] = {}
    unresolved: list[str] = []
    for kw in in_deck_kws:
        data = kb.get(kw)
        if data:
            deck_yamls[kw] = data
        else:
            unresolved.append(kw)

    # Vector search surfaces relevant keywords NOT in the deck (e.g. related
    # contact or control settings commonly used alongside what's here).
    extra: list[dict] = []
    try:
        hits = kb.search(question, k=k)
        for h in hits:
            if h["keyword"] in deck_yamls:
                continue
            extra.append(load_yaml(h["yaml_path"]))
    except Exception as e:
        # Vector DB might not be built yet — proceed without retrieval.
        print(f"(retrieval skipped: {e})", file=sys.stderr)

    return {
        "title": deck_title(blocks),
        "blocks": blocks,
        "deck_yamls": deck_yamls,
        "unresolved": unresolved,
        "retrieved": extra,
    }


def build_prompt(deck_path: str, question: str, ctx: dict) -> tuple[str, str]:
    """Return (system, user_message)."""

    system = (
        "You are an LS-DYNA expert assisting an engineer. "
        "Answer the question using ONLY the provided keyword documentation "
        "and deck excerpt as ground truth. If the answer cannot be inferred "
        "from the provided context, say so directly. Cite specific *KEYWORD "
        "names and field names when explaining behavior. Be concise and "
        "technically precise — engineers prefer specifics over hedging."
    )

    parts = []
    parts.append(f"# Deck: {deck_path}")
    if ctx["title"]:
        parts.append(f"Title: {ctx['title']}")
    if ctx["unresolved"]:
        parts.append(f"Unresolved keywords (no YAML available): "
                     + ", ".join(ctx["unresolved"]))

    parts.append("\n---\n# Deck excerpt (data lines past the first few elided)")
    parts.append(deck_excerpt(ctx["blocks"]))

    parts.append("\n---\n# Keyword documentation for keywords used in this deck")
    for kw, data in ctx["deck_yamls"].items():
        parts.append("\n" + keyword_digest(data))

    if ctx["retrieved"]:
        parts.append("\n---\n# Additional keyword documentation retrieved as relevant to the question")
        for data in ctx["retrieved"]:
            parts.append("\n" + keyword_digest(data))

    parts.append("\n---\n# Question")
    parts.append(question)

    return system, "\n".join(parts)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("deck", help="Path to LS-DYNA deck (.k/.key/.inc)")
    ap.add_argument("question", help="Natural-language question about the deck")
    ap.add_argument("--provider", default=None,
                    help="anthropic|openai|google|ollama (or DYNARAG_PROVIDER env)")
    ap.add_argument("--model", default=None,
                    help="Model id (or DYNARAG_MODEL env). Defaults per provider.")
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--show-prompt", action="store_true",
                    help="Print the assembled prompt instead of calling the API")
    args = ap.parse_args()

    if not os.path.exists(args.deck):
        sys.exit(f"deck not found: {args.deck}")

    from deck import Deck
    ctx = Deck(args.deck).grounding(args.question)
    system, user_msg = build_prompt(args.deck, args.question, ctx)

    if args.show_prompt:
        print("=== SYSTEM ===")
        print(system)
        print("\n=== USER ===")
        print(user_msg)
        return

    try:
        client, provider, model = make_client(provider=args.provider, model=args.model)
    except RuntimeError as e:
        sys.exit(str(e))

    print(f"({len(ctx['deck_yamls'])} deck keywords + {len(ctx['retrieved'])} retrieved extras"
          f"; provider={provider} model={model})\n", file=sys.stderr)

    for chunk in client.stream(system, user_msg, args.max_tokens):
        print(chunk, end="", flush=True)
    print()


if __name__ == "__main__":
    main()
