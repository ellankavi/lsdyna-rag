"""
LS-DYNA Manual PDF -> YAML keyword database parser.
Reads ls-dyna_manual_volume_i_r12.pdf and produces one YAML file per keyword.

Output schema (simplified for RAG / deck-generation use):
    keyword:   "*SET_BEAM"
    category:  "SET"                # chapter from PDF TOC level 1
    pages:     [40, 42]             # source pages in the manual
    purpose:   "Define a set of beam elements..."
    cards:
      - card: "1"
        repeat: true                # only when applicable
        optional: true              # only when applicable
        fields:
          - name: SID
            type: I                 # I=int, F=float, A=string
            default: none
            desc: "Set ID"
    remarks:   "Prose remarks block, when present."
    related:   ["*PART", "*MAT_RIGID"]   # auto-extracted *KEYWORD mentions
    notes:     ""                   # reserved for user-edited expert notes
"""

import fitz
import yaml
import re
import os
import shutil
import unicodedata

PDF_PATHS = [
    "ls-dyna_manual_volume_i_r12.pdf",
    "ls-dyna_manual_volume_ii_r12.pdf",
    "ls-dyna_manual_volume_iii_r12.pdf",
]
OUTPUT_DIR = "keyword_yaml"


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def normalize_text(t):
    """Replace unicode arrows / special chars with plain ASCII equivalents.

    Also stitches words wrapped across PDF line breaks (hyphen + newline):
      - lowercase-lowercase: always join (word wrap)
      - short-uppercase + uppercase: join (keyword/identifier wrap like DE-\\nFINE_BOX)
    Long-uppercase prefixes (>4 chars) are preserved to keep names like
    Flanagan-Belytschko intact.
    """
    t = unicodedata.normalize("NFKC", t)
    t = t.replace("↓", "see_below").replace("↑", "see_above")
    t = t.replace("‘", "'").replace("’", "'")
    t = t.replace("“", '"').replace("”", '"')
    t = re.sub(r"([a-z])-\s*\n\s*([a-z])", r"\1\2", t)
    t = re.sub(r"\b([A-Z]{1,4})-\s*\n\s*([A-Z])", r"\1\2", t)
    return t


def safe_filename(keyword):
    """Convert *KEYWORD_NAME to a safe filename."""
    name = keyword.lstrip("*")
    name = re.sub(r'[^A-Za-z0-9_\-]', '_', name)
    return name + ".yaml"


# ---------------------------------------------------------------------------
# TOC-based section discovery
# ---------------------------------------------------------------------------

def _expand_titles(raw_title):
    """Split a TOC title into one or more canonical *KEYWORD names.

    Handles the Vol II dual-name format and numeric ranges:
      "*MAT_001/*MAT_ELASTIC"     -> ["*MAT_001",  "*MAT_ELASTIC"]
      "*EOS_021-030/*EOS_USER_DEFINED"
                                  -> ["*EOS_021", ..., "*EOS_030", "*EOS_USER_DEFINED"]
    """
    titles = []
    for piece in raw_title.split("/"):
        piece = piece.strip()
        if not piece:
            continue
        if not piece.startswith("*"):
            piece = "*" + piece
        m = re.match(r"^(\*[A-Z][A-Z0-9_]*?)(\d+)-(\d+)$", piece)
        if m:
            prefix = m.group(1)
            start, end = int(m.group(2)), int(m.group(3))
            digits = len(m.group(2))
            for i in range(start, end + 1):
                titles.append(f"{prefix}{i:0{digits}d}")
        else:
            titles.append(piece)
    return titles


