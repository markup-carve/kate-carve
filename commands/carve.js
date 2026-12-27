var katescript = {
    "author": "markup-carve",
    "license": "MIT",
    "revision": 1,
    "kate-version": "5.1",
    "functions": ["carveNest", "carveUnnest", "carveToggleTask"],
    "actions": [
        {   "function": "carveNest",
            "name": "Carve: Nest List Item",
            "category": "Carve"
        },
        {   "function": "carveUnnest",
            "name": "Carve: Un-nest List Item",
            "category": "Carve"
        },
        {   "function": "carveToggleTask",
            "name": "Carve: Toggle Task",
            "category": "Carve"
        }
    ]
};

require("range.js");

// Nesting without carve-lsp. Carve nests an item only when its marker reaches
// the content column of the item above (`1. a` needs three spaces before `- b`),
// so a fixed indent width breaks ordered lists. Quotes and tab indentation are
// left to carve-lsp's parser-checked Nest/Un-nest code actions.

var CARVE_ATTRS = "(?:\\{ *PART(?: +PART)* *\\})*".replace(/PART/g,
    "(?:[.#][-\\w]+|:(?:[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)?(?![-\\w])|(?!_[-\\w]*[ }])[A-Za-z_][-\\w]*(?:=(?:\"(?:[^\"\\\\]|\\\\.)*\"|'(?:[^'\\\\]|\\\\.)*'|[^\\t \"'\\\\|}]+))?)");
var CARVE_ROMAN = "(?=[mdclxvi]{2,9}[.)])m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})";
// Marker, glued attributes and separator. An uppercase letter or numeral with a dot needs two spaces.
var CARVE_ITEM = new RegExp("^( *)([-*]|\\.(?!" + CARVE_ATTRS + " +\\. )|(?:\\d{1,9}|" + CARVE_ROMAN + "|[a-z])[.)]|(?:" +
    CARVE_ROMAN.toUpperCase() + "|[A-Z])(?:\\)|\\.(?=" + CARVE_ATTRS + "(?:  | *$))))(" + CARVE_ATTRS + ")( +|$)");
var CARVE_ORDINAL = /^(\d+)([.)])/;
var CARVE_CONTAINER = /^(?:[-*.:]|\w{1,9}[.)])/;
var CARVE_BLOCK = /^(?:`{3,}(?=[^`]*$)|%{3,})/;
var CARVE_FOOTNOTE = /^\[\^(?:[^\]\\]|\\.)+\]:(?= )/;
var CARVE_TASK = /^( {1,2}\[)([ xX_\/!\->?])\](?=[ ][ \t]*\S)/;

function carveParseItem(text) {
    if (/^[ ]*([-*_])(?:[ \t]*\1){2,}[ \t]*$/.test(text)) {
        return null;
    }
    var m = CARVE_ITEM.exec(text);
    if (!m) {
        return null;
    }
    // Attributes belong to the marker but do not widen the content column.
    return { indent: m[1].length, marker: m[2], attrs: m[3], content: m[1].length + m[2].length + (m[4].length || 1) };
}

// The task box after a marker; its separator is one space, or two where the marker needs two.
function carveTaskBox(item, text) {
    var m = CARVE_TASK.exec(text);
    return m && m[1].length === (/^[A-Z]+\.$/.test(item.marker) ? 3 : 2) ? m : null;
}

// Tabs before the text as the spaces they stand for.
function carveExpand(text) {
    var m = /^ *\t[ \t]*/.exec(text);
    if (!m) {
        return text;
    }
    var column = 0;
    for (var i = 0; i < m[0].length; i++) {
        column += m[0].charAt(i) === "\t" ? 4 - column % 4 : 1;
    }
    return " ".repeat(column) + text.slice(m[0].length);
}

// Whether the line `text` still belongs to `block`: a line left of its owner ends it.
function carveInBlock(block, text) {
    text = carveExpand(text);
    var column = carveIndentOf(text);
    return carveBlank(text) || column > block.owner || text.charAt(column) === "%" && block.close.test(text);
}

// Follows the open containers over one line; returns the code or comment block it opens.
function carveTrack(state, text) {
    if (carveBlank(text)) {
        state.afterBlank = true;
        return null;
    }
    text = carveExpand(text);
    var column = carveIndentOf(text);
    var rest = text.slice(column);
    var note = column === 0 && state.afterBlank && CARVE_FOOTNOTE.exec(rest);
    var container = note || CARVE_CONTAINER.test(rest);
    if (state.afterBlank || container || CARVE_BLOCK.test(rest)) {
        while (state.open.length && state.open[state.open.length - 1] >= column) {
            state.open.pop();
        }
    }
    // A `:` line opens a description only below a term.
    state.described = /^:: /.test(rest) || state.described && !(state.afterBlank && column === 0 && !/^: /.test(rest));
    while (container) {
        var item = carveParseItem(rest);
        var head = item ? item.marker + item.attrs : note ? note[0] : state.described && /^: /.test(rest) ? ":" : "";
        if (!head) {
            break;
        }
        state.open.push(column);
        note = null;
        rest = rest.slice(head.length);
        var box = item && carveTaskBox(item, rest);
        rest = box ? rest.slice(box[0].length) : rest;
        column = text.length - rest.length + carveIndentOf(rest);
        rest = rest.replace(/^ +/, "");
    }
    state.afterBlank = false;
    var mark = CARVE_BLOCK.exec(rest);
    var owner = state.open.length ? state.open[state.open.length - 1] : -1;
    return mark ? { close: new RegExp("^\\s*" + mark[0] + mark[0].charAt(0) + "*\\s*$"), owner: owner } : null;
}

