# Changelog

All notable changes to the Carve syntax definition for Kate are documented in
this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.2.3] - 2026-12-31

### Added

- Dashes, `...`, `(tm)`, `+-`, `!=`, `<=`, `>=` and arrows have a Typography
  format, in text and in admonition titles. Quotes and apostrophes stay plain
  (#42, #45).
- Every span that takes attributes has a colored attribute block, also in an
  admonition title and behind a table row. Attribute lines that set only a
  language or have spaces inside the braces are colored too (#42, #45).
- A leaf extension line such as `::youtube[id]{width=300}` is colored from its
  first colon to its attributes, and a link with a single-quoted title keeps
  the color of its destination (#42).
- Footnote labels with spaces and snippet definitions with a class are
  recognized (#38).

### Changed

- The highlighting is tested against Carve 0.2.4 and the fence languages of
  carve-grammars 0.2.10 (#46).

### Fixed

- A long line with many openers that never close no longer makes the editor
  stop responding (#45).
- An unclosed fence in a list item ends with the item, a comment block closes
  at a longer run of percent signs, and `---yaml` opens a metadata block only
  below a blank line or an attribute line. Each of them could color the rest of
  the document (#37).
- A fence language after one space is highlighted, `:::|` no longer opens a
  div, and a caption below a fence in a list item is recognized (#37).
- Emphasis, comments and links end at the separator of their table cell, and
  continuation rows show `=`, `<` and `^` as text (#38).
- The text of an image is plain, and a comment in an admonition title is
  colored as a comment (#45).
- **Carve: Nest List Item** and **Carve: Toggle Task** leave renumbered prose,
  link labels and lines inside code, comments and front matter alone (#35).
- After **Carve: Un-nest List Item**, the items that followed start a list of
  their own. Nest continues lists numbered with letters and roman numerals, and
  Toggle Task works on numbered items (#39).
- The list commands read a metadata opener inside a div as text (#41).
- The editing guide names Node.js 20.19, which Carve 0.2.4 needs (#36, #46).

## [0.2.2] - 2026-12-19

### Added

- The attribute block at the end of a fence opener is colored as an attribute,
  after a language word, a title or a label, as Carve 0.2.3 reads it (#23).

### Fixed

- A backtick in a fence's info string no longer opens a fence, and a code span
  pairs only with a closing run of the same length (#25).
- Strong and emphasis pair as Carve pairs them: after an escaped backslash
  pair, around code spans, links, autolinks and braced styles, never across a
  mark inside a word or past the closer of the span around them (#27).
- Nested strong and emphasis pair across complete links, footnotes, attribute
  blocks, revision spans and autolinks, so a mark inside one of them no longer
  ends the span around it (#33).

## [0.2.1] - 2026-12-12

### Added

- `carve.js`, a Kate command script: **Carve: Nest List Item** moves an item
  under the one above at that item's content column (`1. a` needs three spaces,
  `10. a` four), **Carve: Un-nest List Item** moves it back out, and
  **Carve: Toggle Task** switches `[ ]` and `[x]`. Without an item to move, the
  commands fall back to a plain indent, so they can be bound to `Tab` and
  `Shift+Tab` (#18).
- `carve-snippets.xml`, a Snippets plugin repository with the 38 snippets of
  the VS Code extension, headings in the Carve 0.2 `=` form.
- Setup notes for carve-lsp in Kate: lists that continue on Enter, the
  Nest/Un-nest code actions, and the path mapping Kate from Flathub needs for
  files outside `/home`.
- Releases attach `carve.js` and `carve-snippets.xml` next to `carve.xml` (#18, #21).

## [0.2.0] - 2026-12-05

### Added

- Carve 0.2 syntax highlighting for Kate, KWrite, KDevelop and every other
  editor built on KSyntaxHighlighting, for `*.crv` files (#3, #5, #7).
- Fenced code embeds the language named after the opener, for every language in
  carve-grammars' shared fence table that ships with KSyntaxHighlighting
  (#1).

### Fixed

- Highlight attributes on bare-dot ordered list items, inline styles in
  admonition titles, and accepted typed frontmatter openers (#11, #13).
- Highlight quote fence markers and quoted include paths containing closing braces (#14).
- Highlight nested fenced block quotes inside lists, quotes, and divs (#15).
