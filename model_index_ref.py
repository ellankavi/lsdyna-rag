"""Reference model-index extractor (Python) — validates the logic before the
Rust port, and generates golden fixtures. Single-file deck, milestone B:
parts / materials / sections / counts.

Run: python model_index_ref.py examples/<deck>.k
"""

from __future__ import annotations

import os
import re
import sys

import yaml

from parse_keyfile import parse_keyfile, find_yaml

YAML_DIR = "keyword_yaml"
NUM = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE]?[+-]?\d+)?$")


def is_number(tok: str) -> bool:
    return bool(NUM.match(tok))


def is_numeric_card(line: str, width: int = 10) -> bool:
    """True if every non-blank field is a number. Slice by fixed width (not
    whitespace) so adjacent negatives like `-7.182E-02-1.875E-01` parse as two
    numbers, not one bogus token. Comma lines split on commas."""
    if line.strip() == "":
        return False
    if "," in line:
        toks = [t.strip() for t in line.split(",")]
    else:
        toks = [line[i : i + width].strip() for i in range(0, len(line), width)]
    toks = [t for t in toks if t]
    return len(toks) > 0 and all(is_number(t) for t in toks)


def slice10(line: str, n: int, width: int = 10) -> str:
    return line[n * width : (n + 1) * width].strip()


def _title_skip(keyword: str) -> int:
    """Lines consumed by _TITLE / _ID before card 1 (mirrors validator)."""
    skip = 0
    kw = keyword.upper()
    for suffix in ("_TITLE", "_ID"):
        if kw.endswith(suffix):
            skip += 1
            kw = kw[: -len(suffix)]
    return skip


def _card1_fields(keyword: str):
    """YAML card-1 field (name,width) list, or [] if unavailable."""
    path = find_yaml(keyword, YAML_DIR)
    if not path:
        return []
    try:
        data = yaml.safe_load(open(path, encoding="utf-8")) or {}
    except Exception:
        return []
    cards = data.get("cards") or []
    if not cards:
        return []
    fields = cards[0].get("fields") or []
    return [(f.get("name") or "?", int(f.get("width") or 10)) for f in fields]


def _data_lines(block):
    return [d for _, d in block.data_lines]


def extract_parts(block):
    """Unified part extraction: a heading is any non-blank, non-numeric data
    line; the PID card is the next numeric data line. Works for plain *PART
    (heading,card pairs) and *PART_INERTIA (heading,card,+inertia cards)."""
    parts = []
    dl = _data_lines(block)
    i = 0
    while i < len(dl):
        line = dl[i]
        if line.strip() == "" or is_numeric_card(line):
            i += 1
            continue
        heading = line.strip()
        j = i + 1
        while j < len(dl) and dl[j].strip() == "":
            j += 1
        if j < len(dl) and is_numeric_card(dl[j]):
            card = dl[j]
            parts.append({
                "pid": slice10(card, 0),
                "heading": heading,
                "secid": slice10(card, 1),
                "mid": slice10(card, 2),
                "eosid": slice10(card, 3),
            })
            i = j + 1
        else:
            i += 1
    return parts


def extract_fielded(block, want):
    """Extract card-1 named fields (subset `want`) for a *MAT_/*SECTION_ block."""
    dl = _data_lines(block)
    skip = _title_skip(block.keyword)
    if len(dl) <= skip:
        return {}
    card = dl[skip]
    fields = _card1_fields(block.keyword)
    out = {}
    pos = 0
    for name, width in fields:
        val = card[pos : pos + width].strip()
        pos += width
        if name in want and val:
            out[name] = val
    return out


def build_index(path: str) -> dict:
    blocks = parse_keyfile(path)
    parts, materials, sections = [], [], []
    elem_counts, node_count = {}, 0
    kw_counts = {}

    for blk in blocks:
        kw = blk.keyword
        kw_counts[kw] = kw_counts.get(kw, 0) + 1
        if kw.startswith("*PART"):
            parts.extend(extract_parts(blk))
        elif kw.startswith("*MAT_") and not kw.startswith("*MAT_ADD"):
            dl = _data_lines(blk)
            skip = _title_skip(kw)
            mid = slice10(dl[skip], 0) if len(dl) > skip else ""
            props = extract_fielded(blk, {"RO", "E", "PR", "MID"})
            materials.append({"mid": mid, "type": kw, "props": props})
        elif kw.startswith("*SECTION_"):
            dl = _data_lines(blk)
            skip = _title_skip(kw)
            sid = slice10(dl[skip], 0) if len(dl) > skip else ""
            props = extract_fielded(blk, {"ELFORM", "NIP", "T1", "SECID"})
            sections.append({"sid": sid, "type": kw, "props": props})
        elif kw == "*NODE":
            node_count += len(blk.data_lines)
        elif kw.startswith("*ELEMENT_"):
            elem_counts[kw] = elem_counts.get(kw, 0) + len(blk.data_lines)

    return {
        "deck": path,
        "parts": parts,
        "materials": materials,
        "sections": sections,
        "counts": {
            "parts": len(parts),
            "materials": len(materials),
            "sections": len(sections),
            "nodes": node_count,
            "elements": sum(elem_counts.values()),
            "elements_by_type": elem_counts,
        },
    }


def summary_text(idx: dict) -> str:
    c = idx["counts"]
    out = [f"# Model summary: {idx['deck']}"]
    out.append(
        f"parts={c['parts']} materials={c['materials']} sections={c['sections']} "
        f"nodes={c['nodes']} elements={c['elements']}"
    )
    if c["elements_by_type"]:
        out.append("elements by type: " + ", ".join(
            f"{k}={v}" for k, v in sorted(c["elements_by_type"].items())))
    out.append("\nparts (pid | section | material | heading):")
    sec_type = {s["sid"]: s["type"] for s in idx["sections"]}
    mat_type = {m["mid"]: m["type"] for m in idx["materials"]}
    for p in idx["parts"]:
        out.append(
            f"  {p['pid']:>8} | sec {p['secid']} ({sec_type.get(p['secid'],'?')}) "
            f"| mat {p['mid']} ({mat_type.get(p['mid'],'?')}) | {p['heading']}")
    return "\n".join(out)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        if not os.path.exists(path):
            print(f"missing: {path}")
            continue
        print(summary_text(build_index(path)))
        print()
