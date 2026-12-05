#!/usr/bin/env python3
"""Every snippet in snippets/carve-snippets.xml, with its fields filled by their
default text, must pass `carve lint`: hints are allowed, and the three fragment
snippets in EXPECTED may report the one warning their missing context causes.

Needs CARVE_CLI=<path to @markup-carve/carve's dist/cli.js>; skips without it.
"""
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNIPPETS = ROOT / "snippets" / "carve-snippets.xml"


def expand(fillin: str) -> str:
    # Kate shows a bare field's name, or the value of its `name="default"` expression;
    # ${cursor} only marks the caret.
    text = fillin.replace("${cursor}", "")
    return re.sub(r"[$][{](\w+)(?:=(\"[^}]*\"))?[}]",
                  lambda m: json.loads(m.group(2)) if m.group(2) else m.group(1), text)


# Fragments that only make sense next to text the writer adds.
EXPECTED = {
    "reflink": "unresolved-reference-link",
    "linkdef": "unused-link-reference-definition",
    "attr": "unattached-block-attribute",
}


def main() -> int:
    root = ET.parse(SNIPPETS).getroot()
    if root.tag != "snippets" or root.get("filetypes") != "Carve":
        print(f"{SNIPPETS}: root must be <snippets filetypes=\"Carve\">")
        return 1
    items = root.findall("item")
    matches = [item.findtext("match") for item in items]
    duplicates = sorted({m for m in matches if matches.count(m) > 1})
    if duplicates:
        print(f"duplicate snippet names: {', '.join(duplicates)}")
        return 1
    cli = os.environ.get("CARVE_CLI")
    if not cli:
        print(f"{len(items)} snippets well-formed; SKIP lint: set CARVE_CLI")
        return 0
    failures = 0
    for item in items:
        source = expand(item.findtext("fillin") or "")
        if not source.endswith("\n"):
            source += "\n"
        result = subprocess.run(["node", cli, "lint", "-"], input=source, capture_output=True, text=True)
        findings = [line for line in result.stdout.splitlines() if " hint " not in line]
        expected = EXPECTED.get(item.findtext("match"))
        if expected and len(findings) == 1 and f" {expected} " in findings[0]:
            findings = []
        if findings or result.stderr.strip() or (result.returncode != 0 and not result.stdout.strip()):
            failures += 1
            print(f"FAIL {item.findtext('match')}:\n{source}{result.stdout}{result.stderr}")
    print(f"{len(items) - failures}/{len(items)} snippets lint clean")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
