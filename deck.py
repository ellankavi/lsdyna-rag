"""High-level wrapper around an LS-DYNA input deck.

A ``Deck`` is the runtime representation of a .k/.key/.inc file: a parsed
list of keyword blocks plus methods that operate on the deck as a whole
(validate against the schema, summarise what the simulation does, build
grounded LLM prompts, and — eventually — extract geometric/material
information for downstream analysis like bounding box, mass, etc.).

Construction parses the file once; subsequent method calls reuse the
cached block list.

Typical use::

    from deck import Deck
    deck = Deck("examples/hourglass.k")
    print(deck.title, len(deck.blocks))
    issues = deck.validate()
    info = deck.summarize()
    answer = deck.explain("what is the hourglass formulation?")  # streams

A custom KnowledgeBase can be injected for testing or alternate corpora::

    from rag import KnowledgeBase
    deck = Deck("foo.k", kb=KnowledgeBase(yaml_dir="custom_yaml/"))
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from parse_keyfile import (
    KeywordBlock,
    SKIP_KEYWORDS,
    deck_title,
    parse_keyfile,
    unique_keywords,
)
from rag import KnowledgeBase


class Deck:
    """An LS-DYNA input deck.

    Attributes:
        path:   Filesystem path of the deck (string).
        blocks: Ordered list of KeywordBlock objects from the parser.
        kb:     KnowledgeBase used for keyword/YAML resolution and search.
    """

    def __init__(self, path: str | Path, kb: KnowledgeBase | None = None):
        """Parse the deck at `path`. `kb` defaults to the standard
        knowledge base rooted at ``keyword_yaml/``."""
        self.path: str = str(path)
        self.blocks: list[KeywordBlock] = parse_keyfile(self.path)
        self.kb: KnowledgeBase = kb if kb is not None else KnowledgeBase()

    # ------------------------------------------------------------------
    # Structural accessors
    # ------------------------------------------------------------------

    @property
    def title(self) -> str:
        """First data line of the *TITLE block, or '' if absent."""
        return deck_title(self.blocks)

    def unique_keywords(self, skip: Iterable[str] = SKIP_KEYWORDS) -> list[str]:
        """Distinct *KEYWORD names in first-encounter order, omitting `skip`."""
        return unique_keywords(self.blocks, skip=set(skip))

    def blocks_for(self, keyword: str) -> list[KeywordBlock]:
        """All blocks for the given keyword (case-insensitive, leading * optional)."""
        kw = keyword.upper()
        if not kw.startswith("*"):
            kw = "*" + kw
        return [b for b in self.blocks if b.keyword == kw]

    def __len__(self) -> int:
        return len(self.blocks)

    def __repr__(self) -> str:
        return f"Deck({self.path!r}, blocks={len(self.blocks)}, title={self.title!r})"

    # ------------------------------------------------------------------
    # Analysis methods (delegate to the existing helpers)
    #
    # Each of these is a thin wrapper over a free function in the
    # corresponding script module. Imports are lazy to avoid circular
    # dependencies — those modules are higher up the stack and may
    # themselves import from `deck`.
    # ------------------------------------------------------------------

    def validate(self) -> list:
        """Schema-lint the deck. Returns ``list[Issue]``."""
        from validate_deck import validate_blocks
        return validate_blocks(self.blocks, self.kb)

    def summarize(self) -> dict:
        """Bucket keywords by category and return a summary dict.

        Keys: ``title``, ``by_cat``, ``n_keywords``, ``unresolved``.
        """
        from summarize_examples import summarize_blocks
        return summarize_blocks(self.blocks, self.kb)

    def excerpt(self, max_lines: int = 4000,
                max_data_per_block: int = 4) -> str:
        """Compact text view of the deck for use in LLM prompts.

        Mesh-data blocks (*NODE, *ELEMENT_*) are collapsed to a count;
        other blocks show the keyword header plus the first few data
        lines. Truncates at ``max_lines`` total lines.
        """
        from explain_deck import deck_excerpt
        return deck_excerpt(self.blocks,
                            max_lines=max_lines,
                            max_data_per_block=max_data_per_block)

    def grounding(self, question: str, k_extra: int = 5) -> dict:
        """Build the grounding context for an LLM prompt about this deck.

        Resolves YAMLs for every keyword in the deck and adds top-k
        vector-search hits relevant to the question. Returns a dict with
        keys ``title``, ``blocks``, ``deck_yamls``, ``unresolved``,
        ``retrieved`` — see ``explain_deck.build_grounding``.
        """
        from explain_deck import build_grounding
        return build_grounding(self.blocks, self.kb, question, k=k_extra)
