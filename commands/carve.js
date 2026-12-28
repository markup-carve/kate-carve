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
var CARVE_ORDINAL = /^(\w+)([.)])$/;
var CARVE_ROMANS = [[1000, "m"], [900, "cm"], [500, "d"], [400, "cd"], [100, "c"], [90, "xc"], [50, "l"], [40, "xl"], [10, "x"],
    [9, "ix"], [5, "v"], [4, "iv"], [1, "i"]];
// Lines that end a paragraph without a blank line above them.
var CARVE_INTERRUPTER = /^ *(?:`{3,}[^`]*$|:{3,}|%{3,}|\||\*{3,}[ \t]*$)/;
// Headings, terms, captions, definitions, comments and attribute lines: no open text below them.
var CARVE_LONE = /^ *(?:(?:={1,6}|#{1,6}|::|\^)[ \t]+\S|\[(?!\^)[^\]]+\]: |%%|(?:\{(?:[^{}"']|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')*\})+[ \t]*$)/;
var CARVE_ATTR_LINE = /^(?:\{(?:[^{}"']|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')*\})+[ \t]*$/;
// Empty items in each other, not a break as `***` is.
var CARVE_BARE_ITEMS = /^ *([-*])(?: +\1)+ *$/;
var CARVE_CONTAINER = /^(?:[-*.:]|\w{1,9}[.)])/;
var CARVE_BLOCK = /^(?:`{3,}(?=[^`]*$)|%{3,})/;
var CARVE_DIV = /^(:{3,})(?=[ \w-]|[ \t]*$)(?:( +\|)(?=[ \t]|$))?/;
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
    var m = text.indexOf("\t") < 0 ? null : /^ *\t[ \t]*/.exec(text);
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

// Opens or closes a div; returns whether the line is text of a line block, which holds no other block.
function carveTrackDiv(state, rest) {
    var top = state.divs[state.divs.length - 1];
    if (rest.charAt(0) !== ":") {
        return !!top && top.verse;
    }
    var mark = CARVE_DIV.exec(rest);
    var size = mark ? mark[1].length : 0;
    var nested = !!top && top.depth === state.open.length;
    // `least` is the shortest open fence of this container, so a line that closes none costs no search.
    if (mark && nested && top.least <= size && /^:+[ \t]*$/.test(rest)) {
        while (state.divs.pop().size > size) {}
        return false;
    }
    if (top && top.verse) {
        return true;
    }
    if (mark) {
        state.divs.push({ size: size, least: nested ? Math.min(top.least, size) : size, depth: state.open.length, verse: !!mark[2] });
    }
    return false;
}

// Follows the open containers over one line; returns the code or comment block it opens.
function carveTrack(state, text) {
    if (carveBlank(text)) {
        state.afterBlank = true;
        state.prose = false;
        return null;
    }
    text = carveExpand(text);
    var column = carveIndentOf(text);
    var rest = text.slice(column);
    var note = column === 0 && state.afterBlank && CARVE_FOOTNOTE.exec(rest);
    var container = note || CARVE_CONTAINER.test(rest);
    if (state.divs) {
        // Below the text of a paragraph outside of any item, a marker is prose.
        container = container && !(state.prose && !state.open.length && !/^:/.test(rest)) && (!!note || /^:::/.test(rest) ||
            CARVE_BARE_ITEMS.test(rest) || !!carveParseItem(rest) || state.described && /^: /.test(rest));
        state.prose = carveHoldsText(text) && !CARVE_BARE_ITEMS.test(rest);
    }
    if (state.afterBlank || container || CARVE_BLOCK.test(rest)) {
        while (state.open.length && state.open[state.open.length - 1] >= column) {
            state.open.pop();
        }
        while (state.divs && state.divs.length && state.divs[state.divs.length - 1].depth > state.open.length) {
            state.divs.pop();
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
    if (state.divs && (state.divs.length || rest.charAt(0) === ":") && carveTrackDiv(state, rest)) {
        return null;
    }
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
    var column = 0;
    while (text.charAt(column) === " ") {
        column++;
    }
    return column;
}

function carveBlank(text) {
    return text === "" || (text.charAt(0) === " " || text.charAt(0) === "\t") && /^[ \t]*$/.test(text);
}

// Whether a paragraph is still open below this line.
function carveHoldsText(text) {
    var item;
    while ((item = carveParseItem(text))) {
        text = text.slice(item.indent + item.marker.length + item.attrs.length);
        var box = carveTaskBox(item, text);
        text = box ? text.slice(box[0].length) : text;
    }
    return !carveBlank(text) && !CARVE_INTERRUPTER.test(text) && !CARVE_LONE.test(text);
}

// A line that continues the paragraph above it, whatever its indent.
function carveLazy(lines, line) {
    if (line === 0 || carveParseItem(lines[line]) || CARVE_INTERRUPTER.test(lines[line]) || !carveHoldsText(lines[line - 1]) ||
            carveMetadataEnd(lines, line - 1)) {
        return false;
    }
    // An indented line above may be the end of a block that was never closed.
    var top = line - 1;
    while (top > 0 && (carveBlank(lines[top]) || carveIndentOf(lines[top]) > carveIndentOf(lines[line]))) {
        top--;
    }
    // The leading break keeps a `---` at the start from being read as front matter.
    var above = "\n" + lines.slice(top, line - 1).concat("").join("\n");
    return !/`{3}|%{3}/.test(above) || !carveOpaque(above, lines[line - 1]);
}

// Last line of the item that starts at `line`: deeper lines, and blank or lazy
// lines followed by deeper lines, belong to it.
function carveBlockEnd(lines, line, item) {
    var end = line;
    for (var i = line + 1; i < lines.length; i++) {
        if (carveBlank(lines[i])) {
            continue;
        }
        if (carveIndentOf(lines[i]) <= item.indent) {
            if (carveLazy(lines, i)) {
                continue;
            }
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
        if (!other && carveLazy(lines, i)) {
            continue;
        }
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
        if (indent >= item.indent || carveLazy(lines, i)) {
            continue;
        }
        var other = carveParseItem(lines[i]);
        return other ? { line: i, item: other } : null;
    }
    return null;
}

// Whether a line at column 0 below a blank line is in a div, where Carve reads metadata as text.
function carveInDiv(state) {
    return state.divs.length > 0 && state.divs[0].depth === 0;
}

// Whether front matter or another metadata block ends at `line`.
function carveMetadataEnd(lines, line) {
    if (!/^---\s*$/.test(lines[line])) {
        return false;
    }
    // Read from the top once: what looks like an opener may be text of a fence or of another block.
    if (!lines.metadataEnds) {
        lines.metadataEnds = {};
        var state = { open: [], divs: [], described: false, afterBlank: true };
        var block = null;
        var metadata = false;
        // Whether a block may start here: below a blank line, or an attribute line that stands below one.
        var free = true;
        for (var i = 0; i < lines.length; i++) {
            var text = lines[i];
            if (metadata || block && carveInBlock(block, text)) {
                state.afterBlank = carveBlank(text);
                if ((metadata ? /^---\s*$/ : block.close).test(text)) {
                    lines.metadataEnds[i] = metadata;
                    state.afterBlank = !metadata;
                    metadata = false;
                    block = null;
                }
                free = carveBlank(text);
                continue;
            }
            metadata = i === 0 ? /^---(?: ?[A-Za-z0-9]+)?[ \t]*$/.test(text) :
                free && /^--- ?[A-Za-z0-9]+[ \t]*$/.test(text) && !carveInDiv(state);
            free = carveBlank(text) || free && CARVE_ATTR_LINE.test(text);
            if (metadata) {
                // Metadata ends every container above it.
                state = { open: [], divs: [], described: false, afterBlank: true };
            }
            block = metadata ? null : carveTrack(state, text);
        }
    }
    return lines.metadataEnds[line] === true;
}

// Whether the marker opens or continues a list. Below open text a list starts only
// inside an item and at 1, `a` or `i`, so `2024. was` there is prose.
function carveListed(lines, line, item) {
    // Every deeper level asks for its ancestors again, so the answers stay with the lines.
    var key = line + ":" + item.indent;
    lines.listed = lines.listed || {};
    if (!(key in lines.listed)) {
        lines.listed[key] = carveOpensList(lines, line, item);
    }
    return lines.listed[key];
}

function carveOpensList(lines, line, item) {
    var parent = item.indent > 0 ? carveParent(lines, line, item) : null;
    while (parent && !carveListed(lines, parent.line, parent.item)) {
        parent = carveParent(lines, parent.line, parent.item);
    }
    if (!parent) {
        // Not in an item: fast answer for a run of lines that starts with a list.
        var top = line;
        while (top > 0 && !carveBlank(lines[top - 1])) {
            top--;
        }
        var first = carveParseItem(lines[top]);
        if (first && first.indent === item.indent) {
            return true;
        }
    }
    for (var up = { line: line, item: item }; up; up = carvePreviousSibling(lines, line, item)) {
        line = up.line;
        item = up.item;
        if (line === 0 || !carveHoldsText(lines[line - 1]) || carveMetadataEnd(lines, line - 1) || parent && /^(?:[-*.]|[1aAiI][.)])$/.test(item.marker)) {
            return true;
        }
    }
    if (!parent) {
        return false;
    }
    // `- 1. a` opens the list on its parent's line.
    var text = lines[parent.line];
    for (var inner = parent.item; inner && inner.indent < item.indent; inner = carveParseItem(text)) {
        var head = inner.indent + inner.marker.length + inner.attrs.length;
        text = " ".repeat(head) + text.slice(head);
    }
    return !!inner && inner.indent === item.indent;
}

// Numbering style of an ordered marker: `1`, `a`, `A`, `i` or `I`. A single letter
// such as `v` is a numeral only in a list that starts at `i` or holds longer numerals.
function carveStyle(lines, line, item) {
    var own = CARVE_ORDINAL.exec(item.marker);
    if (/^\d/.test(own[1])) {
        return "1";
    }
    var upper = own[1] === own[1].toUpperCase();
    var letter = own[1];
    for (var up = { line: line, item: item }; up; up = carvePreviousSibling(lines, up.line, up.item)) {
        var ord = CARVE_ORDINAL.exec(up.item.marker);
        if (!ord || ord[2] !== own[2] || /^\d/.test(ord[1]) || (ord[1] === ord[1].toUpperCase()) !== upper) {
            break;
        }
        letter = ord[1];
        if (letter.length > 1 || !/[ivxlcdm]/i.test(letter)) {
            break;
        }
    }
    var roman = letter.length > 1 || letter.toLowerCase() === "i";
    return upper ? (roman ? "I" : "A") : (roman ? "i" : "a");
}

function carveNext(marker, style) {
    var ord = CARVE_ORDINAL.exec(marker);
    var next;
    if (style === "1") {
        next = String(parseInt(ord[1], 10) + 1);
    } else if (style === "a" || style === "A") {
        next = /z/i.test(ord[1]) ? ord[1] : String.fromCharCode(ord[1].charCodeAt(0) + 1);
    } else {
        var value = 1;
        var rest = ord[1].toLowerCase();
        next = "";
        CARVE_ROMANS.forEach(function (roman) {
            while (rest.indexOf(roman[1]) === 0) {
                value += roman[0];
                rest = rest.slice(roman[1].length);
            }
        });
        CARVE_ROMANS.forEach(function (roman) {
            while (value >= roman[0]) {
                next += roman[1];
                value -= roman[0];
            }
        });
        next = style === "I" ? next.toUpperCase() : next;
    }
    // Carve reads no marker of more than nine digits or letters.
    return next.length > 9 ? null : next + ord[2];
}

function carveSameDelimiter(marker, other) {
    var a = CARVE_ORDINAL.exec(marker);
    var b = CARVE_ORDINAL.exec(other);
    return !!a && !!b && a[2] === b[2];
}

// The marker an ordered item takes at `column`: the next one of the list above it
// there with the same delimiter, else the first of its own style. Bullets keep theirs.
function carveMarkerAt(lines, line, column, marker, style, stop) {
    if (!style) {
        return marker;
    }
    for (var i = line - 1; i > stop; i--) {
        if (carveBlank(lines[i])) {
            continue;
        }
        var indent = carveIndentOf(lines[i]);
        if (indent < column && !carveLazy(lines, i)) {
            break;
        }
        if (indent !== column || carveLazy(lines, i)) {
            continue;
        }
        var other = carveParseItem(lines[i]);
        if (other && carveSameDelimiter(marker, other.marker) && carveListed(lines, i, other)) {
            return carveNext(other.marker, carveStyle(lines, i, other));
        }
        break;
    }
    return style + CARVE_ORDINAL.exec(marker)[2];
}

// Lines line..end of an item, moved to column `target` with a new marker.
function carveRewrite(lines, line, item, end, target, marker) {
    var gap = item.content - item.indent - item.marker.length;
    var wide = /^[A-Z]+\.$/;
    var widen = gap < 2 && wide.test(marker) ? " " : "";
    var narrow = gap === 2 && wide.test(item.marker) && !wide.test(marker) ? 1 : 0;
    // The body follows the content column, which also moves when renumbering
    // changes the marker width (`9.` to `10.`).
    var delta = target + marker.length + widen.length - narrow - item.indent - item.marker.length;
    var head = item.indent + item.marker.length;
    var out = [" ".repeat(target) + marker + item.attrs + widen + lines[line].slice(head + item.attrs.length + narrow)];
    for (var i = line + 1; i <= end; i++) {
        var current = lines[i];
        if (!carveBlank(current)) {
            current = delta > 0 ? " ".repeat(delta) + current : current.slice(Math.min(-delta, carveIndentOf(current)));
        }
        out.push(current);
    }
    return { lines: out, delta: delta };
}

// Items below an un-nested one become its children: they move to its content column
// if that is further left, and a number starts a new list, because `2.` would be text.
function carveAdopt(lines, line, moved, column) {
    var next = line + moved.lines.length;
    var target = Math.min(column, carveParseItem(moved.lines[0]).content);
    var out = moved.lines.slice();
    var last = out.length;
    var style = "";
    var source = "";
    var marker = null;
    for (var i = next; i < lines.length; i++) {
        var item = carveParseItem(lines[i]);
        if (!item && (carveBlank(lines[i]) || carveLazy(lines, i))) {
            out.push(lines[i]);
            continue;
        }
        if (!item || item.indent !== column) {
            break;
        }
        var own = CARVE_ORDINAL.test(item.marker) ? carveStyle(lines, i, item) : "";
        if (last === moved.lines.length) {
            source = style = own;
            var above = lines.slice(0, line).concat(moved.lines);
            marker = carveMarkerAt(above, next, target, item.marker, style, line);
            if (style && marker) {
                // A list already there may count in letters where the adopted one had numbers.
                above.push(" ".repeat(target) + marker + "  x");
                style = carveStyle(above, next, carveParseItem(above[next]));
            }
        } else {
            marker = marker && style && own === source && carveSameDelimiter(marker, item.marker) ? carveNext(marker, style) : null;
        }
        if (!marker && target === column) {
            break;
        }
        var end = carveBlockEnd(lines, i, item);
        Array.prototype.push.apply(out, carveRewrite(lines, i, item, end, target, marker || item.marker).lines);
        last = out.length;
        i = end;
    }
    return out.slice(0, last);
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
    var style = CARVE_ORDINAL.test(item.marker) ? carveStyle(lines, line, item) : "";
    if (direction === "indent") {
        var sibling = carvePreviousSibling(lines, line, item);
        if (!sibling || !carveListed(lines, sibling.line, sibling.item)) {
            return null;
        }
        target = sibling.item.content;
        marker = carveMarkerAt(lines, line, target, item.marker, style, sibling.line);
    } else {
        var parent = carveListed(lines, line, item) ? carveParent(lines, line, item) : null;
        while (parent && !carveListed(lines, parent.line, parent.item)) {
            parent = carveParent(lines, parent.line, parent.item);
        }
        if (!parent) {
            return null;
        }
        target = parent.item.indent;
        marker = item.marker;
        if (carveSameDelimiter(marker, parent.item.marker)) {
            marker = carveNext(parent.item.marker, carveStyle(lines, parent.line, parent.item));
        }
    }
    if (!marker) {
        return null;
    }
    var moved = carveRewrite(lines, line, item, carveBlockEnd(lines, line, item), target, marker);
    var out = direction === "indent" ? moved.lines : carveAdopt(lines, line, moved, item.indent);
    return { first: line, last: line + out.length - 1, lines: out, column: moved.delta };
}

// Any state other than open (`[x]`, `[-]`, `[>]`, ...) toggles back to open.
function carveToggled(text) {
    var item = carveParseItem(text);
    var head = item ? item.indent + item.marker.length + item.attrs.length : 0;
    var m = item && carveTaskBox(item, text.slice(head));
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
    // `Intro` directly above `1. [ ] go` makes that line prose.
    var item = carveParseItem(document.line(cursor.line));
    if (/[\w.]/.test(item.marker) && !carveListed(document.text().split("\n"), cursor.line, item)) {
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
