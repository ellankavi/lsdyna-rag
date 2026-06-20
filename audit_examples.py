"""Audit YAML coverage for a sample of example LS-DYNA decks.

Picks N example files (deterministic seed), parses each, looks up the YAML
for every distinct keyword, and prints a coverage report plus a global tally
of unresolved keywords sorted by frequency.
"""

import os
import random
import sys
from collections import Counter

from parse_keyfile import parse_keyfile, find_yaml, SKIP_KEYWORDS

YAML_DIR = "keyword_yaml"
SEED = 42
N_FILES = 999  # all of them


def collect_examples(root="examples"):
    files = []
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if fn.lower().endswith((".k", ".key", ".dyn", ".inc")):
                files.append(os.path.join(dirpath, fn))
    return sorted(files)


# Keywords not present in any ingested volume — counted separately so genuine
# Vol I+II+III coverage is visible without these inflating the gap count.
# *IGA / *SECTION_IGA_* are not in any R12 volume; specific DUALCESE chemistry
# EOS variants (JWL, EOS_SET, VAN_DER_WAALS, etc.) also appear to be absent.
NOT_IN_CORPUS_PREFIXES = ("*IGA_",)
NOT_IN_CORPUS_INFIXES  = ("_IGA",)  # *SET_IGA_*, *SECTION_IGA_* etc.


def _not_in_corpus(kw: str) -> bool:
    return (any(kw.startswith(p) for p in NOT_IN_CORPUS_PREFIXES)
            or any(s in kw for s in NOT_IN_CORPUS_INFIXES))


def audit(files):
    unresolved_total = Counter()
    per_file = []

    for path in files:
        try:
            blocks = parse_keyfile(path)
        except Exception as e:
            print(f"  PARSE ERROR {path}: {e}")
            continue
        keywords = sorted({b.keyword for b in blocks if b.keyword not in SKIP_KEYWORDS})
        unresolved = []
        unresolved_nic = []   # not-in-corpus (IGA etc.)
        for kw in keywords:
            if find_yaml(kw, YAML_DIR) is None:
                if _not_in_corpus(kw):
                    unresolved_nic.append(kw)
                else:
                    unresolved.append(kw)
                    unresolved_total[kw] += 1
        per_file.append((path, len(keywords), unresolved, unresolved_nic))

    return per_file, unresolved_total


def main():
    all_files = collect_examples()
    random.seed(SEED)
    sample = random.sample(all_files, min(N_FILES, len(all_files)))

    per_file, unresolved_total = audit(sample)

    print(f"\n{'='*78}\nCOVERAGE REPORT — {len(sample)} files\n{'='*78}")
    fully_resolved = 0
    fully_resolved_corpus = 0
    for path, n_kw, unresolved, nic in per_file:
        if not unresolved and not nic:
            status = "OK "
        elif not unresolved and nic:
            status = f"OK* ({len(nic)} not-in-corpus)"
        else:
            status = f"GAP ({len(unresolved)})"
        print(f"  [{status}] {os.path.basename(path):60s} {n_kw} kw")
        if unresolved:
            for kw in unresolved:
                print(f"          - {kw}")
        if not unresolved:
            fully_resolved_corpus += 1
            if not nic:
                fully_resolved += 1

    print(f"\nFully resolved (all keywords in corpus): {fully_resolved}/{len(sample)}")
    print(f"Fully resolved (excl. not-in-corpus kws): {fully_resolved_corpus}/{len(sample)}")
    print(f"\nUnresolved keywords by frequency (excl. not-in-corpus):")
    for kw, cnt in unresolved_total.most_common():
        print(f"  ×{cnt:2d}  {kw}")


if __name__ == "__main__":
    main()
