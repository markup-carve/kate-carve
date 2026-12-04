# Installation notes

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
