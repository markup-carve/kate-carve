#!/usr/bin/env python3
"""Run the Kate syntax tests against the carve.xml in this checkout.

Usage: tests/run.py [--update]

- Each tests/fixtures/*.crv must highlight exactly as its .ref records
  (format names only, so the color theme does not matter). --update rewrites them.
- Every fence word that embeds a language must close its fence again.
- Embedded code, frontmatter and metadata blocks must highlight exactly as the
  same text does in a file of that language.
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

    def html_lines(self, path, syntax):
        proc = subprocess.run(
            [self.bin, "-s", syntax, "-f", "html", str(path)],
            capture_output=True, text=True, encoding="utf-8", env=self.env, check=False,
        )
        if proc.returncode != 0 or proc.stderr.strip():
            self.errors.append(f"{path.name} ({syntax}): exit {proc.returncode}: {proc.stderr.strip()}")
        body = proc.stdout.split("<pre>\n", 1)[-1].split("</pre>", 1)[0]
        return body.split("\n")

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


# A sample per language where a generic line would miss its typical forms.
SAMPLES = {
    "javascript": 'const a = { b: "x" }; // c\nfunction f(n) { return n * 2 }',
    "typescript": 'let a: number = 1; // c\ninterface I { x: string }',
    "json": '{"a": [1, true, null], "b": "x"}',
    "yaml": 'title: Carve\ntags: [a, b]\nnested:\n  key: "v" # c',
    "toml": '[table]\nkey = "v" # c\nn = 1',
    "html": '<p class="x">t <b>b</b></p>\n<!-- c -->',
    "xml": '<a x="1"><b/></a>',
    "css": 'a.b { color: red; } /* c */',
    "scss": '$x: 1px;\n.a { .b { margin: $x; } }',
    "php": '$a = ["k" => 1]; // c\nfunction f(int $n): int { return $n; }',
    "python": 'def f(a: int) -> str:\n    return "x"  # c',
    "ruby": 'def f(a)\n  "x#{a}" # c\nend',
    "rust": 'fn main() { let a: u8 = 1; } // c',
    "go": 'func f(a int) string { return "x" } // c',
    "shellscript": 'echo "x $HOME" # c\nif [ -f a ]; then ls; fi',
    "sql": 'SELECT a, b FROM t WHERE c = 1; -- c',
    "markdown": '# H\n*e* and `code`\n- item',
    "diff": '--- a\n+++ b\n@@ -1 +1 @@\n-old\n+new',
    "dockerfile": 'FROM alpine:3\nRUN echo x',
    "makefile": 'all: dep\n\techo $(X)',
    "ini": '[s]\nkey = v ; c',
    "csv": 'a,b\n1,"x,y"',
}
GENERIC = 'x = 1 # c\ny = "s"'
# A fence holds bare code; a file of the language needs its opener first.
FILE_PREFIX = {"PHP/PHP": "<?php\n"}


def syntax_name(context):
    return context.split("##", 1)[1]


def check_embeds(hl):
    table = json.loads((ROOT / "tools/fence-languages.json").read_text(encoding="utf-8"))
    contexts = json.loads((ROOT / "tools/kate-contexts.json").read_text(encoding="utf-8"))["contexts"]
    cases = []
    seen = set()
    for row in table["languages"]:
        ctx = contexts.get(row["language"])
        if ctx in (None, "self") or row["language"] in seen:
            continue
        seen.add(row["language"])
        sample = SAMPLES.get(row["language"], GENERIC)
        cases.append((f"fence {row['words'][0]}", f"```{row['words'][0]}\n{sample}\n```\n", syntax_name(ctx), sample))
    for word, syntax, sample in (("yaml", "YAML", SAMPLES["yaml"]), ("toml", "TOML", SAMPLES["toml"]),
                                 ("json", "JSON", SAMPLES["json"])):
        cases.append((f"metadata ---{word}", f"Text.\n\n---{word}\n{sample}\n---\n", syntax, sample))
    cases.append(("frontmatter", f"---\n{SAMPLES['yaml']}\n---\n", "YAML", SAMPLES["yaml"]))

    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (label, doc, syntax, sample) in enumerate(cases):
            n = sample.count("\n") + 1
            embedded = Path(tmp) / f"e{i}.crv"
            embedded.write_text(doc, encoding="utf-8")
            alone = Path(tmp) / f"a{i}.txt"
            prefix = FILE_PREFIX.get(syntax, "")
            alone.write_text(prefix + sample + "\n", encoding="utf-8")
            got = hl.html_lines(embedded, "Carve")
            start = next(j for j, l in enumerate(got) if l and ("```" in l or "---" in l)) + 1
            if label.startswith("metadata"):
                start = next(j for j, l in enumerate(got) if "---" in l) + 1
            skip = prefix.count("\n")
            if got[start:start + n] != hl.html_lines(alone, syntax)[skip:skip + n]:
                failures += 1
                print(f"FAIL {label}: highlights differently than a {syntax} file")
    if not failures:
        print(f"ok   {len(cases)} embedded languages highlight as in their own files")
    return failures


def main():
    hl = Highlighter()
    failures = check_fixtures(hl, "--update" in sys.argv[1:])
    failures += check_fence_closing(hl)
    failures += check_embeds(hl)
    for err in hl.errors:
        print(f"FAIL stderr: {err}")
    failures += len(hl.errors)
    shutil.rmtree(hl.home, ignore_errors=True)
    if failures:
        sys.exit(f"{failures} failure(s)")


if __name__ == "__main__":
    main()
