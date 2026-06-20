"""JSON / streaming CLI used by the VS Code extension.

JSON subcommands (one JSON object printed on stdout):
    validate <deck>            → {"issues": [...]}
    keyword <name>             → {keyword, category, purpose, first_card, ...}
    parse <deck>               → {"blocks": [...]}
    search <text> [-k N]       → {"hits": [{keyword, category, filename, distance}]}
    audit <file1> [file2 ...]  → {"results": [{path, n_keywords, unresolved}]}

Streaming subcommands (raw text on stdout, flushed):
    explain-stream <deck> <question>
    edit-stream <deck> <instruction>
    generate-stream <spec>
        Stream the LLM response chunk-by-chunk. Reads provider/model/key
        from DYNARAG_* env vars (set by the extension).

Stderr carries human diagnostics; the extension forwards them to its log.
"""

from __future__ import annotations

import json
import os
import sys

from parse_keyfile import find_yaml, parse_keyfile, SKIP_KEYWORDS
from rag import KnowledgeBase, load_yaml


def cmd_validate(deck_path: str) -> dict:
    from deck import Deck
    if not os.path.exists(deck_path):
        return {"issues": [], "error": f"deck not found: {deck_path}"}
    deck = Deck(deck_path)
    issues = deck.validate()
    return {
        "issues": [
            {"line": i.line, "severity": i.severity, "keyword": i.keyword, "message": i.message}
            for i in issues
        ],
    }


def cmd_keyword(name: str) -> dict:
    if not name.startswith("*"):
        name = "*" + name
    kb = KnowledgeBase()
    path = kb.path_for(name)
    data = load_yaml(path) if path else None
    if not data:
        return {"error": f"no YAML found for {name}"}
    cards = data.get("cards") or []
    return {
        "keyword": data.get("keyword", name),
        "category": data.get("category", ""),
        "purpose": (data.get("purpose") or "").strip(),
        "remarks": (data.get("remarks") or "").strip(),
        "filename": os.path.basename(path) if path else "",
        "yaml_path": path or "",
        "first_card": cards[0] if cards else None,
        "n_cards": len(cards),
        "related": data.get("related") or [],
    }


def cmd_parse(deck_path: str) -> dict:
    from deck import Deck
    if not os.path.exists(deck_path):
        return {"blocks": [], "error": f"deck not found: {deck_path}"}
    deck = Deck(deck_path)
    return {
        "blocks": [
            {
                "keyword": b.keyword,
                "raw_keyword": b.raw_keyword,
                "line_number": b.line_number,
                "n_data_lines": len(b.data_lines),
            }
            for b in deck.blocks
        ],
    }


def cmd_search(text: str, k: int = 8, category: str | None = None) -> dict:
    kb = KnowledgeBase()
    try:
        hits = kb.search(text, k=k, category=category)
    except Exception as e:
        return {"hits": [], "error": f"vector search failed: {e}"}
    out = []
    for h in hits:
        out.append({
            "keyword": h.get("keyword", ""),
            "category": h.get("category", ""),
            "filename": os.path.basename(h.get("yaml_path", "")),
            "yaml_path": h.get("yaml_path", ""),
            "distance": h.get("distance", 0.0),
        })
    return {"hits": out}


def cmd_audit(paths: list[str]) -> dict:
    results = []
    for path in paths:
        if not os.path.exists(path):
            results.append({"path": path, "error": "missing"})
            continue
        try:
            blocks = parse_keyfile(path)
        except Exception as e:
            results.append({"path": path, "error": f"parse: {e}"})
            continue
        keywords = sorted({b.keyword for b in blocks if b.keyword not in SKIP_KEYWORDS})
        unresolved = [kw for kw in keywords if find_yaml(kw) is None]
        results.append({
            "path": path,
            "n_keywords": len(keywords),
            "unresolved": unresolved,
        })
    return {"results": results}


