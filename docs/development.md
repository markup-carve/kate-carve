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
of its language, and that the highlighter reports no errors.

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