def get_keyword_sections(doc):
    """Return list of section dicts {titles, start_page, end_page, category}.

    `titles` is a list — most sections have one canonical name, but Vol II
    entries like "*MAT_001/*MAT_ELASTIC" expand to multiple names sharing
    the same source pages.

    `category` comes from the most recent TOC level-1 entry with leading "*"
    stripped (LS-DYNA's chapter headings are themselves keyword names).
    """
    toc = doc.get_toc()
    # Some L1 entries (*HOURGLASS, *DAMPING, *PARAMETER, *KEYWORD, *PART, ...)
    # are real keywords as well as chapter headings. Capture them as sections
    # too — but only when no L2 child shares the exact same name (which would
    # mean the L1 is purely a chapter intro, e.g. *AIRBAG → *AIRBAG_SIMPLE_*).
    l1_titles = [(t.strip(), p) for lvl, t, p in toc
                 if lvl == 1 and t.strip().startswith("*")]
    l2_3_names = {t.strip().split("/")[0].strip() for lvl, t, _ in toc
                  if lvl in (2, 3) and t.strip().startswith("*")}

    kw_entries = []
    current_category = None
    for lvl, title, page in toc:
        title = title.strip()
        if lvl == 1:
            current_category = title.lstrip("*")
            if title.startswith("*") and title not in l2_3_names:
                kw_entries.append((title, page, current_category))
        elif lvl in (2, 3) and title.startswith("*"):
            kw_entries.append((title, page, current_category))

    sections = []
    for i, (title, page, category) in enumerate(kw_entries):
        end_page = kw_entries[i + 1][1] if i + 1 < len(kw_entries) else len(doc) + 1
        sections.append({
            "titles": _expand_titles(title),
            "start_page": page,
            "end_page": end_page,
            "category": category,
        })
    return sections


def get_section_text(doc, start_page, end_page, max_pages=30):
    """Concatenate plain text for pages [start_page, end_page) (1-based)."""
    pages = min(end_page - start_page, max_pages)
    parts = []
    for p in range(start_page - 1, start_page - 1 + pages):
        if 0 <= p < len(doc):
            parts.append(normalize_text(doc[p].get_text("text")))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Text parsers
# ---------------------------------------------------------------------------

def strip_page_headers(text):
    """Remove running page headers/footers like 'LS-DYNA R12', '12-7 (CONTROL)',
    and the keyword-name running headers (e.g. '*AIRBAG' alone on a line)
    that PyMuPDF emits at every page boundary."""
    text = re.sub(r"LS-DYNA R\d+\s*\n", "", text)
    text = re.sub(r"\d+-\d+\s*\(\w[\w\s/]*\)\s*\n", "", text)
    text = re.sub(r"\n\s*\*[A-Z][A-Z0-9_]+\s+\*[A-Z][A-Z0-9_]+\s*\n", "\n", text)
    return text


def parse_purpose(text):
    """Extract the Purpose: ... paragraph."""
    m = re.search(
        r"Purpose:\s*(.+?)(?=\n\s*\n|\n\s*Card\s+Summary|\n\s*Card\s+\d|"
        r"\n\s*Available options|\n\s*OPTIONS FOR|\Z)",
        text, re.DOTALL
    )
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    return ""


def _is_valid_option_value(v):
    """Return True if v looks like a valid LS-DYNA keyword option suffix."""
    if re.match(r"^<[A-Z]+>$", v):
        return True
    if re.match(r"^[A-Z][A-Z0-9_]*$", v) and len(v) >= 2:
        return True
    if re.match(r"^[0-9]{2,}[a-z]?$", v):
        return True
    return False


