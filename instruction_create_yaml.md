# Instructions: Re-creating the LS-DYNA Keyword YAML Database

## Overview

These instructions explain how to regenerate the `keyword_yaml/` directory containing one YAML file per LS-DYNA keyword, parsed from the manual PDF. The entire process is handled by a single Python script.

---

## Prerequisites

**PDF file required:**
```
ls-dyna_manual_volume_i_r12.pdf
```
Place it in the same directory as `parse_lsdyna_keywords.py`.

**Python packages required:**
```bash
pip install PyMuPDF PyYAML
```
Tested with: PyMuPDF 1.27.2.2, PyYAML 6.0, Python 3.x

---

## Running the Script

```bash
python parse_lsdyna_keywords.py
```

The script will:
1. Open the PDF and read its Table of Contents
2. Extract all `*KEYWORD` sections (TOC levels 2 and 3 starting with `*`)
3. Parse each section for purpose, cards, options, and variable descriptions
4. Expand keywords with option variants into separate YAML files
5. Write all YAMLs to `keyword_yaml/` (directory is wiped clean before each run)

Expected output: ~1,156 YAML files, ~12 sections skipped (chapter intros without card data).

---

## Output Format

Each YAML file is named `KEYWORD_NAME.yaml` (asterisk and special characters stripped). Example: `*SET_BEAM` → `SET_BEAM.yaml`.

### YAML structure

```yaml
keyword: '*SET_BEAM'
purpose: 'Define a set of beam elements...'
cards:
  - card_number: 1
    card_label: '1'
    optional: false
    num_fields: 8
    field_width_chars: 10
    fields:
      - field: 1
        name: SID
        type: I
        default: none
        remarks: null
        description: Set ID
    applies_to_option:          # only present on lettered cards (2a, 2b, ...)
      - ''                      # '' = base/blank keyword option
additional_variable_descriptions: {}   # variables described in prose but not in card table
base_keyword: '*SET_BEAM'              # only present on expanded variants
optional_suffixes: {}                  # optional OPTIONn metadata, if any
```

Field types: `I` = integer, `F` = float, `A` = character string.

---

## How Keyword Variants Are Expanded

### Simple suffix options (`*NODE_{OPTION}`)

When the PDF has:
```
Available options include:
<BLANK>
MERGE
```
This produces `NODE.yaml` and `NODE_MERGE.yaml`. The `<BLANK>` entry becomes the base keyword (no suffix). Stored internally as `_base_options: ["", "MERGE"]`.

### Multi-option format (`*CONTACT_OPTION1_...`)

When the PDF has an `OPTIONS FOR *X KEYWORD` table with `OPTION1`, `OPTION2`, ..., and `Allowed values for OPTION1:` blocks, the keyword is expanded on all OPTION1 values (required options) or left as-is for optional ones.

### "For OPTIONn" format (`*SET_BEAM_{OPTION1}_{OPTION2}`)

The PDF may use any of these equivalent formats — the parser handles all of them:
```
For OPTION1 the available options are:      ← standard
For OPTION1 available options are:          ← no "the" (*SET_PART)
For OPTION1 the available options include:  ← verb "include" (*NODE_THICKNESS)
For OPTION1 the available options are       ← no colon (*PART)
Available options for OPTION1 include:      ← inverted form (*FREQUENCY_DOMAIN_LOCAL)
Available options are:                      ← no "for OPTIONn" (*PERTURBATION)
```

If OPTION1 has `<BLANK>` in its values, the base keyword is included in the expansion (e.g., `SET_BEAM.yaml` + `SET_BEAM_GENERATE.yaml`). If no `<BLANK>`, only the named variants are created (e.g., `PERTURBATION_MAT.yaml`, `PERTURBATION_NODE.yaml`, `PERTURBATION_SHELL_THICKNESS.yaml`).

---

## How Lettered Cards Are Handled

The PDF uses lettered card variants like `Card 2a`, `Card 2b`, `Card 2c`, `Card 2d` — each applying to a different keyword option. The parser detects the condition from the Card Summary block using patterns like:

```
Card 2b.  This card is included if and only if the GENERATE keyword option is used.
Card 2a.  This card is included if and only if the keyword option is left unset or is LIST.
```

The detection handles:
- `"This card is included if and only if"` — primary pattern
- `"This card is used if and only if"` — alternate verb
- `"Include this card if and only if"` — older style
- Multi-line conditions (PDF line wrapping mid-sentence)
- "Or" conditions: `applies_to_option` becomes a list, e.g. `['', 'LIST']`
- Partial name matching: condition says "GENERATE", actual option is "LIST_GENERATE" (suffix match)
- Fallback: `"This Card N format applies to..."` prose near the card table