// Whether `current`, the line below `text`, is inside front matter, code or a comment,
// where nothing is a list item. Jumps between possible openers to stay fast in long files.
function carveOpaque(text, current) {
    var state = { open: [], described: false, afterBlank: true };
    var front = /^---(?: ?[A-Za-z0-9]+)?[ \t]*\n/.exec(text);
    var block = front ? { close: /^---\s*$/, owner: -1 } : null;
    var read = front ? front[0].length : 0;
    var marks = ["```", "%%%"];
    var hits = [-1, -1];
    for (;;) {
        while (block) {
            if (read >= text.length) {
                return carveInBlock(block, current);
            }
            var line = text.slice(read, text.indexOf("\n", read));
            if (!carveInBlock(block, line)) {
                block = null;
                break;
            }
            // Neither a blank line nor a closed block leaves open text.
            state.afterBlank = carveBlank(line);
            if (block.close.test(line)) {
                block = null;
                state.afterBlank = true;
            }
            read += line.length + 1;
        }
        var hit = text.length;
        for (var i = 0; i < marks.length; i++) {
            if (hits[i] < read) {
                hits[i] = text.indexOf(marks[i], read);
                if (hits[i] < 0) {
                    hits[i] = text.length;
                }
            }
            hit = Math.min(hit, hits[i]);
        }
        if (hit >= text.length) {
            return false;
        }
        var next = text.indexOf("\n", hit + 1) + 1;
        // Back to the last line that no container can hold.
        var at = text.lastIndexOf("\n", next - 2) + 1;
        while (at > read && !(text.charAt(at - 2) === "\n" && /[^ \t\n]/.test(text.charAt(at)) &&
                !CARVE_CONTAINER.test(text.substr(at, 11)))) {
            at = at < 2 ? 0 : text.lastIndexOf("\n", at - 2) + 1;
        }
        if (at > read) {
            state = { open: [], described: false, afterBlank: true };
        }
        while (at < next) {
            var end = text.indexOf("\n", at);
            block = carveTrack(state, text.slice(at, end));
            at = end + 1;
        }
        read = next;
    }
}

function carveIndentOf(text) {
    return /^ */.exec(text)[0].length;
}

function carveBlank(text) {
    return /^[ \t]*$/.test(text);
}

// Last line of the item that starts at `line`: deeper lines and blank lines
// followed by deeper lines belong to it.
function carveBlockEnd(lines, line, item) {
    var end = line;
    for (var i = line + 1; i < lines.length; i++) {
        if (carveBlank(lines[i])) {
            continue;
        }
        if (carveIndentOf(lines[i]) <= item.indent) {
            break;
        }
        end = i;
    }
    return end;
}

function carvePreviousSibling(lines, line, item) {
    for (var i = line - 1; i >= 0; i--) {
        if (carveBlank(lines[i])) {
            continue;
        }
        var indent = carveIndentOf(lines[i]);
        if (indent > item.indent) {
            continue;
        }
        var other = carveParseItem(lines[i]);
        return indent === item.indent && other ? { line: i, item: other } : null;
    }
    return null;
}

function carveParent(lines, line, item) {
    for (var i = line - 1; i >= 0; i--) {
        if (carveBlank(lines[i])) {
            continue;
        }
        var indent = carveIndentOf(lines[i]);
        if (indent >= item.indent) {
            continue;
        }
        var other = carveParseItem(lines[i]);
        return other ? { line: i, item: other } : null;
    }
    return null;
}

// The ordinal an ordered item takes at `column`: one past the item above it
// there with the same delimiter, else 1. Bullets keep their marker.
function carveOrdinalAt(lines, line, column, marker, stop) {
    var own = CARVE_ORDINAL.exec(marker);
    if (!own) {
        return marker;
    }
    for (var i = line - 1; i > stop; i--) {
        if (carveBlank(lines[i])) {
            continue;
        }
        var indent = carveIndentOf(lines[i]);
        if (indent < column) {
            break;
        }
        if (indent > column) {
            continue;
        }
        var other = carveParseItem(lines[i]);
        var ord = other && CARVE_ORDINAL.exec(other.marker);
        if (ord && ord[2] === own[2]) {
            return (parseInt(ord[1], 10) + 1) + own[2];
        }
        break;
    }
    return "1" + own[2];
}