def parse_options(text):
    """Detect option blocks. Returns dict; format depends on PDF block style."""
    options = {}

    # Pattern 1: "Available options include/are:\n<BLANK>\nMERGE\n..."
    m = re.search(
        r"Available options (?:include|are):\s*\n(.*?)"
        r"(?=\nPurpose:|Purpose:|\n\s*\n\w|\n\s*Card\s|\nInclude |\nCard Sets"
        r"|\n[A-Z][a-z]|\nThe |\nNote:|\nwhich )",
        text, re.DOTALL
    )
    if m:
        raw = m.group(1).strip()
        lines = [l.strip() for l in raw.split("\n") if l.strip()]
        has_option_headers = any(re.match(r"^OPTION\d+[\s:]", l) for l in lines)
        if has_option_headers:
            current_opt = None
            for line in lines:
                opt_m = re.match(r"^(OPTION\d+)[\s:](.*)", line)
                if opt_m:
                    current_opt = opt_m.group(1)
                    options[current_opt] = {
                        "required": False,
                        "description": opt_m.group(2).strip(),
                        "allowed_values": [],
                    }
                elif current_opt and re.match(r"^[A-Z][A-Z0-9_]+$", line):
                    options[current_opt]["allowed_values"].append(line)
                elif current_opt and re.match(r"^[A-Z][A-Z0-9_]+\s*\(", line):
                    options[current_opt]["allowed_values"].append(line.split("(")[0].strip())
        else:
            has_blank = "<BLANK>" in raw or "<OPTION>" in raw
            vals = [v for v in lines if _is_valid_option_value(v) and v not in ("<BLANK>", "<OPTION>")]
            if has_blank:
                vals = [""] + vals
            if vals:
                options["_base_options"] = vals

    # Pattern 2: "OPTIONS FOR *X KEYWORD" table
    if not options and re.search(r"OPTIONS FOR \*\w[\w_]* KEYWORD", text):
        section_m = re.search(
            r"OPTIONS FOR \*\w[\w_]* KEYWORD\s*\n.*?(?=Allowed values for OPTION)",
            text, re.DOTALL
        )
        if section_m:
            block = section_m.group(0)
            lines = [l.strip() for l in block.split("\n") if l.strip()]
            i = 0
            while i < len(lines):
                if re.match(r"^OPTION\d+$", lines[i]):
                    opt_name = lines[i]
                    req = lines[i + 1] if i + 1 < len(lines) else "No"
                    desc = lines[i + 2] if i + 2 < len(lines) else ""
                    if re.match(r"^(Yes|No)$", req, re.IGNORECASE) and not re.match(r"^OPTION\d+$", desc):
                        options[opt_name] = {
                            "required": req.strip() == "Yes",
                            "description": desc.strip(),
                            "allowed_values": [],
                        }
                        i += 3
                    else:
                        i += 1
                else:
                    i += 1
        for opt_key in list(options.keys()):
            m3 = re.search(
                rf"Allowed values? for {re.escape(opt_key)}:\s*\n(.*?)"
                rf"(?=Allowed values? for OPTION|\n\s*Card\s|\Z)",
                text, re.DOTALL
            )
            if m3:
                raw_vals = [v.strip() for v in m3.group(1).split("\n") if v.strip()]
                values = []
                for v in raw_vals:
                    if len(v) > 100:
                        continue
                    if re.match(r"^[A-Z][A-Z0-9_\-]+$", v):
                        values.append(v)
                    elif re.match(r"^[A-Z][A-Z0-9_\-]+\s*\(.*\)$", v):
                        values.append(v.split("(")[0].strip())
                if isinstance(options[opt_key], dict):
                    options[opt_key]["allowed_values"] = values
                else:
                    options[opt_key] = values

    # Pattern 3: "For OPTIONn ..." or "Available options for OPTIONn ..."
    if not options and re.search(
        r"(?:For\s+OPTION\d+\s+(?:the\s+)?available\s+options?|Available\s+options\s+for\s+OPTION\d+)",
        text
    ):
        options = _parse_for_option_blocks(text)

    # Pattern 4: "OPTION1 may be any of [the items in the following list]:"
    # (used by *DATABASE — long bullet-style list of name + multi-line desc)
    if not options:
        m4 = re.search(
            r"OPTION\d?\s+may\s+be\s+(?:any\s+of\s+)?"
            r"(?:the\s+(?:items\s+in\s+the\s+)?following(?:\s+list)?)?:?\s*\n(.*?)"
            r"(?=\n\s*Card\s+\d|\n\s*OPTION2\b|\Z)",
            text, re.DOTALL
        )
        if m4:
            block = m4.group(1)
            vals = []
            for line in block.split("\n"):
                stripped = line.strip()
                # Pure ALL_CAPS identifier on its own line = an option value
                if re.match(r"^[A-Z][A-Z0-9_]+$", stripped) and 2 <= len(stripped) <= 30:
                    vals.append(stripped)
            if vals:
                options["OPTION1"] = {
                    "required": True,
                    "description": "See list of options",
                    "allowed_values": vals,
                }

    return options