def _numbered_deck(deck_path: str) -> str:
    """Read the full deck and prefix each line with its 1-based line number.
    Mesh blocks (*NODE / *ELEMENT_*) are collapsed in-place to a single
    placeholder line so models don't see millions of nodes — but the original
    line numbers are preserved across the elision so the model addresses real
    line numbers in the file."""
    from parse_keyfile import parse_keyfile

    with open(deck_path, encoding='utf-8', errors='replace') as f:
        raw = f.read().splitlines()

    elide = set()
    blocks = parse_keyfile(deck_path)
    for blk in blocks:
        if not blk.keyword.startswith(("*NODE", "*ELEMENT_")):
            continue
        if not blk.data_lines:
            continue
        # Keep first 3 data lines; elide the rest.
        elide_after = blk.data_lines[2][0] if len(blk.data_lines) > 3 else None
        if elide_after is None:
            continue
        last_line = blk.data_lines[-1][0]
        for ln in range(elide_after + 1, last_line + 1):
            elide.add(ln)

    out = []
    n_total = len(raw)
    width = max(4, len(str(n_total)))
    skipped = 0
    for i, line in enumerate(raw, start=1):
        if i in elide:
            skipped += 1
            continue
        if skipped > 0:
            out.append(f"{'':>{width}}| ... ({skipped} mesh lines elided) ...")
            skipped = 0
        out.append(f"{i:>{width}}| {line}")
    if skipped > 0:
        out.append(f"{'':>{width}}| ... ({skipped} mesh lines elided) ...")
    return "\n".join(out), n_total


EDIT_SYSTEM = (
    "You are an LS-DYNA expert helping an engineer edit a deck (.k/.key/.inc) file. "
    "Use the provided keyword documentation as ground truth.\n\n"
    "The deck is shown below with each line prefixed by its 1-based line number "
    "and a `|` separator, like `   42| *MAT_ELASTIC`. The line number and `|` "
    "are NOT part of the deck content — they are display only.\n\n"
    "Output format (STRICT):\n"
    "1. One short paragraph of plain text describing what you will change and why.\n"
    "2. A SINGLE fenced ```json code block with this schema:\n"
    '   {\n'
    '     "summary": "<one-line description>",\n'
    '     "edits": [\n'
    '       {"action": "replace_lines", "from_line": <int>, "to_line": <int>, "new_text": "<...>"},\n'
    '       {"action": "insert_after", "line": <int>, "new_text": "<...>"},\n'
    '       {"action": "delete_lines", "from_line": <int>, "to_line": <int>}\n'
    '     ]\n'
    '   }\n\n'
    "Rules:\n"
    "- Line numbers refer to the deck shown below. `from_line` and `to_line` are INCLUSIVE.\n"
    "- `replace_lines` replaces the lines [from_line..to_line] with `new_text`. `new_text` "
    "may contain `\\n` to span multiple lines, or be empty to delete.\n"
    "- `insert_after` inserts `new_text` AFTER the given line. Use line=0 to prepend at top.\n"
    "- `delete_lines` removes the given inclusive range.\n"
    "- LS-DYNA cards are fixed-width — `new_text` MUST preserve column alignment. Each field "
    "is typically 10 characters wide (8 for *NODE/*ELEMENT_*); pad with leading spaces.\n"
    "- DO NOT include the `<line_no>|` prefix in any `new_text`. Write the raw deck content only.\n"
    "- Edits are applied in order, but addressing uses the ORIGINAL line numbers. Do not "
    "renumber across edits. If two edits would overlap or one would shift the addressing of "
    "another, combine them into one `replace_lines`.\n"
    "- Comment lines (start with `$`) are safe to insert anywhere.\n"
    "- If the request is unclear or unsafe to express as line-based edits, return "
    '`"edits": []` and explain in `summary`.\n'
    "- Do not output anything after the closing ``` of the JSON block."
)


