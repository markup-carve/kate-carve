#!/usr/bin/env python3
"""Run the Kate syntax tests against the carve.xml in this checkout.

Usage: tests/run.py [--update]

- Each tests/fixtures/*.crv must highlight exactly as its .ref records
  (format names only, so the color theme does not matter). --update rewrites them.
- Every fence word that embeds a language must close its fence again.
- The highlighter must print nothing to stderr (it warns there on bad contexts).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests/fixtures"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def find_highlighter():
    for name in ("ksyntaxhighlighter6", "kate-syntax-highlighter", "ksyntaxhighlighter5"):
        path = shutil.which(name)
        if path:
            return path
    sys.exit("no KSyntaxHighlighting CLI found (ksyntaxhighlighter6 or kate-syntax-highlighter)")


class Highlighter:
    def __init__(self):
        self.bin = find_highlighter()
        # A private XDG_DATA_HOME so the run sees this checkout, not an installed copy.
        self.home = tempfile.mkdtemp(prefix="kate-carve-")
        syntax = Path(self.home) / "org.kde.syntax-highlighting/syntax"
        syntax.mkdir(parents=True)
        (syntax / "carve.xml").symlink_to(ROOT / "carve.xml")
        self.env = dict(os.environ, XDG_DATA_HOME=self.home)
        self.errors = []

    def trace(self, path):
        proc = subprocess.run(
            [self.bin, "-s", "Carve", "-f", "ansi", "--syntax-trace=format", "-b", str(path)],
            capture_output=True, text=True, encoding="utf-8", env=self.env, check=False,
        )
        if proc.returncode != 0 or proc.stderr.strip():
            self.errors.append(f"{path.name}: exit {proc.returncode}: {proc.stderr.strip()}")
        return ANSI.sub("", proc.stdout).rstrip() + "\n"


def check_fixtures(hl, update):
    failures = 0
    for crv in sorted(FIXTURES.glob("*.crv")):
        ref = crv.with_suffix(".ref")
        got = hl.trace(crv)
        if update:
            ref.write_text(got, encoding="utf-8")
            print(f"updated {ref.relative_to(ROOT)}")
        elif not ref.exists() or ref.read_text(encoding="utf-8") != got:
            failures += 1
            print(f"FAIL {crv.name}: output differs from {ref.name} (run tests/run.py --update and review the diff)")
        else:
            print(f"ok   {crv.name}")
    return failures


def check_fence_closing(hl):
    table = json.loads((ROOT / "tools/fence-languages.json").read_text(encoding="utf-8"))
    contexts = json.loads((ROOT / "tools/kate-contexts.json").read_text(encoding="utf-8"))["contexts"]
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for row in table["languages"]:
            if contexts.get(row["language"]) is None:
                continue
            word = row["words"][0]
            doc = Path(tmp) / f"fence-{row['language']}.crv"
            doc.write_text(f"```{word}\nx = 1\n```\n\n= After\n", encoding="utf-8")
            lines = hl.trace(doc).split("\n")
            at = next((i for i, l in enumerate(lines) if l.startswith("= After")), None)
            if at is None or "Heading Marker" not in "\n".join(lines[at + 1:at + 4]):
                failures += 1
                print(f"FAIL fence `{word}` ({row['language']}) does not close")
    if not failures:
        print("ok   every embedded fence closes")
    return failures


def main():
    hl = Highlighter()
    failures = check_fixtures(hl, "--update" in sys.argv[1:])
    failures += check_fence_closing(hl)
    for err in hl.errors:
        print(f"FAIL stderr: {err}")
    failures += len(hl.errors)
    shutil.rmtree(hl.home, ignore_errors=True)
    if failures:
        sys.exit(f"{failures} failure(s)")


if __name__ == "__main__":
    main()
