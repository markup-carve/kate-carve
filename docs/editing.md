# Editing Carve in Kate

`carve.xml` only highlights. Three optional pieces make Kate edit Carve lists
and blocks:

- [carve-lsp](https://github.com/markup-carve/carve-lsp) continues lists,
  quotes, tables and colon fences when you press Enter, and offers
  **Nest list item** / **Un-nest list item** as code actions.
- `carve.js` adds Kate commands that nest, un-nest and check list items
  without the language server.
- `carve-snippets.xml` is a Snippets plugin repository with 38 Carve snippets.

All paths below are for Kate from a distribution package. Kate from Flathub
reads its files from `~/.var/app/org.kde.kate/` instead: replace
`~/.local/share` with `~/.var/app/org.kde.kate/data` and `~/.config` with
`~/.var/app/org.kde.kate/config`.

## Language server

Install the server (Node.js 20.19 or later):

```bash
npm install -g @markup-carve/carve-lsp
```

Open **Settings > Configure Kate > LSP Client > User Server Settings** and add:

```json
{
  "servers": {
    "carve": {
      "command": ["carve-lsp", "--stdio"],
      "highlightingModeRegex": "^Carve$"
    }
  }
}
```

### Kate from Flathub

The Flathub build starts the server on the host, but not through your login
shell, and it passes file paths to the server only for files under `/home`.
A file anywhere else (`/media`, `/mnt`, `/srv`) reaches the server with an
empty URI, so code actions and multi-file features fail there. Map the whole
file system through and give absolute paths if `carve-lsp` lives under a
version manager such as nvm:

```json
{
  "servers": {
    "carve": {
      "command": ["/path/to/node", "/path/to/carve-lsp/dist/server.js", "--stdio"],
      "highlightingModeRegex": "^Carve$",
      "exec": { "hostname": "host", "prefix": ["env"], "pathMappings": [["/", "/"]] }
    }
  }
}
```

The `exec` prefix runs the command through `env` on the host; `pathMappings`
tells Kate that paths mean the same inside and outside the sandbox.

### Lists that continue on Enter

1. In **LSP Client > Client Settings**, turn on **Format on typing**.
2. In **Open/Save > Modes & Filetypes**, select **Markup/Carve** and set
   **Indentation mode** to **None**.

Kate asks the server for an on-type edit only when the cursor is at column 0
after Enter. Any other indentation mode moves the cursor first, so nothing
happens.

Then Enter behaves like this (`|` is the cursor):

| Before Enter | After Enter |
|---|---|
| `- item|` | `- item`<br>`- |` |
| `3. item|` | `3. item`<br>`4. |` |
| `- [x] done|` | `- [x] done`<br>`- [ ] |` |
| `> quote|` | `> quote`<br>`> |` |
| `- |` (empty item) | the marker is removed and the list ends |

The server also continues table rows and description items, closes a typed
`:::` fence, and keeps a nested item's body under its text.

### Nesting with the server

Place the cursor on a list item and press `Alt+Return` (**LSP Client > Code
Action**). **Nest list item** moves the item under the one above
it, at that item's content column. **Un-nest list item** moves it out to its
parent's level. The server checks each move against the Carve parser, so it
also works inside quotes, divs and footnotes. These actions need a carve-lsp
release newer than 0.2.0.

## List commands

Carve nests an item only when its marker reaches the content column of the
item above: `1. a` needs three spaces before `- b`, `10. a` needs four. Kate's
own indent adds a fixed width, which breaks ordered lists. `carve.js` adds
three commands that measure the item above instead:

| Command | Does |
|---|---|
| **Carve: Nest List Item** | Moves the item under the one above it, at that item's content column, with its body and children. A number restarts at `1.` (a letter or numeral at `a.` or `i.`) or takes the next one in an existing child list. |
| **Carve: Un-nest List Item** | Moves the item out to its parent's level. A number follows the parent's. Items that followed it become its children, numbered from the start. |
| **Carve: Toggle Task** | Switches `[ ]` and `[x]` on bulleted and numbered tasks. |

Install the file and restart Kate:

```bash
curl -fsSL --create-dirs -o ~/.local/share/katepart5/script/commands/carve.js \
  https://github.com/markup-carve/kate-carve/releases/latest/download/carve.js
```

The commands appear under **Tools > Scripts > Carve** and in the command bar
(`Ctrl+Alt+I`). They have no shortcut by default; assign one in
**Settings > Configure Keyboard Shortcuts** (search for "Carve").

You can bind **Nest** to `Tab` and **Un-nest** to `Shift+Tab`. Where there is
no item to nest under, the commands fall back to a plain indent: with a
selection they indent the selected lines, otherwise Nest inserts spaces up to
the next indent stop and Un-nest removes one level from the line. `Tab` still
moves between snippet fields. The shortcut applies in every file type, so other
files get the same fallback indent.

The commands read only the plain text: they leave tab-indented items and items
inside `>` quotes alone (the code actions above handle those). Inside a code or
comment block and in front matter, Nest and Un-nest only indent, and Toggle Task
does nothing.

## Snippets

Enable the **Snippets** plugin in **Settings > Configure Kate > Plugins**, then
install the repository:

```bash
curl -fsSL --create-dirs -o ~/.local/share/ktexteditor_snippets/data/carve-snippets.xml \
  https://github.com/markup-carve/kate-carve/releases/latest/download/carve-snippets.xml
```

Restart Kate, open the **Snippets** tool view and tick the **Carve**
repository. In a Carve file, type a snippet name such as `table`, `task` or
`div` and pick it from the completion list. `Tab` moves to the next field. The
snippets match the ones in the VS Code extension.

| Name | Inserts |
|---|---|
| `h1` `h2` `h3` | `= Heading`, `== Heading`, `=== Heading` |
| `bold` `italic` `bolditalic` | `*text*`, `/text/`, `*/text/*` |
| `underline` `strike` `highlight` `insert` `delete` `sup` `sub` | `{_ _}`, `{~ ~}`, `{= =}`, `{+ +}`, `{- -}`, `{^ ^}`, `{, ,}` |
| `code` `literal` `math` | `` `code` ``, ``!`text` ``, ``$`x` `` |
| `codeblock` `rawblock` `mathblock` | fenced code, a raw block, display math |
| `link` `reflink` `linkdef` `image` `footnote` | links, images and a footnote with its definition |
| `ul` `ol` `task` `deflist` `table` `quote` | lists, a table, a quote |
| `div` `lineblock` `quotefence` `hardbreaks` | `:::` containers |
| `comment` `commentblock` `attr` `frontmatter` | comments, attributes, frontmatter |

To use the files from a checkout instead of a release, symlink them:

```bash
ln -sfn "$PWD/commands/carve.js" ~/.local/share/katepart5/script/commands/carve.js
ln -sfn "$PWD/snippets/carve-snippets.xml" ~/.local/share/ktexteditor_snippets/data/carve-snippets.xml
```
