# Changelog

All notable changes to the Carve syntax definition for Kate are documented in
this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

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
