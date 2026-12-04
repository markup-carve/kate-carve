# Kate Carve

Kate Carve adds [Carve](https://markup-carve.github.io/carve/) 0.2 syntax highlighting for Kate, KWrite, KDevelop, and other editors built on KSyntaxHighlighting.

## Install

Install the syntax definition in your user directory, then restart the editor. It requires KSyntaxHighlighting 5.79 or later.

```bash
mkdir -p ~/.local/share/org.kde.syntax-highlighting/syntax
curl -fsSL -o ~/.local/share/org.kde.syntax-highlighting/syntax/carve.xml \
  https://raw.githubusercontent.com/markup-carve/kate-carve/main/carve.xml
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

## Documentation

- [Carve documentation](https://markup-carve.github.io/carve/)
- [Installation notes](docs/install.md)
- [Highlighting and limits](docs/highlighting.md)
- [Development and tests](docs/development.md)

## License

[MIT](LICENSE)
