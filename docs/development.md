# Development and tests

`carve.xml` is generated. Edit `tools/generate.py`, `tools/kate-contexts.json`
or the vendored `tools/fence-languages.json`, then run:

```bash
python3 tools/generate.py
python3 tests/run.py
```

The tests need `ksyntaxhighlighter6` (Arch: `syntax-highlighting`). They check
the fixtures under `tests/fixtures` against their `.ref` traces, that every
embedded fence closes again, that embedded code highlights as it does in a file
of its language, that long lines highlight in time, and that the highlighter
reports no errors.

With `CARVE_CLI` set to the `dist/cli.js` of `@markup-carve/carve`, they also
compare every fixture with Carve's own parse: each node must start where Kate
starts the matching format, and Kate's markers may not appear anywhere else.
CI always runs this against the pinned Carve release.

After an intended change, `python3 tests/run.py --update` rewrites the `.ref`
files; review that diff before committing.

`tests/corpus.py <dir>` runs the same comparison over any directory of `.crv`
files and groups what differs, without failing. The examples in the Carve spec
are a good corpus.

`tools/check-fence-languages-drift.sh` checks the vendored fence table against
carve-grammars.

`node --test tests/commands/test-carve-js.mjs` runs `commands/carve.js` against
a stand-in for Kate's `document` and `view` objects. Only call what Kate's
script API offers: `view` has no `insertText`, for example. `tests/snippets.py`
lints every snippet, fields filled with their defaults, through `carve lint`
when `CARVE_CLI` is set.

## Release

The release tag is a bare SemVer version such as `0.2.0`; it has no `v` prefix.
The GitHub release carries the generated `carve.xml` file plus
`commands/carve.js` and `snippets/carve-snippets.xml`. `docs/install.md` asks
users to download only `carve.xml`; `docs/editing.md` covers the other two. The published Carve 0.2 grammar is used
for the vendored fence-language table, while `tests/run.py` compares Kate's
highlighting with the released Carve parser.

Before dispatching a release, review the entries in `CHANGELOG.md` and prepare a
**draft** GitHub release for the version, targeting `main`, with approved notes.
Each release needs its own dated version heading in `CHANGELOG.md`, with nothing
left under `[Unreleased]`. Keep `.changelog-exempt` limited to files whose changes
have no user-visible effect. Run `python3 tools/release-check.py 0.2.0` and the
build and test commands above.

Dispatch `.github/workflows/release.yml` on `main` with the bare version. Its
version and draft checks and full build must pass before the `tag` job waits for
the `release-approval` environment reviewer. After approval, it checks that
`main` has not moved, creates the tag, attaches the tested `carve.xml`, and
publishes the prepared draft. If the approval environment has no required
reviewer, the tag job fails. Do not push tags manually; `tag.yml` marks such
tag pushes as failures.