def cmd_edit_stream(deck_path: str, instruction: str) -> int:
    """Stream an edit proposal: plain-text plan + JSON edits."""
    if not os.path.exists(deck_path):
        print(f"deck not found: {deck_path}", file=sys.stderr)
        return 1
    from deck import Deck
    from explain_deck import keyword_digest, SKIP, RETRIEVED_K
    from llm_client import make_client

    deck = Deck(deck_path)
    deck_text, n_total = _numbered_deck(deck_path)
    if len(deck_text) > 200_000:
        print("deck too large for in-context editing (>200 KB after mesh elision)", file=sys.stderr)
        return 1

    # Build grounding the same way explain does, but use the user's
    # instruction as the retrieval query.
    ctx = deck.grounding(instruction)

    parts = [f"# Deck: {deck_path}  ({n_total} lines)"]
    if ctx["title"]:
        parts.append(f"Title: {ctx['title']}")
    parts.append("\n---\n# Current deck contents (with line numbers; mesh data elided)")
    parts.append("```")
    parts.append(deck_text)
    parts.append("```")
    parts.append("\n---\n# Keyword documentation (deck keywords)")
    for kw, data in ctx["deck_yamls"].items():
        parts.append("\n" + keyword_digest(data))
    if ctx["retrieved"]:
        parts.append("\n---\n# Additional keyword documentation (retrieved)")
        for data in ctx["retrieved"]:
            parts.append("\n" + keyword_digest(data))
    parts.append("\n---\n# Editing instruction")
    parts.append(instruction)

    user_msg = "\n".join(parts)

    try:
        client, provider, model = make_client()
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1

    print(f"(provider={provider} model={model}; "
          f"{len(ctx['deck_yamls'])} deck keywords + {len(ctx['retrieved'])} retrieved)",
          file=sys.stderr)

    for chunk in client.stream(EDIT_SYSTEM, user_msg, max_tokens=4096):
        sys.stdout.write(chunk)
        sys.stdout.flush()
    sys.stdout.write("\n")
    return 0


GENERATE_SYSTEM = (
    "You are an LS-DYNA expert generating a new keyword deck (.k) from a "
    "natural-language specification. The keyword documentation below is "
    "ground truth — every *KEYWORD you emit must appear in it or in the "
    "core delimiter set (*KEYWORD, *TITLE, *END).\n\n"
    "Output format (STRICT):\n"
    "1. A short paragraph: which keywords you'll use and why (one sentence each).\n"
    "2. A SINGLE fenced ```dyna code block containing the complete deck.\n\n"
    "Deck rules:\n"
    "- Start with `*KEYWORD` and end with `*END`.\n"
    "- A `*TITLE` block right after `*KEYWORD` is encouraged.\n"
    "- Cards are FIXED WIDTH. Standard fields are 10 characters wide; "
    "  *NODE and *ELEMENT_* fields are 8 characters. RIGHT-ALIGN every "
    "  value within its field, including parameter references like "
    "  `&name` — pad with leading spaces. Example: a 10-char field "
    "  holding `&RO` is `       &RO` (7 spaces + 3 chars). Do NOT "
    "  left-align or center. Do NOT concatenate adjacent fields.\n"
    "- Lines starting with `$` are comments. Use them liberally to label "
    "  parameters and explain choices.\n"
    "- For parameters the user said to leave empty, use `*PARAMETER` "
    "  entries with a blank value (or 0.0 placeholder commented as TBD), "
    "  and reference them with `&name` in cards.\n"
    "- KEYWORD NAMES MUST MATCH THE DOCUMENTATION VERBATIM. The list at "
    "  the end of the context (`# Available keyword names`) is the closed "
    "  vocabulary — every `*KEYWORD` you emit must appear there or be one "
    "  of the delimiters `*KEYWORD`, `*TITLE`, `*PARAMETER`, `*END`. Do "
    "  NOT abbreviate, drop infixes (e.g. `*DATABASE_D3PLOT` is wrong — "
    "  the real keyword is `*DATABASE_BINARY_D3PLOT`), or invent variants. "
    "  If the spec needs a keyword not in the list, say so in the preamble "
    "  and pick the closest available alternative.\n"
    "- Pick a sensible card layout from the YAML for each keyword; only "
    "  populate the fields needed for the spec, leave others blank.\n"
    "- Do not output anything after the closing ``` of the deck block."
)