def _build_option_entry(opt_name: str, raw_vals_text: str) -> dict:
    """Parse raw text for one OPTION block into an option entry dict."""
    lines = [l.strip() for l in raw_vals_text.split("\n") if l.strip()]
    vals = [v for v in lines if _is_valid_option_value(v) and v not in ("<BLANK>", "<OPTION>")]
    has_blank = "<BLANK>" in raw_vals_text
    if has_blank:
        vals = [""] + vals
    return {
        "required": opt_name == "OPTION1" and not has_blank,
        "description": "See allowed values",
        "allowed_values": vals,
    }


def _parse_for_option_blocks(text):
    """Extract option blocks matching 'For OPTIONn ...' or 'Available options for OPTIONn ...'."""
    options = {}
    # Two PDF phrasings for the same structure; first-writer wins (don't overwrite).
    patterns = [
        r"For\s+(OPTION\d+)\s+(?:the\s+)?available\s+options?\s+(?:are|is|include)\s*:?\s*\n(.*?)"
        r"(?=For\s+OPTION\d+|Available\s+options\s+for\s+OPTION|Purpose:|Card\s+\d|\Z)",
        r"Available\s+options\s+for\s+(OPTION\d+)\s+include:\s*\n(.*?)"
        r"(?=For\s+OPTION\d+|Available\s+options\s+for\s+OPTION|Purpose:|Card\s+\d|\Z)",
    ]
    for pattern in patterns:
        for m in re.finditer(pattern, text, re.DOTALL):
            opt_name = m.group(1)
            if opt_name not in options:
                options[opt_name] = _build_option_entry(opt_name, m.group(2))
    return options


def _parse_card_condition(card_label, full_text):
    """Map a lettered card (e.g. '2a') to the option(s) it applies to."""
    num_m = re.match(r"(\d+)([a-z])", card_label)
    if not num_m:
        return None

    cond_m = re.search(
        rf"Card\s+{re.escape(card_label)}\b[.\s]+This\s+card\s+is\s+(?:included|used)"
        rf"\s+if\s+and\s+only\s+if\s+(.+?)(?=\.\s+Include|\.\s+Set\s+one|\.\s*\n[A-Z]|\n\n)",
        full_text, re.IGNORECASE | re.DOTALL
    )
    if not cond_m:
        cond_m = re.search(
            rf"Card\s+{re.escape(card_label)}\b[.\s]+Include\s+this\s+card\s+if\s+and\s+only\s+if\s+(.+?)"
            rf"(?=\.\s+Include|\.\s+Set\s+one|\.\s*\n[A-Z]|\n\n)",
            full_text, re.IGNORECASE | re.DOTALL
        )
    if cond_m:
        condition = cond_m.group(1).strip().replace("\n", " ")
    else:
        cond_m2 = re.search(
            rf"This\s+Card\s+{re.escape(num_m.group(1))}\s+format\s+applies\s+to\s+(.+?)(?=\.\s|\n)",
            full_text, re.IGNORECASE
        )
        if cond_m2:
            condition = cond_m2.group(1).strip()
        else:
            return None

    results = []
    if re.search(r"<BLANK>|unset|not set|keyword option is left unset", condition, re.IGNORECASE):
        results.append("")
    for opt_m in re.finditer(r"\b([A-Z][A-Z0-9_]+)\s+(?:keyword\s+)?option", condition):
        name = opt_m.group(1)
        if name not in ("BLANK", "OPTION"):
            results.append(name)
    for or_m in re.finditer(r"\bor\s+is\s+([A-Z][A-Z0-9_]+)\b", condition, re.IGNORECASE):
        name = or_m.group(1).upper()
        if name not in results:
            results.append(name)
    return results if results else None


