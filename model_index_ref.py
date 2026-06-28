"""Reference model-index extractor (Python) — validates the logic before the
Rust port, and generates golden fixtures.

Milestone B: parts / materials / sections / counts (single file).
Milestone C: resolve *INCLUDE / *INCLUDE_TRANSFORM (ID offsets + transforms),
             build the include tree, merge into one model.
Task #40:    card-2 property extraction (section T1, fuller *MAT_ cards).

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
# A "clean" field name we trust for generic extraction: a single token, no
# fused multi-column artifacts (those contain spaces) and not the "?" sentinel.
CLEAN_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_/]*$")

# *INCLUDE_TRANSFORM card layout is hardcoded: its YAML schema is a parser
# artifact (duplicated cards, fused field names) and cannot be trusted. The
# layout below matches the LS-DYNA R12 manual and the yaris fixture.
#   card 1: FILENAME
#   card 2: IDNOFF IDEOFF IDPOFF IDMOFF IDSOFF IDFOFF IDDOFF   (7 x I10)
#   card 3: IDROFF                                             (1 x I10)
#   card 4: FCTMAS FCTTIM FCTLEN FCTTEM INCOUT1                (geometry, skip)
#   card 5: TRANID                                            (1 x I10)
OFFSET_NAMES = ["IDNOFF", "IDEOFF", "IDPOFF", "IDMOFF",
                "IDSOFF", "IDFOFF", "IDDOFF", "IDROFF"]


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


def add_offset(id_str: str, off: int) -> str:
    """Add an INCLUDE_TRANSFORM offset to a numeric entity ID. Non-numeric or
    blank IDs (and zero offsets) pass through unchanged."""
    if off == 0 or not id_str:
        return id_str
    try:
        return str(int(id_str) + off)
    except ValueError:
        return id_str


def _title_skip(keyword: str) -> int:
    """Lines consumed by _TITLE / _ID before card 1 (mirrors validator)."""
    skip = 0
    kw = keyword.upper()
    for suffix in ("_TITLE", "_ID"):
        if kw.endswith(suffix):
            skip += 1
            kw = kw[: -len(suffix)]
    return skip


def _cards_fields(keyword: str, ncards: int):
    """YAML field (name,width) lists for the first `ncards` cards, or [] each."""
    path = find_yaml(keyword, YAML_DIR)
    if not path:
        return [[] for _ in range(ncards)]
    try:
        data = yaml.safe_load(open(path, encoding="utf-8")) or {}
    except Exception:
        return [[] for _ in range(ncards)]
    cards = data.get("cards") or []
    out = []
    for i in range(ncards):
        if i < len(cards):
            fields = cards[i].get("fields") or []
            out.append([(f.get("name") or "?", int(f.get("width") or 10)) for f in fields])
        else:
            out.append([])
    return out


def _card1_fields(keyword: str):
    return _cards_fields(keyword, 1)[0]


def _data_lines(block):
    return [d for _, d in block.data_lines]


def extract_parts(block, off):
    """Unified part extraction: a heading is any non-blank, non-numeric data
    line; the PID card is the next numeric data line. Works for plain *PART
    (heading,card pairs) and *PART_INERTIA (heading,card,+inertia cards).

    `off` is the resolved offset dict for the include this block came from;
    PID is offset by IDPOFF and the section/material/eos refs by IDMOFF."""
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
                "pid": add_offset(slice10(card, 0), off["IDPOFF"]),
                "heading": heading,
                "secid": add_offset(slice10(card, 1), off["IDMOFF"]),
                "mid": add_offset(slice10(card, 2), off["IDMOFF"]),
                "eosid": add_offset(slice10(card, 3), off["IDMOFF"]),
            })
            i = j + 1
        else:
            i += 1
    return parts


def extract_fielded(block, ncards=2, want=None):
    """Extract named fields across the first `ncards` cards of a *MAT_/*SECTION_
    block. Returns all clean, non-blank named fields (or, if `want` is given,
    only that subset). Card-2 fields (e.g. section T1) are included.

    Cards are read at data-line offsets skip, skip+1, ... — correct for the
    clean high-value schemas (*MAT_*, *SECTION_*); messy/variadic schemas just
    contribute whatever clean names they expose."""
    dl = _data_lines(block)
    skip = _title_skip(block.keyword)
    out = {}
    cards = _cards_fields(block.keyword, ncards)
    for ci, fields in enumerate(cards):
        di = skip + ci
        if di >= len(dl):
            break
        card = dl[di]
        pos = 0
        for name, width in fields:
            val = card[pos : pos + width].strip()
            pos += width
            if not CLEAN_NAME.match(name):
                continue
            if want is not None and name not in want:
                continue
            if val and name not in out:
                out[name] = val
    return out


# ---------------------------------------------------------------------------
# Include resolution (milestone C)
# ---------------------------------------------------------------------------

def _zero_offsets():
    return {n: 0 for n in OFFSET_NAMES}


# ---------------------------------------------------------------------------
# Geometry layer (milestone D1): bounding box + per-part element counts
# ---------------------------------------------------------------------------
# *NODE is mesh-style fixed width: NID(8) X(16) Y(16) Z(16) TC(8) RC(8).
# *ELEMENT_* card 1: EID(8) PID(8) N1(8)...  Both also accept comma free-format.
# Bounding box uses raw coordinates — *INCLUDE_TRANSFORM geometry transforms
# (translate/rotate/scale) are NOT applied (noted in the summary).

def _parse_node_xyz(line: str):
    """(x, y, z) floats from a *NODE data line, or None if not a coord line."""
    if line.strip() == "":
        return None
    if "," in line:
        p = [t.strip() for t in line.split(",")]
        if len(p) < 4:
            return None
        try:
            return float(p[1]), float(p[2]), float(p[3])
        except ValueError:
            return None
    try:
        return float(line[8:24]), float(line[24:40]), float(line[40:56])
    except ValueError:
        return None


def _elem_pid(line: str, idpoff: int):
    """Offset-applied PID from an *ELEMENT_* data line, or None if not a card."""
    if line.strip() == "":
        return None
    if "," in line:
        p = [t.strip() for t in line.split(",")]
        if len(p) < 2:
            return None
        pid = p[1]
    else:
        pid = line[8:16].strip()
        if line[0:8].strip() == "" and pid == "":
            return None
    if pid == "":
        return None
    return add_offset(pid, idpoff)


# ---------------------------------------------------------------------------
# D2: connectivity + geometry + mass
# ---------------------------------------------------------------------------

def _parse_node_full(line: str):
    """(nid, x, y, z) from a *NODE line, or None."""
    if line.strip() == "":
        return None
    if "," in line:
        p = [t.strip() for t in line.split(",")]
        if len(p) < 4:
            return None
        try:
            return p[0], float(p[1]), float(p[2]), float(p[3])
        except ValueError:
            return None
    nid = line[0:8].strip()
    try:
        return nid, float(line[8:24]), float(line[24:40]), float(line[40:56])
    except ValueError:
        return None


def _parse_elem_conn(line, idnoff, idpoff, nnodes=8):
    """(pid, [node_ids]) from an *ELEMENT_ line, offsets applied. None if the
    line isn't an element card (blank EID = continuation line for >8-node solids)."""
    if line.strip() == "":
        return None
    if "," in line:
        p = [t.strip() for t in line.split(",")]
        if len(p) < 3 or p[0] == "":
            return None
        pid = p[1]
        nodes = [n for n in p[2:2 + nnodes] if n and n != "0"]
    else:
        if line[0:8].strip() == "":   # continuation line (midside nodes) — skip
            return None
        pid = line[8:16].strip()
        nodes = []
        for k in range(2, 2 + nnodes):
            n = line[k * 8:(k + 1) * 8].strip()
            if n and n != "0":
                nodes.append(n)
    if pid == "":
        return None
    nodes = [add_offset(n, idnoff) for n in nodes]
    return add_offset(pid, idpoff), nodes


# --- vector / shape geometry (pure, smoke-tested on unit shapes) ---

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return (a[0] ** 2 + a[1] ** 2 + a[2] ** 2) ** 0.5


def _tri_area(a, b, c):
    return 0.5 * _norm(_cross(_sub(b, a), _sub(c, a)))


def shell_area(pts):
    """Area of a 3- or 4-node shell (quad split into two triangles)."""
    if len(pts) == 3:
        return _tri_area(*pts)
    if len(pts) >= 4:
        return _tri_area(pts[0], pts[1], pts[2]) + _tri_area(pts[0], pts[2], pts[3])
    return 0.0


def _tet_vol(a, b, c, d):
    return abs(_dot(_sub(b, a), _cross(_sub(c, a), _sub(d, a)))) / 6.0


def solid_volume(pts):
    """Volume of a solid element. Pads to 8 corners (LS-DYNA stores tets/wedges
    as collapsed hexes) and sums a fixed 6-tet decomposition sharing diagonal
    0-6; collapsed tets vanish, so tet/penta/pyramid reduce correctly."""
    if len(pts) < 4:
        return 0.0
    p = list(pts[:8])
    while len(p) < 8:
        p.append(p[-1])
    tets = [(0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6)]
    # signed sum then abs (consistent decomposition)
    total = 0.0
    for i, j, k, l in tets:
        total += _dot(_sub(p[j], p[i]), _cross(_sub(p[k], p[i]), _sub(p[l], p[i]))) / 6.0
    return abs(total)


def _f(props, key):
    """Parse a numeric prop (handles LS-DYNA compact floats like 7.83-6), or None."""
    v = props.get(key)
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        # compact float: mantissa with sign-exponent and no 'E' (e.g. 7.83-6)
        import re as _re
        m = _re.match(r"^([+-]?\d*\.?\d+)([+-]\d+)$", v)
        if m:
            try:
                return float(f"{m.group(1)}e{m.group(2)}")
            except ValueError:
                return None
        return None


def _beam_area(props):
    """Cross-section area for a *SECTION_BEAM (approximate, CST-dependent), or
    None if it can't be determined. A (resultant beams) used directly when present."""
    a = _f(props, "A")
    if a:
        return a
    cst = _f(props, "CST") or 0.0
    ts1 = _f(props, "TS1")
    tt1 = _f(props, "TT1")
    if int(cst) == 1:  # tubular: TS=outer dia, TT=inner dia (blank inner = solid rod)
        if ts1 is None:
            return None
        import math
        inner = tt1 or 0.0
        return math.pi / 4.0 * (ts1 ** 2 - inner ** 2)
    if ts1 is None or tt1 is None:  # rectangular needs both width and height
        return None
    return ts1 * tt1


def _collect_elements(scoped_blocks):
    """node_map {nid->(x,y,z)} and a flat element list. Offsets applied."""
    node_map = {}
    elements = []
    for blk, off in scoped_blocks:
        kw = blk.keyword
        idn, idp = off["IDNOFF"], off["IDPOFF"]
        dl = _data_lines(blk)
        if kw == "*NODE":
            for line in dl:
                r = _parse_node_full(line)
                if r:
                    nid, x, y, z = r
                    node_map[add_offset(nid, idn)] = (x, y, z)
        elif kw == "*ELEMENT_MASS":
            for line in dl:
                if line.strip() == "":
                    continue
                if "," in line:
                    p = [t.strip() for t in line.split(",")]
                    if len(p) < 3:
                        continue
                    mass, pid = p[2], (p[3] if len(p) > 3 else "")
                else:
                    mass, pid = line[16:32].strip(), line[32:40].strip()
                try:
                    m = float(mass)
                except ValueError:
                    continue
                elements.append({"kind": kw, "pid": add_offset(pid, idp) if pid else "",
                                 "nodes": [], "thic": None, "lumped": m})
        elif kw == "*ELEMENT_SHELL_THICKNESS":
            i = 0
            while i < len(dl):
                conn = _parse_elem_conn(dl[i], idn, idp)
                if conn is None:
                    i += 1
                    continue
                pid, nodes = conn
                thic = None
                if i + 1 < len(dl):
                    vals = []
                    for k in range(4):
                        s = dl[i + 1][k * 8:(k + 1) * 8].strip()
                        try:
                            vals.append(float(s))
                        except ValueError:
                            pass
                    if vals:
                        thic = sum(vals) / len(vals)
                elements.append({"kind": "*ELEMENT_SHELL", "pid": pid, "nodes": nodes, "thic": thic})
                i += 2
        elif kw.startswith("*ELEMENT_"):
            nn = 3 if kw == "*ELEMENT_BEAM" else 8
            for line in dl:
                conn = _parse_elem_conn(line, idn, idp, nnodes=nn)
                if conn:
                    pid, nodes = conn
                    if kw == "*ELEMENT_BEAM":
                        nodes = nodes[:2]   # n3 is orientation, not geometry
                    elements.append({"kind": kw, "pid": pid, "nodes": nodes, "thic": None})
    return node_map, elements


def _build_geometry(scoped_blocks, parts, sections, materials):
    """Per-part node counts + estimated mass + totals (D2). Mass:
    shell=area*thickness*RO, solid=volume*RO, beam=length*A*RO, *ELEMENT_MASS
    lumped. Structural elements missing the data to compute mass are flagged
    'unsupported'; non-structural kinds contribute node counts only."""
    node_map, elements = _collect_elements(scoped_blocks)
    part_sec = {p["pid"]: p["secid"] for p in parts}
    part_mat = {p["pid"]: p["mid"] for p in parts}
    sec_props = {s["sid"]: s["props"] for s in sections}
    mat_props = {m["mid"]: m["props"] for m in materials}
    structural = {"*ELEMENT_SHELL", "*ELEMENT_SOLID", "*ELEMENT_BEAM"}

    def coords(nodes):
        return [node_map[n] for n in nodes if n in node_map]

    part_geo = {}
    total_mass = 0.0
    unsupported = 0
    for e in elements:
        pid, kind = e["pid"], e["kind"]
        g = part_geo.setdefault(pid, {"node_ids": set(), "mass": 0.0, "unsupported": 0})
        for n in e["nodes"]:
            g["node_ids"].add(n)
        m = None
        if kind == "*ELEMENT_MASS":
            m = e["lumped"]
        elif kind == "*ELEMENT_SHELL":
            pts = coords(e["nodes"])
            ro = _f(mat_props.get(part_mat.get(pid), {}), "RO")
            thic = e["thic"]
            if thic is None:
                thic = _f(sec_props.get(part_sec.get(pid), {}), "T1")
            if len(pts) >= 3 and thic and ro:
                m = shell_area(pts) * thic * ro
        elif kind == "*ELEMENT_SOLID":
            pts = coords(e["nodes"])
            ro = _f(mat_props.get(part_mat.get(pid), {}), "RO")
            if len(pts) >= 4 and ro:
                m = solid_volume(pts) * ro
        elif kind == "*ELEMENT_BEAM":
            pts = coords(e["nodes"])
            ro = _f(mat_props.get(part_mat.get(pid), {}), "RO")
            area = _beam_area(sec_props.get(part_sec.get(pid), {}))
            if len(pts) >= 2 and area and ro:
                m = _norm(_sub(pts[1], pts[0])) * area * ro
        if m is None:
            if kind in structural:
                g["unsupported"] += 1
                unsupported += 1
        else:
            g["mass"] += m
            total_mass += m

    parts_out = {}
    for pid, g in part_geo.items():
        parts_out[pid] = {
            "nodes": len(g["node_ids"]),
            "mass": g["mass"],
            "unsupported": g["unsupported"],
        }
    return {
        "total_mass": total_mass,
        "unsupported_elements": unsupported,
        "parts": parts_out,
    }


def _is_include(kw: str) -> bool:
    """A model-data include we resolve. *INCLUDE_PATH(_RELATIVE) sets search
    dirs (handled separately); the rest pull in deck content."""
    return kw.startswith("*INCLUDE") and not kw.startswith("*INCLUDE_PATH")


def _parse_transform_offsets(block):
    """Parse the IDxOFF offset cards + TRANID of an *INCLUDE_TRANSFORM block.
    Returns (offsets_dict, tranid_str). Layout per OFFSET_NAMES comment above."""
    dl = [d for d in _data_lines(block)]
    off = _zero_offsets()
    tranid = ""
    # card 1 = filename (dl[0]); card 2 = 7 offsets; card 3 = IDROFF; card 5 = TRANID
    if len(dl) >= 2:
        c2 = dl[1]
        for k, name in enumerate(OFFSET_NAMES[:7]):
            v = slice10(c2, k)
            if v:
                try:
                    off[name] = int(v)
                except ValueError:
                    pass
    if len(dl) >= 3:
        v = slice10(dl[2], 0)
        if v:
            try:
                off["IDROFF"] = int(v)
            except ValueError:
                pass
    if len(dl) >= 5:
        tranid = slice10(dl[4], 0)
    if tranid == "0":  # 0 = no transformation referenced
        tranid = ""
    return off, tranid


def _compose(parent, child):
    """Nested-include offsets compose additively."""
    return {n: parent[n] + child[n] for n in OFFSET_NAMES}


def _resolve_path(filename, base_dir, search_dirs):
    """Find an included file: as-given (abs or relative to master), then each
    *INCLUDE_PATH dir. Returns an existing path or None."""
    cand = filename if os.path.isabs(filename) else os.path.join(base_dir, filename)
    if os.path.exists(cand):
        return cand
    for d in search_dirs:
        p = os.path.join(d, filename)
        if os.path.exists(p):
            return p
    # last resort: basename next to the master
    p = os.path.join(base_dir, os.path.basename(filename))
    return p if os.path.exists(p) else None


def _walk_includes(path, inc_id_counter, scoped_blocks, includes, offsets,
                   parent_id, warnings, seen):
    """Recursively parse `path`, appending (block, offsets) to scoped_blocks and
    building the include-tree node list. `offsets` is this file's resolved
    cumulative offset dict."""
    real = os.path.realpath(path)
    if real in seen:
        warnings.append(f"circular include skipped: {path}")
        return
    seen.add(real)

    base_dir = os.path.dirname(path)
    blocks = parse_keyfile(path)

    # collect *INCLUDE_PATH dirs declared in this file (apply to its includes)
    search_dirs = []
    for blk in blocks:
        if blk.keyword.startswith("*INCLUDE_PATH"):
            for _, d in blk.data_lines:
                d = d.strip()
                if d:
                    search_dirs.append(d if os.path.isabs(d) else os.path.join(base_dir, d))

    for blk in blocks:
        kw = blk.keyword
        if _is_include(kw):
            dl = _data_lines(blk)
            if not dl:
                continue
            filename = dl[0].strip()
            is_transform = kw.startswith("*INCLUDE_TRANSFORM")
            if is_transform:
                child_off, tranid = _parse_transform_offsets(blk)
                kind = "transform"
            else:
                child_off, tranid = _zero_offsets(), ""
                kind = "plain"
            resolved = _resolve_path(filename, base_dir, search_dirs)
            inc_id_counter[0] += 1
            this_id = inc_id_counter[0]
            node = {
                "id": this_id,
                "filename": filename,
                "kind": kind,
                "parent": parent_id,
                "resolved": resolved is not None,
                "offsets": {k: v for k, v in child_off.items() if v},
                "tranid": tranid,
            }
            includes.append(node)
            if resolved is None:
                warnings.append(f"include not found: {filename}")
                continue
            merged_off = _compose(offsets, child_off)
            _walk_includes(resolved, inc_id_counter, scoped_blocks, includes,
                           merged_off, this_id, warnings, seen)
        else:
            scoped_blocks.append((blk, offsets))


def build_index(path: str) -> dict:
    """Build the model index for a deck, resolving any includes."""
    scoped_blocks = []   # list of (block, offsets)
    includes = []        # include-tree nodes (master = id 0, implicit)
    warnings = []
    inc_id_counter = [0]
    _walk_includes(path, inc_id_counter, scoped_blocks, includes,
                   _zero_offsets(), 0, warnings, set())

    parts, materials, sections = [], [], []
    transforms = {}
    elem_counts, node_count = {}, 0
    part_elements = {}   # pid -> {element_kw: count}
    bbox = None          # [xmin, xmax, ymin, ymax, zmin, zmax]

    for blk, off in scoped_blocks:
        kw = blk.keyword
        src = off  # offsets identify provenance; record non-zero set per entity
        nz = {k: v for k, v in off.items() if v}
        if kw.startswith("*PART"):
            for p in extract_parts(blk, off):
                p["src_offsets"] = nz
                parts.append(p)
        elif kw.startswith("*MAT_") and not kw.startswith("*MAT_ADD"):
            dl = _data_lines(blk)
            skip = _title_skip(kw)
            mid = add_offset(slice10(dl[skip], 0), off["IDMOFF"]) if len(dl) > skip else ""
            props = extract_fielded(blk, ncards=2)
            materials.append({"mid": mid, "type": kw, "props": props, "src_offsets": nz})
        elif kw.startswith("*SECTION_"):
            dl = _data_lines(blk)
            skip = _title_skip(kw)
            sid = add_offset(slice10(dl[skip], 0), off["IDMOFF"]) if len(dl) > skip else ""
            props = extract_fielded(blk, ncards=2)
            sections.append({"sid": sid, "type": kw, "props": props, "src_offsets": nz})
        elif kw == "*NODE":
            node_count += len(blk.data_lines)
            for line in _data_lines(blk):
                xyz = _parse_node_xyz(line)
                if xyz is None:
                    continue
                x, y, z = xyz
                if bbox is None:
                    bbox = [x, x, y, y, z, z]
                else:
                    bbox[0] = min(bbox[0], x); bbox[1] = max(bbox[1], x)
                    bbox[2] = min(bbox[2], y); bbox[3] = max(bbox[3], y)
                    bbox[4] = min(bbox[4], z); bbox[5] = max(bbox[5], z)
        elif kw.startswith("*ELEMENT_"):
            elem_counts[kw] = elem_counts.get(kw, 0) + len(blk.data_lines)
            for line in _data_lines(blk):
                pid = _elem_pid(line, off["IDPOFF"])
                if pid is None:
                    continue
                part_elements.setdefault(pid, {})
                part_elements[pid][kw] = part_elements[pid].get(kw, 0) + 1
        elif kw.startswith("*DEFINE_TRANSFORMATION"):
            dl = _data_lines(blk)
            if dl:
                tid = slice10(dl[0], 0)
                ops = []
                for line in dl[1:]:
                    if line.strip() == "":
                        continue
                    option = line[0:10].strip()
                    params = [slice10(line, k) for k in range(1, 8)]
                    params = [p for p in params if p]
                    ops.append({"option": option, "params": params})
                if tid:
                    transforms[tid] = ops

    # attach resolved transform ops to transform-includes for convenience
    for node in includes:
        if node["kind"] == "transform" and node.get("tranid"):
            node["transform"] = transforms.get(node["tranid"], [])

    geometry = _build_geometry(scoped_blocks, parts, sections, materials)

    bbox_out = None
    if bbox is not None:
        bbox_out = {
            "xmin": bbox[0], "xmax": bbox[1],
            "ymin": bbox[2], "ymax": bbox[3],
            "zmin": bbox[4], "zmax": bbox[5],
        }

    return {
        "deck": path,
        "includes": includes,
        "warnings": warnings,
        "parts": parts,
        "materials": materials,
        "sections": sections,
        "bbox": bbox_out,
        "part_elements": part_elements,
        "geometry": geometry,
        "counts": {
            "parts": len(parts),
            "materials": len(materials),
            "sections": len(sections),
            "nodes": node_count,
            "elements": sum(elem_counts.values()),
            "elements_by_type": elem_counts,
            "includes": len(includes),
        },
    }


def summary_text(idx: dict) -> str:
    c = idx["counts"]
    out = [f"# Model summary: {idx['deck']}"]
    out.append(
        f"parts={c['parts']} materials={c['materials']} sections={c['sections']} "
        f"nodes={c['nodes']} elements={c['elements']} includes={c['includes']}"
    )
    if c["elements_by_type"]:
        out.append("elements by type: " + ", ".join(
            f"{k}={v}" for k, v in sorted(c["elements_by_type"].items())))
    if idx.get("bbox"):
        b = idx["bbox"]
        out.append(
            f"bounding box (raw coords, transforms not applied): "
            f"x[{b['xmin']:g}, {b['xmax']:g}] "
            f"y[{b['ymin']:g}, {b['ymax']:g}] "
            f"z[{b['zmin']:g}, {b['zmax']:g}]")
    if idx["includes"]:
        out.append("\nincludes (id | kind | resolved | offsets | file):")
        for n in idx["includes"]:
            offs = ", ".join(f"{k}={v}" for k, v in n["offsets"].items()) or "-"
            r = "ok" if n["resolved"] else "MISSING"
            tr = f" tranid={n['tranid']}" if n.get("tranid") else ""
            out.append(f"  {n['id']:>3} | {n['kind']:9} | {r:7} | {offs}{tr} | {n['filename']}")
    if idx["warnings"]:
        out.append("\nwarnings:")
        for w in idx["warnings"]:
            out.append(f"  ! {w}")
    sec_type = {s["sid"]: s["type"] for s in idx["sections"]}
    mat_type = {m["mid"]: m["type"] for m in idx["materials"]}
    geo = idx.get("geometry", {})
    gparts = geo.get("parts", {})
    if geo:
        unsup = geo.get("unsupported_elements", 0)
        note = f" ({unsup} elements unsupported)" if unsup else ""
        out.append(f"\nestimated total mass: {geo.get('total_mass', 0.0):.6g}{note}")
    pe = idx.get("part_elements", {})
    out.append("\nparts (pid | section | material | #elem | #nodes | mass | heading):")
    for p in idx["parts"]:
        nelem = sum(pe.get(p["pid"], {}).values())
        g = gparts.get(p["pid"], {})
        nnodes = g.get("nodes", 0)
        mass = g.get("mass", 0.0)
        out.append(
            f"  {p['pid']:>8} | sec {p['secid']} ({sec_type.get(p['secid'],'?')}) "
            f"| mat {p['mid']} ({mat_type.get(p['mid'],'?')}) | {nelem:>6} | {nnodes:>6} "
            f"| {mass:.4g} | {p['heading']}")
    return "\n".join(out)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        if not os.path.exists(path):
            print(f"missing: {path}")
            continue
        print(summary_text(build_index(path)))
        print()
