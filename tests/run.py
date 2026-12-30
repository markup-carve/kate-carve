#!/usr/bin/env python3
"""Run the Kate syntax tests against the carve.xml in this checkout.

Usage: tests/run.py [--update]

- Each tests/fixtures/*.crv must highlight exactly as its .ref records
  (format names only, so the color theme does not matter). --update rewrites them.
- Every fence word that embeds a language must close its fence again.
- Embedded code, frontmatter and metadata blocks must highlight exactly as the
  same text does in a file of that language.
- Every node Carve 0.2 parses must start where Kate starts the matching format,
  and Kate's marker formats may appear nowhere else. This needs the Carve CLI:
  CARVE_CLI=<path to @markup-carve/carve's dist/cli.js>.
- Every text wrapped in « » in tests/markers.txt must have a format.
- A long line of openers that never close must highlight in seconds.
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

    def html_lines(self, path, syntax, timeout=None):
        proc = subprocess.run(
            [self.bin, "-s", syntax, "-f", "html", str(path)],
            capture_output=True, text=True, encoding="utf-8", env=self.env, check=False, timeout=timeout,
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


# Carve node type -> the Kate format its first character must carry.
NODE_FORMATS = {
    "heading": "Heading Marker", "list_item": "List Marker", "block_quote": "Quote Marker",
    "definition_term": "Definition Marker", "definition_description": "Definition Marker",
    "thematic_break": "Thematic Break", "caption": "Caption Marker", "code_block": "Fence",
    "comment": "Comment", "admonition": "Div", "line_block": "Div",
    "frontmatter": "Frontmatter Marker", "link_reference_definition": "Reference",
    "footnote": "Footnote", "footnote_ref": "Footnote", "inline_footnote": "Footnote",
    "abbreviation_def": "Abbreviation", "snippet_definition": "Snippet",
    "emphasis": "Emphasis", "strong": "Strong", "underline": "Underline", "strike": "Strike",
    "highlight": "Highlight", "superscript": "Superscript", "subscript": "Subscript",
    "code": "Code", "raw_inline": "Code", "math": "Math", "link": "Link", "image": "Link",
    "span": "Link", "xref": "Cross Reference", "mention": "Mention", "tag": "Tag",
    "symbol": "Symbol", "inline_extension": "Extension", "leaf_extension": "Extension",
    "smart_punctuation": "Typography",
}
# Inline nodes Kate colors only when they close on their first line (docs/highlighting.md, Limits).
ONE_LINE = {"emphasis", "strong", "underline", "strike", "highlight", "superscript", "subscript",
            "code", "math", "link", "image", "span", "inline_footnote", "inline_extension"}
# Formats that only ever start one node, so Kate may not show them anywhere else
# (outside embedded languages, whose own format names can collide with these).
EXCLUSIVE = {"Heading Marker", "List Marker", "Definition Marker", "Thematic Break",
             "Caption Marker", "Mention", "Tag", "Symbol", "Abbreviation",
             "Snippet", "Cross Reference", "Typography"}


def known_formats():
    sys.path.insert(0, str(ROOT / "tools"))
    import generate
    return sorted((name for name, *_ in generate.STYLES), key=len, reverse=True)


def kate_runs(trace, source, names):
    """Per line: where each new format run starts, and every token's format."""
    out = trace.split("\n")
    runs, tokens_by_line, j = {}, {}, 0
    for i, src in enumerate(source):
        while j < len(out) and out[j] != src:
            j += 1
        j += 1
        nxt = source[i + 1] if i + 1 < len(source) else None
        tokens = {}
        while j < len(out) and out[j] != nxt:
            line, col = out[j], 0
            while col < len(line):
                if line[col] not in " |" and (col == 0 or line[col - 1] in " |"):
                    name = next((n for n in names if line.startswith(n, col)), None)
                    if name:
                        tokens[col] = name
                        col += len(name)
                        continue
                    tokens.setdefault(col, "?")
                col += 1
            j += 1
        # The trace counts UTF-16 units, Carve's AST code points.
        units = [0]
        for ch in src:
            units.append(units[-1] + (2 if ord(ch) > 0xFFFF else 1))
        tokens = {units.index(c) if c in units else c: name for c, name in tokens.items()}
        tokens_by_line[i + 1] = tokens
        previous = None
        for col in sorted(tokens):
            if tokens[col] != previous and tokens[col] != "Normal Text":
                runs[(i + 1, col + 1)] = tokens[col]
            previous = tokens[col]
    return runs, tokens_by_line


def covering(tokens_by_line, line, col):
    tokens = tokens_by_line.get(line, {})
    starts = [c for c in tokens if c <= col - 1]
    return tokens[max(starts)] if starts else None


