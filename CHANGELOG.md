# Changelog

All notable changes to the Carve syntax definition for Kate are documented in
this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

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
