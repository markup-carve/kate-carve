# Highlighting and limits

## What it highlights

- Frontmatter on line 1 and `---yaml`, `---toml` and `---json` metadata blocks
  below a blank line or an attribute line, with their own language inside
- Headings (`=` and `#`), the `***` break, divs and admonitions (`:::`)
- Block quotes, with lists, headings, tables and code fences inside them
- Lists: `-` and `*`, `1.` and `1)`, letters, roman numerals, the
  auto-numbering `. `, and all task states (`[ ]`, `[x]`, `[_]`, `[/]`, `[!]`,
  `[-]`, `[>]`, `[?]`)
- Description lists (`::` and `:`)
- Tables with `|=` header cells, alignment prefixes, cell attributes, the span
  marks `<` and `^`, row attributes, `+` continuation rows, and captions (`^`)
- Attribute lines; reference, footnote, abbreviation (`*[HTML]:`) and snippet
  (`{$name}:`) definitions
- Inline: `/emphasis/`, `*strong*`, `{_ _}`, `{~ ~}`, `{= =}`, `{^ ^}`, `{, ,}`,
  code and math spans with a glued `{=format}`, links, images,
  cross-references (`</#id>`), footnotes, mentions (`@user`), tags (`#tag`),
  symbols (`:name:`), inline and leaf extensions (`:name[...]`,
  `::name[...]`), includes (`{{ }}`), escapes, and the attribute block glued to
  a span
- Smart typography, in text and in admonition titles: dashes, `...`, `(tm)`,
  `+-`, `!=`, `<=`, `>=` and arrows
- Comments: `%%` lines, `{% %}` spans and `%%%` blocks
- Fenced code: the language after the opener is embedded for every entry of
  [carve-grammars' fence table](https://github.com/markup-carve/carve-grammars/tree/main/fence-languages)
  that KSyntaxHighlighting ships; any other fence stays plain code. An
  attribute block at the end of the opener (```` ```py "Title" {.numbered} ````)
  is colored as an attribute; one behind further words or a raw `=format` is
  not, since Carve does not apply it

Emphasis and strong pair the way Carve does, so `and/or`, `/usr/bin` and
`2*3*4` stay text.

## Limits

- Quotes and apostrophes that Carve turns into curly ones are not colored.
- Lines that continue a heading or caption are not colored as part of it.
- An inline span (emphasis, a braced form, a code span, a link) is colored only
  when it closes on the line where it opens. A span that wraps stays uncolored, which
  keeps a missing closer from coloring the rest of the file.
- On a single line of more than about 20,000 characters, spans behind an opener
  that never closes can stay uncolored. The search for a closer stops after a
  fixed number of steps, so that such a line does not block the editor.
- Inside a quote, lines are colored one at a time: a block opener on a lazy
  line of a quoted paragraph (`> text` then `> - x`) shows as a block, a
  description line (`: text` below `:: term`) is not marked, and quotes deeper
  than six levels count as six.
- A code fence inside a quote is plain code: its language is not embedded. An
  unclosed one lasts until the end of the quote or of its list item, and a line
  indented less than the opener ends it too. Behind more than 18 columns of
  quote and list markers a fence is not colored.
- A bare `[label]` is colored as a link. Carve makes it one only when a
  definition for the label exists, which a highlighter cannot see.
- An embedded language that ends in an open construct (an unclosed string, for
  example) can hide the closing fence, as it does in Kate's Markdown mode. An
  indented fence, as in a list item, is more exposed to this.
- An unclosed fence in a list item ends at the first line that is not indented
  past the item's marker, when it opens 2, 3, 4 or 6 columns right of that
  marker. At another distance, below a tab, or in an item indented more than 12
  columns, it ends at the first line without an indent.
- In an embedded `carve` fence, a metadata block inside a `:::` div is colored,
  although Carve reads it as text there.
- A metadata block right behind an unclosed fence in a list item is not colored.
- Blocks nested in footnotes and descriptions, comments and references that
  wrap, and captions of includes are not followed. A caption below a quote is
  recognized only after a quoted text line or code fence, and a caption inside a
  quote is not colored.
- An indented paragraph is read as part of a list item, so a list marker right
  below it shows as an item even outside a list.
- In a `php` fence in a list item, HTML after `?>` ends an unclosed fence only at
  the first line without an indent.
- A line in a code block that repeats the opener's backticks and words and ends
  in an attribute block shows that block as attributes. An attribute block
  behind a title or label that holds a `%` is not colored.
