# Kate Carve

[![CI](https://img.shields.io/github/actions/workflow/status/markup-carve/kate-carve/ci.yml?branch=main&label=CI)](https://github.com/markup-carve/kate-carve/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/markup-carve/kate-carve)](https://github.com/markup-carve/kate-carve/releases/latest)
[![License](https://img.shields.io/github/license/markup-carve/kate-carve)](LICENSE)

Kate Carve adds [Carve](https://markup-carve.github.io/carve/) 0.2 syntax highlighting for Kate, KWrite, KDevelop, and other editors built on KSyntaxHighlighting.

## Install

Download `carve.xml` from the latest release into your user directory, then restart the editor. It requires KSyntaxHighlighting 5.79 or later.

```bash
curl -fsSL --create-dirs -o ~/.local/share/org.kde.syntax-highlighting/syntax/carve.xml \
  https://github.com/markup-carve/kate-carve/releases/latest/download/carve.xml
```

See [installation notes](docs/install.md) for Flatpak, Windows, and checkout installs.

## Usage

Open a `.crv` file in Kate. For example:

```carve
= Tasks

Write with /emphasis/ and *strong text*.

- [ ] Draft
- [x] Review
```

Kate selects Carve highlighting for `.crv` files. For other files, choose **Tools > Highlighting > Markup > Carve**.

## Editing

Three optional extras help with editing: lists that continue on Enter through
[carve-lsp](https://github.com/markup-carve/carve-lsp), commands that nest and un-nest list items at the right
column, and 38 snippets. See [Editing Carve in Kate](docs/editing.md).

## Documentation

- [Carve documentation](https://markup-carve.github.io/carve/)
- [Installation notes](docs/install.md)
- [Editing: language server, list commands, snippets](docs/editing.md)
- [Highlighting and limits](docs/highlighting.md)
- [Development and tests](docs/development.md)
