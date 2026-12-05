# Installation notes

Download `carve.xml` from the latest release into your user syntax directory and restart the editor:

```bash
curl -fsSL --create-dirs -o ~/.local/share/org.kde.syntax-highlighting/syntax/carve.xml \
  https://github.com/markup-carve/kate-carve/releases/latest/download/carve.xml
```

Kate installed from Flathub does not read `~/.local/share`. Put the file in its own data directory instead:

```bash
curl -fsSL --create-dirs -o ~/.var/app/org.kde.kate/data/org.kde.syntax-highlighting/syntax/carve.xml \
  https://github.com/markup-carve/kate-carve/releases/latest/download/carve.xml
```

On Windows, download https://github.com/markup-carve/kate-carve/releases/latest/download/carve.xml and save it in
`%USERPROFILE%\AppData\Local\org.kde.syntax-highlighting\syntax`.

To use the file from a checkout instead of a release, symlink it:

```bash
ln -sfn "$PWD/carve.xml" ~/.local/share/org.kde.syntax-highlighting/syntax/carve.xml
```

For lists that continue on Enter, list commands and snippets, see
[Editing Carve in Kate](editing.md).

Kate picks the syntax by file extension. Any other file can be switched by hand
in **Tools > Highlighting > Markup > Carve**.