def parse_cards(text):
    """Parse all card tables. Returns list of card dicts (internal shape).

    Field width defaults to 10 (the LS-DYNA standard for fixed-format cards).
    Non-uniform mesh keywords (*NODE 8/16/16/16/8/8/8, *ELEMENT_* I8s, etc.)
    override via WIDTH_OVERRIDES in _simplify_card. The PDF column ruler
    (the "1 2 3 ... N" row beneath "Card N") is only used to count fields,
    not to derive widths — its cell count doesn't reliably reflect actual
    field width.
    """
    cards = []
    card_header_re = re.compile(r"Card\s+(\d+[a-z]?)\s*\n([\d\s]+)\n")
    card_starts = [(m.start(), m.group(1)) for m in card_header_re.finditer(text)]
    if not card_starts:
        return cards

    for idx, (pos, card_label) in enumerate(card_starts):
        end_pos = card_starts[idx + 1][0] if idx + 1 < len(card_starts) else len(text)
        card_text = text[pos:end_pos]

        col_line_m = re.search(r"Card\s+\S+\s*\n([\d\s]+)\n", card_text)
        if col_line_m:
            col_tokens = col_line_m.group(1).split()
            num_fields = len(col_tokens) if col_tokens else 8
        else:
            num_fields = 8

        default_width = 10

        variables = _parse_table_row(card_text, "Variable")
        types = _parse_table_row(card_text, "Type")
        defaults = _parse_table_row(card_text, "Default")

        fields = []
        for i in range(num_fields):
            var_name = variables[i] if i < len(variables) else ""
            var_type = types[i] if i < len(types) else ""
            var_default = defaults[i] if i < len(defaults) else ""
            if var_name or var_type:
                fields.append({
                    "name": var_name.strip() if var_name else None,
                    "type": var_type.strip() if var_type else None,
                    "default": _clean_default(var_default),
                })

        optional_card = bool(re.search(r"This card is optional", card_text[:300], re.IGNORECASE))
        repeatable = bool(re.search(r"Include as many cards", card_text[:300], re.IGNORECASE))

        num_m = re.match(r"(\d+)([a-z]?)", card_label)
        card_dict = {
            "card_label": card_label,
            "card_number": int(num_m.group(1)) if num_m else 0,
            "fields": fields,
            "optional": optional_card,
            "repeatable": repeatable,
            "default_field_width": default_width,
        }
        applies_to = _parse_card_condition(card_label, text)
        if applies_to is not None:
            card_dict["applies_to_option"] = applies_to
        cards.append(card_dict)

    return cards


def _parse_table_row(text, row_label):
    m = re.search(
        rf"{re.escape(row_label)}\s*\n(.*?)(?=\n(?:Variable|Type|Default|Remarks|Card\s+\d[a-z]?|\s*VARIABLE|\s*$))",
        text, re.DOTALL
    )
    if not m:
        return []
    tokens = [t.strip() for t in m.group(1).split("\n")]
    while tokens and not tokens[0]:
        tokens.pop(0)
    while tokens and not tokens[-1]:
        tokens.pop()
    return tokens


def _clean_default(val):
    if val is None:
        return None
    v = val.strip()
    if not v:
        return None
    return v


def _looks_like_garbage_desc(desc):
    """Detect entries where parser captured table column data instead of prose.
    Requires multiple table-cell tokens to avoid rejecting legitimate prose
    like 'Default hourglass coefficient.' or 'Type of element...'."""
    if not desc.strip():
        return True
    if re.match(r"^Type\s+[IFA](\s+[IFA])+\b", desc):
        return True
    if re.match(r"^Default\s+([\d.\-]+|none)\s+([\d.\-]+|none)\b", desc):
        return True
    if re.match(r"^[\d\s.,\-]+$", desc):
        return True
    return False


def _strip_trailing_card_noise(desc):
    """Strip trailing table-header noise (column nums, 'Variable', 'Type X X X')."""
    if not desc:
        return desc
    desc = re.sub(
        r"\s+(Card\s+\d+[a-z]?\s*)?(\d+\s+){0,8}(Variable|Type\s+[A-Z](\s+[A-Z])*)\s*$",
        "", desc
    ).strip()
    desc = re.sub(r"\s+Card\s+\d+[a-z]?\s*$", "", desc).strip()
    return desc