def cmd_generate_stream(spec: str) -> int:
    """Stream a freshly generated deck from a natural-language spec."""
    from llm_client import make_client

    kb = KnowledgeBase()
    try:
        hits = kb.search(spec, k=20)
    except Exception as e:
        print(f"vector search failed: {e}", file=sys.stderr)
        return 1

    retrieved: list[dict] = []
    seen: set[str] = set()
    for h in hits:
        kw = h.get("keyword")
        if not kw or kw in seen:
            continue
        seen.add(kw)
        data = load_yaml(h["yaml_path"])
        if data:
            retrieved.append(data)

    from explain_deck import keyword_digest
    parts = ["# Specification", spec, "\n---\n# Available keyword documentation (ground truth)"]
    for data in retrieved:
        parts.append("\n" + keyword_digest(data))
    # Closed-vocabulary list — restated at the end so it's the last thing the
    # model sees before generating. Helps prevent name truncation/invention
    # (e.g. *DATABASE_D3PLOT → must be *DATABASE_BINARY_D3PLOT).
    parts.append("\n---\n# Available keyword names (USE VERBATIM)")
    names = sorted({d.get("keyword", "") for d in retrieved if d.get("keyword")})
    parts.append("\n".join(f"  {n}" for n in names))
    parts.append("\n---\n# Generate the deck now.")
    user_msg = "\n".join(parts)

    try:
        client, provider, model = make_client()
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1

    print(f"(provider={provider} model={model}; {len(retrieved)} keywords retrieved)",
          file=sys.stderr)

    for chunk in client.stream(GENERATE_SYSTEM, user_msg, max_tokens=8192):
        sys.stdout.write(chunk)
        sys.stdout.flush()
    sys.stdout.write("\n")
    return 0


def cmd_explain_stream(deck_path: str, question: str) -> int:
    """Stream an LLM explanation. Plain text on stdout (chunked & flushed)."""
    if not os.path.exists(deck_path):
        print(f"deck not found: {deck_path}", file=sys.stderr)
        return 1
    from deck import Deck
    from explain_deck import build_prompt
    from llm_client import make_client

    ctx = Deck(deck_path).grounding(question)
    system, user_msg = build_prompt(deck_path, question, ctx)
    try:
        client, provider, model = make_client()
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1

    print(f"(provider={provider} model={model}; "
          f"{len(ctx['deck_yamls'])} deck keywords + {len(ctx['retrieved'])} retrieved)",
          file=sys.stderr)

    for chunk in client.stream(system, user_msg, max_tokens=8192):
        sys.stdout.write(chunk)
        sys.stdout.flush()
    sys.stdout.write("\n")
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    sub = sys.argv[1]
    args = sys.argv[2:]

    # Streaming subcommand: skip JSON wrapping.
    if sub == "explain-stream":
        if len(args) < 2:
            print("usage: explain-stream <deck> <question>", file=sys.stderr)
            return 2
        return cmd_explain_stream(args[0], " ".join(args[1:]))
    if sub == "edit-stream":
        if len(args) < 2:
            print("usage: edit-stream <deck> <instruction>", file=sys.stderr)
            return 2
        return cmd_edit_stream(args[0], " ".join(args[1:]))
    if sub == "generate-stream":
        if len(args) < 1:
            print("usage: generate-stream <spec>", file=sys.stderr)
            return 2
        return cmd_generate_stream(" ".join(args))

    try:
        if sub == "validate":
            out = cmd_validate(args[0])
        elif sub == "keyword":
            out = cmd_keyword(args[0])
        elif sub == "parse":
            out = cmd_parse(args[0])
        elif sub == "search":
            k = 8
            if "-k" in args:
                idx = args.index("-k")
                k = int(args[idx + 1])
                args = args[:idx] + args[idx + 2:]
            text = " ".join(args)
            out = cmd_search(text, k=k)
        elif sub == "audit":
            out = cmd_audit(args)
        else:
            print(json.dumps({"error": f"unknown subcommand: {sub}"}))
            return 2
    except Exception as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