Each expanded variant YAML receives only the cards that apply to it (unconditional cards + its matching lettered card).

---

## Key Implementation Details

### `parse_lsdyna_keywords.py` — function map

| Function | Purpose |
|---|---|
| `get_keyword_sections(doc)` | Reads PDF TOC, returns list of `{title, start_page, end_page}` for all `*KEYWORD` entries at TOC levels 2–3 |
| `get_section_text(doc, start, end)` | Extracts plain text for the section pages (max 25 pages) |
| `strip_page_headers(text)` | Removes PDF running headers like `LS-DYNA R12` and `12-7 (CONTROL)` |
| `parse_purpose(text)` | Extracts `Purpose: ...` paragraph |
| `parse_options(text)` | Detects all 3 option format patterns, returns options dict |
| `_parse_for_option_blocks(text)` | Handles "For OPTIONn..." and "Available options for OPTIONn..." formats |
| `_is_valid_option_value(v)` | Filters out card column numbers and prose — only keeps ALL_CAPS identifiers and a small whitelist of numeric-suffixed options |
| `parse_cards(text)` | Parses all card tables; assigns `applies_to_option` list to lettered cards |
| `_parse_card_condition(card_label, text)` | Returns list of option strings a lettered card applies to, or `None` if unconditional |
| `_parse_table_row(text, start, end)` | Parses a single card table (variable names, types, defaults, field widths) |
| `parse_var_descriptions(text)` | Extracts variable description blocks (VARIABLE / DESCRIPTION sections) |
| `expand_keyword_options(title, options)` | Given parsed options, returns list of expanded keyword names |
| `build_yaml_data(title, text)` | Orchestrates all parsers for a single section; returns the data dict |
| `main()` | Full pipeline: iterates sections, calls `build_yaml_data`, calls `expand_keyword_options`, filters cards per variant, writes YAMLs |

### Card table parsing

Card tables are identified by this pattern in the raw PDF text:
```
Card N
1  2  3  4  5  6  7  8
Variable
NAME1  NAME2  NAME3  ...
Type
I  F  F  ...
Default
none  0.  0.  ...
```
The parser splits on field-position rows (lines of 1–8 single digits separated by spaces) and reads variable names, types, and defaults from subsequent rows.

### `_is_valid_option_value` filter

Rejects values that look like card column numbers (single digits 1–8), short lowercase words, or long prose sentences. Accepts:
- All-uppercase identifiers (`MERGE`, `GENERATE`, `SHELL_THICKNESS`)
- Bracketed placeholders (`<BLANK>`, `<OPTION>`) — handled separately
- Small whitelist of numeric-suffixed options: `936`, `3858` (legitimate keyword suffixes in the manual)

---

## Troubleshooting

**Bogus numeric-suffixed files appear** (e.g., `SOME_KEYWORD_1.yaml`):
The option block regex captured card column numbers. Check `parse_options()` Pattern 1 terminator regex and `_is_valid_option_value()`. Only `CONTROL_HOURGLASS_936.yaml` and `DEFINE_CURVE_3858.yaml` are legitimate.

**A keyword with lettered cards is not being split into variants:**
1. Check if `parse_options()` detects the options — run:
   ```python
   from parse_lsdyna_keywords import *
   doc = fitz.open("ls-dyna_manual_volume_i_r12.pdf")
   sections = get_keyword_sections(doc)
   s = next(x for x in sections if x['title'] == '*YOUR_KEYWORD')
   text = get_section_text(doc, s['start_page'], s['end_page'], max_pages=25)
   print(parse_options(text))
   ```
2. Check if `_parse_card_condition()` correctly identifies the card's option. Run:
   ```python
   print(_parse_card_condition('2b', text))
   ```
3. If the option block format is new, add it to `_parse_for_option_blocks()` or the Pattern 1 regex in `parse_options()`.

**Card condition returns `None` unexpectedly:**
The card summary text may use a different phrasing. Check the raw text around `Card Na` and add a new regex pattern in `_parse_card_condition()`.

**Option values not matching card conditions (e.g., "GENERATE" vs "LIST_GENERATE"):**
The `_card_matches()` function in `main()` uses suffix matching: it checks if `option_suffix.endswith(token)` for each non-empty token in `applies_to_option`. This handles shorthand names used in card condition text. If a new fuzzy case arises, extend `_card_matches()`.

---

## Re-running from Scratch

```bash
# From the dyna_rag directory:
python parse_lsdyna_keywords.py
```

The output directory `keyword_yaml/` is automatically wiped at the start of each run (`shutil.rmtree` + `os.makedirs`), so there are no stale files from previous runs.