def parse_variable_descriptions_and_remarks(text):
    """
    Returns (descs_dict, remarks_text_or_None).

    Bounds the scan to the keyword's own section by truncating at the next
    "Card N" header or "*KEYWORD" line. Splits at "Remarks:" so prose remarks
    don't bleed into the last variable's description (the main parser bug
    in the previous version).
    """
    descs = {}
    remarks = None

    header_m = re.search(r"VARIABLE\s+DESCRIPTION\s*\n", text)
    if not header_m:
        return descs, remarks

    body = text[header_m.end():]

    # Stop at next major boundary (next card or next keyword section header).
    section_end = len(body)
    for pat in [r"\nCard\s+\d", r"\n\s*\*[A-Z][A-Z0-9_]+\s*\n"]:
        m = re.search(pat, body)
        if m and m.start() < section_end:
            section_end = m.start()
    body = body[:section_end]

    # Split off Remarks block.
    remarks_m = re.search(r"\n\s*Remarks?:?\s*\n", body)
    if remarks_m:
        descs_text = body[:remarks_m.start()]
        remarks_raw = body[remarks_m.end():]
        remarks = re.sub(r"\s+", " ", remarks_raw).strip() or None
    else:
        descs_text = body

    # Parse VARIABLE / DESCRIPTION pairs.
    lines = descs_text.split("\n")
    current_var = None
    current_lines = []

    def _flush():
        if current_var is None:
            return
        desc = re.sub(r"\s+", " ", " ".join(current_lines)).strip()
        desc = _strip_trailing_card_noise(desc)
        if desc and not _looks_like_garbage_desc(desc):
            descs[current_var] = desc

    def _reset():
        nonlocal current_var, current_lines
        _flush()
        current_var = None
        current_lines = []

    for line in lines:
        stripped = line.strip()
        # Blank line = paragraph break in the manual; ends this variable's prose.
        if not stripped:
            _reset()
            continue
        # Skip pure column-number lines (e.g. "1 2 3 4 5 6 7 8").
        if re.match(r"^[\d\s]+$", stripped):
            continue
        # "Card N" header or bare "*KEYWORD" line signals a new section boundary.
        if re.match(r"^Card\s+\d+[a-z]?\b", stripped) or re.match(r"^\*[A-Z][A-Z0-9_]+$", stripped):
            _reset()
            continue
        # ALL_CAPS identifier (1–20 chars) on its own = start of a new variable.
        if re.match(r"^[A-Z][A-Z0-9_]{1,19}$", stripped):
            _flush()
            current_var = stripped
            current_lines = []
        elif current_var:
            current_lines.append(stripped)
    _flush()

    return descs, remarks


def extract_cross_refs(text, current_keyword):
    """Pull *KEYWORD mentions from text.

    Filters out:
      - the keyword's own name
      - template placeholder leaks (anything containing "OPTION" digits)
      - trailing-underscore artifacts (from "_{OPTION1}" templates)
      - PDF line-wrap fragments: if both *FOO and *FOO_LONGER appear, the
        shorter one is dropped (it's almost always a hyphenated wrap)
    """
    raw = set()
    for m in re.finditer(r"\*([A-Z][A-Z0-9_]+)", text):
        ref = "*" + m.group(1).rstrip("_")
        if ref == current_keyword:
            continue
        if re.search(r"OPTION\d", ref):
            continue
        if len(ref) <= 2:
            continue
        raw.add(ref)

    refs = set(raw)
    for r in raw:
        for other in raw:
            if other != r and other.startswith(r + "_"):
                refs.discard(r)
                break
    return sorted(refs)


# ---------------------------------------------------------------------------
# YAML output (simplified schema)
# ---------------------------------------------------------------------------

# Per-keyword non-uniform field widths (in characters). Only listed for
# keywords whose cards don't use the uniform default derived from the
# PDF's column ruler. Card 1 widths only — multi-card mesh keywords use
# the same widths on every line in practice.
#
# Keys are matched as PREFIXES against the canonical *KEYWORD name, longest
# match wins. The width list applies positionally to card-1 fields; trailing
# fields beyond the list re-use the last entry.
WIDTH_OVERRIDES = {
    "*NODE":              [8, 16, 16, 16, 8, 8, 8],
    "*ELEMENT_BEAM":      [8],   # all I8: EID, PID, N1..N3, ORIENT, ...
    "*ELEMENT_SHELL":     [8],   # all I8: EID, PID, N1..N4 (or N1..N8)
    "*ELEMENT_SOLID":     [8],
    "*ELEMENT_TSHELL":    [8],
    "*ELEMENT_DISCRETE":  [8, 8, 8, 8, 8, 16, 8, 8],     # EID PID N1 N2 VID S PF OFFSET
    "*ELEMENT_MASS":      [8, 8, 16, 8],                 # EID NID MASS PID
    "*ELEMENT_INERTIA":   [8, 8, 16, 16, 16, 8],
    "*ELEMENT_SEATBELT":  [8],
    "*ELEMENT_PLOTEL":    [8],
    "*ELEMENT_SPH":       [8, 8, 16],
    "*ELEMENT_DIRECT_MATRIX_INPUT": [8],
}