// The new text of lines first..last after moving the item at `line`, or null
// when there is nothing to nest under or out of.
function carveShift(lines, line, direction) {
    var text = lines[line];
    if (text === undefined || /^ *\t/.test(text)) {
        return null;
    }
    var item = carveParseItem(text);
    if (!item) {
        return null;
    }
    var target;
    var marker;
    if (direction === "indent") {
        var sibling = carvePreviousSibling(lines, line, item);
        if (!sibling) {
            return null;
        }
        target = sibling.item.content;
        marker = carveOrdinalAt(lines, line, target, item.marker, sibling.line);
    } else {
        var parent = carveParent(lines, line, item);
        if (!parent) {
            return null;
        }
        target = parent.item.indent;
        marker = item.marker;
        var own = CARVE_ORDINAL.exec(item.marker);
        var up = CARVE_ORDINAL.exec(parent.item.marker);
        if (own && up && own[2] === up[2]) {
            marker = (parseInt(up[1], 10) + 1) + own[2];
        }
    }
    var delta = target - item.indent;
    // The body follows the content column, which also moves when renumbering
    // changes the marker width (`9.` to `10.`).
    var bodyDelta = delta + marker.length - item.marker.length;
    var end = carveBlockEnd(lines, line, item);
    var out = [];
    for (var i = line; i <= end; i++) {
        var current = lines[i];
        if (i === line) {
            var rest = current.slice(item.indent + item.marker.length);
            current = " ".repeat(target) + marker + rest;
        } else if (!carveBlank(current)) {
            current = bodyDelta > 0 ? " ".repeat(bodyDelta) + current : current.slice(Math.min(-bodyDelta, carveIndentOf(current)));
        }
        out.push(current);
    }
    return { first: line, last: end, lines: out, column: marker.length - item.marker.length + delta };
}

// Only bullets: a number below open text is prose. Any state other than open (`[x]`, `[-]`, `[>]`, ...) toggles back to open.
function carveToggled(text) {
    var item = carveParseItem(text);
    var head = item ? item.indent + item.marker.length + item.attrs.length : 0;
    var m = item && /^[-*]$/.test(item.marker) && carveTaskBox(item, text.slice(head));
    if (!m) {
        return null;
    }
    return text.slice(0, head) + m[1] + (m[2] === " " ? "x" : " ") + text.slice(head + m[1].length + 1);
}

function carveReplaceLines(first, last, replacement) {
    document.removeText(first, 0, last, document.line(last).length);
    document.insertText(first, 0, replacement.join("\n"));
}

// Nothing to nest: behave like a plain Tab / Shift+Tab, so the actions can be
// bound to those keys.
function carveFallback(direction) {
    var change = direction === "indent" ? 1 : -1;
    if (view.hasSelection()) {
        document.indent(view.selection(), change);
        return;
    }
    var cursor = view.cursorPosition();
    if (change > 0) {
        var width = parseInt(document.variable("indent-width"), 10) || 4;
        document.insertText(cursor.line, cursor.column, " ".repeat(width - (cursor.column % width)));
        return;
    }
    document.indent(new Range(cursor.line, 0, cursor.line, 0), change);
}

function carveMove(direction) {
    var cursor = view.cursorPosition();
    // Bound to Tab, the commands run in every file type; only Carve gets lists.
    var result = null;
    if (document.highlightingMode() === "Carve" && carveParseItem(document.line(cursor.line)) &&
            !carveOpaque(document.text(0, 0, cursor.line, 0), document.line(cursor.line))) {
        result = carveShift(document.text().split("\n"), cursor.line, direction);
    }
    if (!result) {
        carveFallback(direction);
        return;
    }
    document.editBegin();
    carveReplaceLines(result.first, result.last, result.lines);
    document.editEnd();
    view.setCursorPosition(cursor.line, Math.max(0, cursor.column + result.column));
}

function carveNest() {
    carveMove("indent");
}

function carveUnnest() {
    carveMove("outdent");
}

function carveToggleTask() {
    var cursor = view.cursorPosition();
    var next = carveToggled(document.line(cursor.line));
    if (next === null || carveOpaque(document.text(0, 0, cursor.line, 0), document.line(cursor.line))) {
        return;
    }
    document.editBegin();
    carveReplaceLines(cursor.line, cursor.line, [next]);
    document.editEnd();
    view.setCursorPosition(cursor);
}

function help(cmd) {
    if (cmd === "carveNest") {
        return i18n("Nest the Carve list item under the item above, at that item's content column.");
    } else if (cmd === "carveUnnest") {
        return i18n("Move the Carve list item out to its parent's level.");
    } else if (cmd === "carveToggleTask") {
        return i18n("Check or uncheck the Carve task item on the current line.");
    }
}
