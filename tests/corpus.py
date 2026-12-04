#!/usr/bin/env python3
"""Compare Kate's highlighting with Carve's parse over a directory of .crv files.

Usage: CARVE_CLI=<dist/cli.js> tests/corpus.py <dir>

Prints the mismatches grouped by kind, a few examples each. Unlike tests/run.py
it does not fail: a corpus such as the spec's examples holds cases the README
lists as limits.
"""
import collections
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run  # noqa: E402

corpus = Path(sys.argv[1])
cli = os.environ["CARVE_CLI"]
hl = run.Highlighter()
names = run.known_formats()
stats = collections.Counter()
examples = collections.defaultdict(list)


def check(crv):
    try:
        return [(crv.name, l, c, m) for l, c, m in run.carve_mismatches(hl, cli, crv, names)]
    except Exception as e:  # noqa: BLE001
        return [(crv.name, 0, 0, f"error {str(e)[:60]}")]


files = sorted(corpus.glob("*.crv"))
with ThreadPoolExecutor(8) as pool:
    for res in pool.map(check, files):
        for name, line, col, message in res:
            key = re.sub(r"Carve starts (\S+), Kate shows (\S+(?: \S+)?) instead of .*", r"missing \1 -> \2", message)
            stats[key] += 1
            if len(examples[key]) < 4:
                examples[key].append(f"{name}:{line}:{col}")
print(f"files: {len(files)}, mismatches: {sum(stats.values())}, stderr errors: {len(hl.errors)}")
for key, count in stats.most_common():
    print(f"{count:5d}  {key}   e.g. {', '.join(examples[key])}")
