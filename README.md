# Carve for Kate

Syntax highlighting for the [Carve](https://github.com/markup-carve/carve)
markup language (`.crv`, `.carve`) in Kate, KWrite, KDevelop and any other
editor built on [KSyntaxHighlighting](https://invent.kde.org/frameworks/syntax-highlighting).
It reads Carve 0.2.

## Install

Copy `carve.xml` into your user syntax directory and restart the editor:

```bash
mkdir -p ~/.local/share/org.kde.syntax-highlighting/syntax
curl -fsSL -o ~/.local/share/org.kde.syntax-highlighting/syntax/carve.xml \
  https://raw.githubusercontent.com/markup-carve/kate-carve/main/carve.xml
```

Kate installed from Flathub does not read `~/.local/share`. Put the file in
`~/.var/app/org.kde.kate/data/org.kde.syntax-highlighting/syntax/` instead.

On Windows the directory is `%USERPROFILE%\AppData\Local\org.kde.syntax-highlighting\syntax`.

To track a checkout instead, symlink the file:

```bash
ln -sfn "$PWD/carve.xml" ~/.local/share/org.kde.syntax-highlighting/syntax/carve.xml
```

Kate picks the syntax by file extension. Any other file can be switched by hand
in **Tools > Highlighting > Markup > Carve**.

## What it highlights

- Frontmatter on line 1 and `---yaml`, `---toml` and `---json` metadata blocks,
  with their own language inside
- Headings (`=` and `#`), the `***` break, divs and admonitions (`:::`)
- Block quotes, with lists, headings and tables inside them
- Lists: `-` and `*`, `1.` and `1)`, letters, roman numerals, the
  auto-numbering `. `, and all task states (`[ ]`, `[x]`, `[_]`, `[/]`, `[!]`,
  `[-]`, `[>]`, `[?]`)
- Description lists (`::` and `:`)
- Tables with `|=` header cells, alignment prefixes, cell attributes, the span
  marks `<` and `^`, `+` continuation rows, and captions (`^`)
- Attribute lines; reference, footnote, abbreviation (`*[HTML]:`) and snippet
  (`{$name}:`) definitions
- Inline: `/emphasis/`, `*strong*`, `{_ _}`, `{~ ~}`, `{= =}`, `{^ ^}`, `{, ,}`,
  code and math spans with a glued `{=format}` or attribute block, links,
  images, cross-references (`</#id>`), footnotes, mentions (`@user`), tags
  (`#tag`), symbols (`:name:`), inline extensions (`:name[...]`), includes
  (`{{ }}`), escapes
- Comments: `%%` lines, `{% %}` spans and `%%%` blocks
- Fenced code: the language after the opener is embedded for every entry of
  [carve-grammars' fence table](https://github.com/markup-carve/carve-grammars/tree/main/fence-languages)
  that KSyntaxHighlighting ships; any other fence stays plain code

Emphasis and strong pair the way Carve does, so `and/or`, `/usr/bin` and
`2*3*4` stay text.

## Limits

- Lines that continue a heading or caption are not colored as part of it.
- An inline span (emphasis, a braced form, a link) is colored only when it
  closes on the line where it opens. A span that wraps stays uncolored, which
  keeps a missing closer from coloring the rest of the file.
- Inside a quote, lines are colored one at a time: a block opener on a lazy
  line of a quoted paragraph (`> text` then `> - x`) shows as a block, a
  description line (`: text` below `:: term`) is not marked, and quotes deeper
  than six levels count as six.
- A bare `[label]` is colored as a link. Carve makes it one only when a
  definition for the label exists, which a highlighter cannot see.
- An embedded language that ends in an open construct (an unclosed string, for
  example) can hide the closing fence, as it does in Kate's Markdown mode.

## Development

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

`tools/check-fence-languages-drift.sh` checks the vendored fence table against
carve-grammars.

## License

MIT