def _resolve_field_widths(keyword: str, default_width: int, n_fields: int) -> list[int]:
    """Return a list of n_fields widths for the given keyword.

    Matches WIDTH_OVERRIDES by longest prefix; falls back to default_width.
    Override lists shorter than n_fields are extended by repeating the last
    entry (covers e.g. *ELEMENT_SOLID with 10 node IDs all I8 from one
    "[8]" entry)."""
    kw = keyword.upper()
    best = None
    for prefix, widths in WIDTH_OVERRIDES.items():
        if kw.startswith(prefix) and (best is None or len(prefix) > len(best[0])):
            best = (prefix, widths)
    if best is None:
        return [default_width] * n_fields
    widths = list(best[1])
    if len(widths) < n_fields:
        widths += [widths[-1]] * (n_fields - len(widths))
    return widths[:n_fields]


def _simplify_card(card_internal, keyword: str = ""):
    """Convert internal card dict to clean output card dict."""
    out = {"card": card_internal["card_label"]}
    if card_internal.get("repeatable"):
        out["repeat"] = True
    if card_internal.get("optional"):
        out["optional"] = True
    raw_fields = [f for f in card_internal.get("fields", [])
                  if f.get("name") or f.get("type")]
    widths = _resolve_field_widths(
        keyword, card_internal.get("default_field_width", 10), len(raw_fields)
    )
    fields = []
    for i, f in enumerate(raw_fields):
        sf = {"name": f.get("name"), "type": f.get("type"), "width": widths[i]}
        d = f.get("default")
        if d is not None and str(d).strip():
            sf["default"] = d
        if f.get("desc"):
            sf["desc"] = f["desc"]
        fields.append(sf)
    out["fields"] = fields
    return out


def build_yaml_data(title, text, category, pages):
    """Parse a PDF section. Returns (metadata_dict, internals_dict).

    metadata_dict  — the fields that go directly into the output YAML:
                     keyword, category, pages, purpose, remarks, related.
    internals_dict — intermediate state needed for option expansion before
                     writing: options (for expand_keyword_options) and
                     cards (for _simplify_card / _card_matches).
    """
    clean_text = strip_page_headers(text)

    purpose = parse_purpose(clean_text)
    options = parse_options(clean_text)
    cards_internal = parse_cards(clean_text)
    var_descs, remarks_text = parse_variable_descriptions_and_remarks(clean_text)

    for card in cards_internal:
        for field in card.get("fields", []):
            fname = field.get("name")
            if fname and fname in var_descs:
                field["desc"] = var_descs[fname]

    related = extract_cross_refs(clean_text, title)

    metadata = {
        "keyword": title,
        "category": category,
        "pages": list(pages),
        "purpose": purpose,
        "remarks": remarks_text,
        "related": related,
    }
    internals = {
        "options": options,
        "cards": cards_internal,
    }
    return metadata, internals


# ---------------------------------------------------------------------------
# Option expansion
# ---------------------------------------------------------------------------

def expand_keyword_options(title, options):
    if not options:
        return [title]
    if "_base_options" in options:
        vals = options["_base_options"]
        base = re.sub(r"_\{OPTION\d*\}", "", title).rstrip("_")
        expanded = [base if v == "" else base + "_" + v for v in vals]
        return expanded if expanded else [title]
    if "OPTION1" in options and isinstance(options["OPTION1"], dict):
        vals = options["OPTION1"].get("allowed_values", [])
        if vals:
            base = re.sub(r"_\{?OPTION\d\}?.*", "", title).rstrip("_")
            expanded = [base if v == "" else base + "_" + v for v in vals]
            return expanded if expanded else [title]
    return [title]