def carve_nodes(cli, path):
    proc = subprocess.run(["node", cli, "ast", str(path)], capture_output=True, text=True,
                          encoding="utf-8", check=True)
    found, embedded = [], set()

    def walk(node):
        if isinstance(node, dict):
            wraps = node.get("type") in ONE_LINE and node.get("pos", {}).get("endLine") != node.get("pos", {}).get("startLine")
            # Quotes and apostrophes stay plain on purpose: coloring each one is noise.
            quote = node.get("type") == "smart_punctuation" and node["kind"].endswith(("_quote", "apostrophe"))
            if node.get("type") in NODE_FORMATS and "pos" in node and not wraps and not quote:
                found.append((node["pos"]["startLine"], node["pos"]["startColumn"], node["type"]))
            if node.get("type") in ("code_block", "frontmatter") and "pos" in node:
                embedded.update(range(node["pos"]["startLine"] + 1, node["pos"]["endLine"]))
            for key, value in node.items():
                if key != "pos":
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(proc.stdout))
    return found, embedded


def carve_mismatches(hl, cli, crv, names):
    """Where Kate's highlighting of one file disagrees with Carve's parse."""
    found = []
    source = crv.read_text(encoding="utf-8").split("\n")
    runs, tokens_by_line = kate_runs(hl.trace(crv), source, names)
    nodes, embedded = carve_nodes(cli, crv)
    starts = {(line, col) for line, col, _ in nodes}
    for line, col, kind in nodes:
        want = NODE_FORMATS[kind]
        if kind == "comment":
            text = source[line - 1]
            while col <= len(text) and text[col - 1] in " \t":
                col += 1
        got = covering(tokens_by_line, line, col)
        # A block's node starts on the attribute line above it, when it has one.
        if got not in (want, "Attribute"):
            found.append((line, col, f"Carve starts {kind}, Kate shows {got} instead of {want}"))
    for (line, col), name in sorted(runs.items()):
        on_attr_line = line > 1 and re.match(r"^[\s>-]*(\{[^{}]*\})+\s*$", source[line - 2]) \
            and any(start_line == line - 1 for start_line, _ in starts)
        if name in EXCLUSIVE and (line, col) not in starts and line not in embedded and not on_attr_line:
            found.append((line, col, f"Kate shows {name}, Carve parses no such node"))
    return found


def check_markers(hl):
    names = known_formats()
    failures = 0
    text = (ROOT / "tests/markers.txt").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        for i, block in enumerate(text.strip("\n").split("\n~~~\n")):
            doc = Path(tmp) / f"m{i}.crv"
            source = re.sub("[«»]", "", block).split("\n")
            doc.write_text("\n".join(source) + "\n", encoding="utf-8")
            _, tokens = kate_runs(hl.trace(doc), source, names)
            for n, line in enumerate(block.split("\n"), 1):
                shift = 0
                for m in re.finditer("«([^»]*)»", line):
                    start = m.start() - shift
                    shift += 2
                    got = {covering(tokens, n, start + k + 1) for k, ch in enumerate(m[1]) if ch != " "}
                    if got & {None, "?", "Normal Text"}:
                        failures += 1
                        print(f"FAIL marker {m[1]!r} in {source[n - 1]!r} has no format")
    if not failures:
        print("ok   every listed marker has a format")
    return failures


# Each took more than 20 seconds when every opener searched the rest of the line anew.
LONG_LINES = ("*a*{" * 1600, "{-a -- " * 1600, "{=a [b " * 1600, "*a `b ``c " * 1600, "| " + "{*a " * 1600,
              '::: note "' + "{=a {% x " * 800 + '"')


def check_long_lines(hl):
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, text in enumerate(LONG_LINES):
            doc = Path(tmp) / f"long{i}.crv"
            doc.write_text(text + "\n", encoding="utf-8")
            try:
                hl.html_lines(doc, "Carve", timeout=20)
            except subprocess.TimeoutExpired:
                failures += 1
                print(f"FAIL a line of {len(text)} characters, {text[:24]!r}..., takes more than 20 seconds")
    if not failures:
        print("ok   long lines of unclosed openers highlight in time")
    return failures


def check_against_carve(hl):
    cli = os.environ.get("CARVE_CLI")
    if not cli:
        print("SKIP checks against Carve's parse: set CARVE_CLI")
        return 0
    names = known_formats()
    failures = 0
    for crv in sorted(FIXTURES.glob("*.crv")):
        for line, col, message in carve_mismatches(hl, cli, crv, names):
            failures += 1
            print(f"FAIL {crv.name}:{line}:{col}: {message}")
    if not failures:
        print("ok   highlighting matches Carve's parse")
    return failures


def main():
    hl = Highlighter()
    failures = check_fixtures(hl, "--update" in sys.argv[1:])
    failures += check_fence_closing(hl)
    failures += check_embeds(hl)
    failures += check_markers(hl)
    failures += check_long_lines(hl)
    failures += check_against_carve(hl)
    for err in hl.errors:
        print(f"FAIL stderr: {err}")
    failures += len(hl.errors)
    shutil.rmtree(hl.home, ignore_errors=True)
    if failures:
        sys.exit(f"{failures} failure(s)")


if __name__ == "__main__":
    main()
