"""Summarise a curated set of LS-DYNA example decks.

For each deck, parse its keywords, look up the YAML for each, gather the
distinguishing keywords (materials, sections, controls, loads, contacts) and
print a 1-3 sentence summary grounded in YAML 'purpose' strings.

This is a deterministic mechanical summary (not an LLM call) — it picks the
keywords most likely to define what the simulation IS doing and quotes their
purposes.
"""

import os

from parse_keyfile import KeywordBlock, deck_title, unique_keywords
from rag import KnowledgeBase

# Curated picks across genres; each is meant to test that we can describe
# different LS-DYNA simulation types.
PICKS = [
    "examples/airbag.deploy.k",
    "examples/airfilled.sphere.k",
    "examples/ale_wavehitcol.k",
    "examples/bird_A.k",
    "examples/channel_A.k",
    "examples/component1.k/component1.k",
    "examples/constrained.shell_solid.dome.k",
    "examples/damping.tire.k",
    "examples/exploding-sphere.k",
    "examples/hemi.draw.k",
    "examples/hourglass.k",
    "examples/main_selfforgingrivet.k",
    "examples/mat24-table.k",
    "examples/mat_fn_rubber.element.k",
    "examples/mat_piecewise_linear.plate-shatter.k",
    "examples/mat_rigid.block-slide.k",
    "examples/mat_soil_foam.element.k",
    "examples/mat_spring.belted-dummy.k",
    "examples/mat_transversely_anisotropic.cup-draw.k",
    "examples/EXP_SC_PRELOAD.key",
    "examples/EXP_SC_DROP.key",
    "examples/Seat_Pull_implicit_example.key",
]


# Categories worth highlighting in the summary, in priority order.
INTERESTING_CATS = ["MAT", "EOS", "SECTION", "CONTACT", "CONTROL", "LOAD",
                    "BOUNDARY", "INITIAL", "AIRBAG", "ALE", "CONSTRAINED"]


def summarize_blocks(blocks: list[KeywordBlock], kb: KnowledgeBase) -> dict:
    """Bucket the deck's unique keywords by YAML category.

    Used by ``Deck.summarize()``. Returns a dict::

        {
            "title":      <str>,           # *TITLE block content
            "by_cat":     {CAT: [(kw, purpose), ...], ...},
            "n_keywords": <int>,           # count of unique non-skip kws
            "unresolved": [<kw>, ...],     # keywords with no YAML
        }
    """
    kws = unique_keywords(blocks)
    by_cat: dict[str, list[tuple[str, str]]] = {}
    unresolved: list[str] = []
    for kw in kws:
        data = kb.get(kw)
        if not data:
            unresolved.append(kw)
            continue
        cat = (data.get("category") or "").upper()
        purpose = (data.get("purpose") or "").strip()
        # Truncate to the first line — many MAT_* entries omit purpose entirely
        # and some others span multiple lines we don't want in the bullet.
        purpose = purpose.split("\n")[0][:200] if purpose else ""
        by_cat.setdefault(cat, []).append((kw, purpose))

    return {
        "title": deck_title(blocks),
        "by_cat": by_cat,
        "n_keywords": len(kws),
        "unresolved": unresolved,
    }


def render(deck_path, info):
    print(f"\n{'='*78}")
    print(f"DECK: {deck_path}")
    print(f"{'='*78}")
    if info["title"]:
        print(f"Title:   {info['title']}")
    print(f"Keywords: {info['n_keywords']}    Unresolved: {len(info['unresolved'])}")

    # Build a 1-3 sentence summary from the highest-signal categories.
    sentences = []
    cats_seen = info["by_cat"]

    mats = cats_seen.get("MAT", [])
    if mats:
        names = ", ".join(kw for kw, _ in mats[:3])
        sentences.append(f"Material model(s): {names}.")

    sections = cats_seen.get("SECTION", [])
    if sections:
        names = ", ".join(kw for kw, _ in sections[:3])
        sentences.append(f"Element section(s): {names}.")

    contacts = cats_seen.get("CONTACT", [])
    if contacts:
        names = ", ".join(kw for kw, _ in contacts[:2])
        sentences.append(f"Contact: {names}.")

    loads = cats_seen.get("LOAD", []) + cats_seen.get("BOUNDARY", []) + cats_seen.get("INITIAL", [])
    if loads:
        names = ", ".join(kw for kw, _ in loads[:3])
        sentences.append(f"Loading/BCs: {names}.")

    airbag = cats_seen.get("AIRBAG", [])
    ale = cats_seen.get("ALE", [])
    if airbag:
        sentences.append(f"Airbag: {airbag[0][0]} — {airbag[0][1]}")
    if ale:
        sentences.append(f"ALE/Eulerian: {ale[0][0]} — {ale[0][1]}")

    print("\nSummary:")
    for s in sentences:
        print(f"  - {s}")


def main():
    from deck import Deck
    for path in PICKS:
        if not os.path.exists(path):
            print(f"(missing: {path})")
            continue
        info = Deck(path).summarize()
        render(path, info)


if __name__ == "__main__":
    main()
