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

var CARVE_ITEM = /^( *)((?:[-*+.]|\(?(?:\d+|[a-zA-Z]|[ivxlcdmIVXLCDM]+)[.)])(?: +|$))/;
var CARVE_ORDINAL = /^(\(?)(\d+)([.)])/;

function carveParseItem(text) {
    if (/^[ ]*([-*_])(?:[ \t]*\1){2,}[ \t]*$/.test(text)) {
        return null;
    }
    var m = CARVE_ITEM.exec(text);
    if (!m) {
        return null;
    }
    var marker = m[2].replace(/ +$/, "");
    var width = m[2].length;
    if (width === marker.length) {
        width += 1;
    }
    return { indent: m[1].length, marker: marker, content: m[1].length + width };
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
        if (ord && ord[1] === own[1] && ord[3] === own[3]) {
            return own[1] + (parseInt(ord[2], 10) + 1) + own[3];
        }
        break;
    }
    return own[1] + "1" + own[3];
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
        if (own && up && own[1] === up[1] && own[3] === up[3]) {
            marker = own[1] + (parseInt(up[2], 10) + 1) + own[3];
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

// Only bullets carry a task box; after an ordered marker `[x]` is text. Any
// state other than open (`[x]`, `[-]`, `[>]`, ...) toggles back to open.
function carveToggled(text) {
    var m = /^( *[-*+] +\[)([^\]])\]/.exec(text);
    if (!m) {
        return null;
    }
    return m[1] + (m[2] === " " ? "x" : " ") + "]" + text.slice(m[0].length);
}

function carveDocumentLines() {
    var lines = [];
    for (var i = 0; i < document.lines(); i++) {
        lines.push(document.line(i));
    }
    return lines;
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
    var carve = document.highlightingMode() === "Carve";
    var result = carve ? carveShift(carveDocumentLines(), cursor.line, direction) : null;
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
    if (next === null) {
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
