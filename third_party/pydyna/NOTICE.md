# Vendored third-party source: Ansys pydyna

Files in this directory are copied unmodified from the Ansys pydyna project and
are used as the authoritative LS-DYNA keyword knowledge base for dyna_rag.

- Upstream: https://github.com/ansys/pydyna
- Pinned commit: 591617659061978cefd3ee3faeec3d1ea9c62591
- Commit date: 2026-07-01 (latest main at time of vendoring, 2026-07-02)
- License: MIT (Copyright (c) 2023 - 2026 Synopsys, Inc. and ANSYS, Inc.) — see LICENSE

## Vendored files (from codegen/)
- kwd.json            — fully-expanded keyword+option definitions (authoritative KB base)
- manifest.json       — option-wildcard rules
- additional-cards.json — shared TITLE/ID card definitions
- codegen_README.md   — upstream codegen/README.md (context for the above)

## Refresh procedure
1. cd into a pydyna clone, git pull latest main.
2. Copy codegen/{kwd,manifest,additional-cards}.json + LICENSE here.
3. Update the pinned commit hash above.
4. Re-run build_kb_from_pydyna.py to regenerate keyword_yaml2/.