def _card_matches(card_internal, suffix):
    cond = card_internal.get("applies_to_option")
    if cond is None:
        return True
    if suffix in cond:
        return True
    for token in cond:
        if token and suffix.endswith(token):
            return True
    return False


# ---------------------------------------------------------------------------
# YAML serialisation: force flow style for compact field dicts
# ---------------------------------------------------------------------------

def _yaml_dump(data, fp):
    yaml.dump(
        data, fp,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
        width=120,
    )


def _final_dict(metadata, kw_name, expanded_cards):
    """Assemble the canonical output YAML dict from parsed metadata and simplified cards."""
    out = {
        "keyword": kw_name,
        "category": metadata["category"],
        "pages": metadata["pages"],
        "purpose": metadata["purpose"] or "",
        "cards": expanded_cards,
    }
    if metadata["remarks"]:
        out["remarks"] = metadata["remarks"]
    if metadata["related"]:
        out["related"] = metadata["related"]
    out["notes"] = ""
    return out


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def _process_section(sec, doc, output_dir, written_keywords):
    """Parse one section, expand variants, and write YAMLs.
    Returns (n_written, n_skipped). `written_keywords` set is updated in
    place to enforce first-write-wins across PDFs and dual-name expansions."""
    start = sec["start_page"]
    end = sec["end_page"]
    category = sec["category"]
    pages = (start, end - 1)

    text = get_section_text(doc, start, end, max_pages=25)
    if "Purpose:" not in text and "Card" not in text:
        return 0, 1

    primary_title = sec["titles"][0]
    try:
        metadata, internals = build_yaml_data(primary_title, text, category, pages)
    except Exception as e:
        print(f"  ERROR parsing {primary_title}: {e}")
        return 0, 1

    options = internals["options"]
    cards_internal = internals["cards"]

    written = 0
    for title in sec["titles"]:
        # Per-title option expansion (the title may differ in length so the
        # base prefix differs, e.g. *MAT_001 vs *MAT_ELASTIC).
        expanded = expand_keyword_options(title, options)

        if len(expanded) > 1:
            if "_base_options" in options:
                kw_base = re.sub(r"_\{OPTION\d*\}", "", title).rstrip("_")
            else:
                kw_base = re.sub(r"_OPTION\d.*", "", title)
            for kw in expanded:
                if kw in written_keywords:
                    continue
                option_suffix = kw[len(kw_base):].lstrip("_")
                filtered = [c for c in cards_internal if _card_matches(c, option_suffix)]
                expanded_cards = [_simplify_card(c, kw) for c in filtered]
                out = _final_dict(metadata, kw, expanded_cards)
                with open(os.path.join(output_dir, safe_filename(kw)), "w", encoding="utf-8") as f:
                    _yaml_dump(out, f)
                written_keywords.add(kw)
                written += 1
        else:
            if title in written_keywords:
                continue
            expanded_cards = [_simplify_card(c, title) for c in cards_internal]
            out = _final_dict(metadata, title, expanded_cards)
            with open(os.path.join(output_dir, safe_filename(title)), "w", encoding="utf-8") as f:
                _yaml_dump(out, f)
            written_keywords.add(title)
            written += 1

    return written, 0


def main():
    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR)

    written_keywords: set[str] = set()
    total_written = 0
    total_skipped = 0
    total_sections = 0

    for pdf_path in PDF_PATHS:
        if not os.path.exists(pdf_path):
            print(f"Skipping missing PDF: {pdf_path}")
            continue
        print(f"\nOpening {pdf_path} ...")
        doc = fitz.open(pdf_path)
        sections = get_keyword_sections(doc)
        print(f"  Found {len(sections)} sections in TOC.")
        total_sections += len(sections)
        for sec in sections:
            w, s = _process_section(sec, doc, OUTPUT_DIR, written_keywords)
            total_written += w
            total_skipped += s

    print(f"\nDone. {total_sections} sections scanned across {len(PDF_PATHS)} PDFs.")
    print(f"      {total_written} YAML files written, {total_skipped} sections skipped.")
    print(f"      Output: {OUTPUT_DIR}/  ({len(written_keywords)} unique keywords)")


if __name__ == "__main__":
    main()
