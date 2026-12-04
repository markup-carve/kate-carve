#!/usr/bin/env python3
"""Validate the version and changelog coverage before a Kate syntax release."""

import fnmatch
import re
import subprocess
import sys
from pathlib import Path


def fail(message):
    sys.exit(f"::error::{message}")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", sys.argv[1]):
        fail("Pass a bare SemVer version such as 0.2.0.")
    version = sys.argv[1]
    if git("tag", "--list", version):
        fail(f"Tag {version} already exists; tags must never move.")
    text = Path("CHANGELOG.md").read_text(encoding="utf-8")
    tags = git("tag", "--list")
    section = re.search(
        r"^## \[(?!Unreleased\])([^]\n]+)\]([^\n]*)\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if not section or section.group(1) != version:
        fail(f"The newest version section of CHANGELOG.md must be [{version}].")
    if not re.fullmatch(r" - \d{4}-\d{2}-\d{2}", section.group(2).rstrip()):
        fail(f"The [{version}] heading needs a date, for example: ## [{version}] - 2026-12-05")
    if not re.search(r"^\s*-\s+\S", section.group(3), re.M):
        fail(f"The [{version}] changelog section has no entries.")
    unreleased = re.search(r"^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if unreleased and re.search(r"^\s*-\s+\S", unreleased.group(1), re.M):
        fail(f"[Unreleased] still has entries; move them to [{version}].")
    exemptions = [line.strip() for line in Path(".changelog-exempt").read_text().splitlines()
                  if line.strip() and not line.startswith("#")]
    if not tags:
        changed = git("ls-files").splitlines()
    else:
        prior = git("describe", "--tags", "--abbrev=0")
        changed = git("diff", "--name-only", f"{prior}..HEAD").splitlines()
    substantive = [p for p in changed if not any(fnmatch.fnmatch(p, pat) for pat in exemptions)]
    if tags and substantive and not git("diff", "--name-only", f"{prior}..HEAD", "--", "CHANGELOG.md"):
        fail("Release files changed since the previous tag, but CHANGELOG.md did not. Add an entry or exempt the non-user-facing paths.")
    print(f"ok: {version}, {len(substantive)} release files")


if __name__ == "__main__":
    main()
