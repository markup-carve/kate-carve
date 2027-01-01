#!/usr/bin/env python3
"""Generate carve.xml, the KSyntaxHighlighting definition for Carve 0.2.

Usage: tools/generate.py [--check]
"""
import itertools
import json
import sys
from pathlib import Path
from inline_rules import ATTR_PART, ATTR_RUN, LEAF_LABEL, cell_contexts, inline_contexts, rule, title_contexts

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "carve.xml"
VERSION = 1


def kate_contexts():
    return json.loads((ROOT / "tools/kate-contexts.json").read_text(encoding="utf-8"))["contexts"]


def fence_languages():
    table = json.loads((ROOT / "tools/fence-languages.json").read_text(encoding="utf-8"))
    contexts = kate_contexts()
    merged = {}
    for row in table["languages"]:
        lang = row["language"]
        if lang not in contexts:
            sys.exit(f"tools/kate-contexts.json has no entry for '{lang}'")
        if contexts[lang] is None:
            continue
        merged.setdefault(lang, {"words": [], "context": contexts[lang]})
        merged[lang]["words"] += row["words"]
    return merged


# Kate's regex is PCRE-like; escape the info words, some carry + or #.
def word_alt(words):
    special = set(".^$*+?()[]{}|\\#")
    return "|".join("".join("\\" + c if c in special else c for c in w) for w in words)


INFO_END = r'(?=$|[\s"\[{])'
# The opener's attribute run (C2-B-254, `code_fence_opener` in the spec's line-shapes.json,
# parts from attribute-block.json): group 2 of an opener ends right before it, so the body
# context colors it with a lookbehind on %1%2 (Kate passes captures only to the context the
# opener enters). Without a run, group 3 captures the char before the head, never a `{`, so
# the rule, which then needs that char at a `{`, cannot match a body line. The empty group 4
# keeps group 3 in Kate's capture list when it is unset; Kate leaves a missing `%3` as text.
# Kate expands `%N` inside an inserted capture again, so a title or label with `%` stays Fence.
FENCE_TITLE = r'"(?:[^"\\%]|\\[^%])*"'
FENCE_LABEL = r"\[[^\]%]*\]"
FENCE_ATTRS = rf"(?:\{{ *{ATTR_PART}(?: +{ATTR_PART})* *\}})+[ \t]*$"
FENCE_PARTS = rf"(?: +{FENCE_TITLE})?(?: +{FENCE_LABEL})?"
FENCE_NO_ATTRS = r"(?<=(.)).*$"
FENCE_HEAD = rf"(?:{FENCE_PARTS} *(?={FENCE_ATTRS})|{FENCE_NO_ATTRS})()"
FENCE_HEAD_ANY = (rf"(?:(?!=) ?(?:(?:[-#+./0-9A-Za-z_]+{FENCE_PARTS}|{FENCE_TITLE}(?: +{FENCE_LABEL})?"
                  rf"|{FENCE_LABEL}) *)?(?={FENCE_ATTRS})|{FENCE_NO_ATTRS})()")


def roman(letters):
    m, d, c, l, x, v, i = letters
    return (f"(?=[{letters}]{{2,9}}[.)])"
            f"{m}{{0,3}}(?:{c}{m}|{c}{d}|{d}?{c}{{0,3}})"
            f"(?:{x}{c}|{x}{l}|{l}?{x}{{0,3}})(?:{i}{x}|{i}{v}|{v}?{i}{{0,3}})")


# C2-B-034..043: `-`/`*`; digits, one letter or a roman numeral with `.` or `)`;
# the bare dot. Uppercase with `.` needs two spaces, so `A. Smith` stays text.
CONTENT = r"(?:\{[^{}]+\})*(?= [ \t]*\S)"
LIST_MARKER = (
    r"(?:"
    rf"[-*]{CONTENT}"
    rf"|(?:[0-9]{{1,9}}|{roman('mdclxvi')}|[a-z])[.)]{CONTENT}"
    rf"|(?:{roman('MDCLXVI')}|[A-Z])(?:\){CONTENT}|\.(?=  [ \t]*\S))"
    rf"|\.(?= (?!\. )[ \t]*\S)"
    rf"|\.(?=\{{)(?:\{{[^{{}}]+\}})+(?= (?!\. )[ \t]*\S)"
    r")"
)
# An embedded language may have read a closer's indent before it gave the line back.
INDENT = r"(?:^\s*|(?<=[ \t]))"
FENCE_CLOSE = INDENT + r"%1`*\s*$"
# An item's context holds the spaces before its marker in %1, so that a line can tell whether the
# item owns it. An embedded language may have read the indent already: these rules look back from
# the line's first non-space. A marker further right belongs to the item around it.
MAX_ITEM_INDENT = 12
# A fence in an item takes those spaces over as its first capture. Kate keeps few dynamic patterns
# compiled, so its openers are static ones, a set per distance from the marker; at any other
# distance the capture stays empty and the fence lasts until a line at column 0.
FENCE_GAPS = (2, 3, 4, 6)


def marker_indent(above, least=0, behind=""):
    return "(?|" + "|".join(rf"(?<=^({above} {{{n}}}){behind})" for n in range(least, MAX_ITEM_INDENT + 1)) + ")"


# A line that is not indented past the marker leaves the item and its open fence (C2-B-025, -026, -111).
LEAVE_ITEM = r"(?<!%1[ \t])(?<!\t)[^ \t]"
OWNED = r"(?:^(?:%1[ \t]| *\t)\s*|(?<=[ \t]))"
ITEM_FENCE_CLOSE = OWNED + r"%2`*\s*$"
# A php fence switches to HTML after `?>`. That context cannot inherit the opener's
# length (Kate passes captures only to the context a rule enters), so php fences
# get one context family per opener length; longer fences keep plain PHP.
PHP_FENCE_LENGTHS = range(3, 10)
# Quote depth is counted up to this; a continuation row must match its row's depth.
MAX_QUOTE_DEPTH = 6
# A snippet takes classes, keys and flags, but no id.
SNIPPET_PART = r"(?!(?i:id)[= }])(?:" + ATTR_PART.replace("[.#]", r"\.") + ")"
SNIPPET = (rf"\{{\$[A-Za-z0-9_][A-Za-z0-9_-]*(?:(?: +{SNIPPET_PART})+ *)?\}}"
           rf"(?:\{{ *{SNIPPET_PART}(?: +{SNIPPET_PART})* *\}})*")
ROW_COMMENT = r"(?<=[ \t])%%[^|]*$"
ROW_TAIL = rf"(?: ?{ATTR_RUN})?[ \t]*(?:$|{ROW_COMMENT})"
# C2-B-014, -019, -200: the lines that end a paragraph without a blank line.
# A sigil (`|`, `>`, `{`, `"`) needs a space before it to open a div.
# What stands before a block in a quote says which lines are still in it. %1%2 is the indent of the quote
# and %3 its marks; %4%5 is the indent of a fence behind them. %2 and %5 are the space after a list marker,
# which a line of that item has to be indented past. The lookahead reads the line from its start.
QUOTED_FENCE_OWNER = (r"([ \t]*)(?|(?=>)()|[^ \t>][^>]*([ \t])(?=>))(>(?: +>)*) "
                      r"([ \t]*)(?|(?=`|:::)()|[^ \t`][^`]*([ \t])(?=`))")
# An indented quote on a line of its own need not be in an item, so for text only the one behind a marker has an indent.
QUOTED_TEXT_OWNER = r"(?|[ \t]*()()(?=>)|([ \t]*)[^ \t>][^>]*([ \t])(?=>))(>(?: +>)*) "
MAX_QUOTED_BLOCK_COLUMN = 18


def behind(owner):
    return "(?|" + "|".join(rf"(?<=^(?={owner}).{{{n}}})" for n in range(2, MAX_QUOTED_BLOCK_COLUMN + 1)) + ")"


DIV_OPEN = r":{3,}(?=[ A-Za-z0-9_-]|[ \t]*$)"
ATTR_TAIL = r"[ \t]*(?:\{[^{}]+\}[ \t]*)*$"
QUOTE_DIV = " +>" + ATTR_TAIL
FIGURE_DIV = " *figure" + ATTR_TAIL
VERSE_DIV = r" +[|\\][ \t]*$"
LINE_BLOCK_DIV = r" +\|[ \t]*$"
HEADING = r"(?:#{1,6}|={1,6})(?= [ \t]*\S)"
# A quote mark indented past a heading's marker goes on in the heading (C2-B-234); these are the columns at the top
# level and behind `- ` and `1. `.
LABEL_COLUMNS = (0, 2, 3)
LINK_DEFINITION = r"^\[(?!\^| *\])(?:\\.|[^\[\]\\])+\]:(?=\s)"
# Any other div; a context of its own follows it at the top level.
PLAIN_DIV = rf"(?!{QUOTE_DIV}|{FIGURE_DIV}|{VERSE_DIV})(?:(?=[A-Za-z0-9_-]| +[^ \t])|[ \t]*$)"
FENCE_LINE = r"`{3,}(?=[^`]*$)"
INTERRUPTER = FENCE_LINE + "|" + DIV_OPEN + r"|%{3,}|\||\*{3,}[ \t]*$"
# Other text at the marker's column is a lazy line of the block above.
LEAVE_ITEM_TEXT = (r"(?<!%1[ \t])" + "".join(rf"(?<!\t {{{n}}})" for n in range(4))
                   + rf"(?={LIST_MARKER}|{HEADING}|{INTERRUPTER}|> )[^ \t]")
# C2-B-197, -198: a paragraph of one image or display math line takes a caption.
CAPTIONED_LINE = (r"(?:!(?<alt>\[(?:[^\[\]\\]|\\.|(?&alt))*\])"
                  r"(?:(?<dst>\((?:[^()\\]|\\.|(?&dst))*\))|\[[^\]]+\]|(?<=[^\s\[]\])\[\])"
                  r"|\$\$(?<ticks>`+)[^`].*?\k<ticks>)(?:\{[^{}]*\})*[ \t]*$")

STYLES = [
    ("Normal Text", "dsNormal", "", True),
    ("Heading", "dsFunction", ' bold="1"', True),
    ("Heading Marker", "dsFunction", ' bold="1"', False),
    ("Insertion", "dsInformation", "", True),
    ("Deletion", "dsNormal", ' strikeOut="1"', True),
    ("Editorial", "dsComment", "", True),
    ("Emphasis", "dsNormal", ' italic="1"', True),
    ("Strong", "dsNormal", ' bold="1"', True),
    ("Underline", "dsNormal", ' underline="1"', True),
    ("Strike", "dsNormal", ' strikeOut="1"', True),
    ("Highlight", "dsAlert", "", True),
    ("Superscript", "dsSpecialString", "", False),
    ("Subscript", "dsSpecialString", "", False),
    ("Code", "dsVerbatimString", "", False),
    ("Math", "dsSpecialString", "", False),
    ("Fence", "dsPreprocessor", "", False),
    ("Escape", "dsSpecialChar", "", False),
    ("Typography", "dsSpecialChar", "", False),
    ("Comment", "dsComment", "", True),
    ("Frontmatter", "dsDocumentation", "", False),
    ("Frontmatter Marker", "dsDocumentation", ' bold="1"', False),
    ("Thematic Break", "dsControlFlow", ' bold="1"', False),
    ("Div", "dsRegionMarker", ' bold="1"', False),
    ("Div Name", "dsKeyword", "", False),
    ("Div Title", "dsString", "", True),
    ("Attribute", "dsAttribute", "", False),
    ("Quote Marker", "dsControlFlow", ' bold="1"', False),
    ("List Marker", "dsControlFlow", ' bold="1"', False),
    ("Task", "dsConstant", ' bold="1"', False),
    ("Definition Marker", "dsControlFlow", ' bold="1"', False),
    ("Term", "dsDataType", ' bold="1"', True),
    ("Table Pipe", "dsOperator", "", False),
    ("Table Header", "dsDataType", ' bold="1"', True),
    ("Caption Marker", "dsControlFlow", ' bold="1"', False),
    ("Caption", "dsDocumentation", ' italic="1"', True),
    ("Link", "dsOthers", "", True),
    ("URL", "dsOthers", ' underline="1"', False),
    ("Link Title", "dsString", "", True),
    ("Reference", "dsVariable", "", False),
    ("Cross Reference", "dsVariable", ' underline="1"', False),
    ("Footnote", "dsAnnotation", "", True),
    ("Include", "dsImport", "", False),
    ("Abbreviation", "dsVariable", ' bold="1"', False),
    ("Snippet", "dsVariable", ' bold="1"', False),
    ("Mention", "dsVariable", "", False),
    ("Tag", "dsVariable", "", False),
    ("Symbol", "dsSpecialChar", "", False),
    ("Extension", "dsExtension", "", False),
    ("Span Mark", "dsOperator", ' bold="1"', False),
    ("Embedded Keyword", "dsKeyword", "", False),
]

# Rules a fence of that language needs before the language's own context.
FENCE_EXTRA = {
    # A fence starts PHP in code, so the open and close tags are left to us.
    "php": [("RegExpr", {"attribute": "Embedded Keyword", "String": r"<\?(?:php\b|=)?"})],
}


def table_prefix(depth):
    return f"Q{depth}" if depth else ""


def block_rules(w, depth, chain=False):
    """Block openers: at a line's first non-space (top level), after a quote's
    marks (they replace QuoteBody, so its line end still pops), or after a list
    marker (`chain`, the item's first block)."""
    in_quote = depth > 0
    anchored = not in_quote and not chain
    where = {"firstNonSpace": "true"} if anchored else {}

    def go(context):
        if anchored or context.startswith("="):
            return context.lstrip("=")
        if context == "#stay":
            return "#pop" if chain else "#pop!QuoteInline"
        return f"#pop!{context}"

    def add(attribute, context, string, **extra):
        w(rule("RegExpr", attribute=attribute, context=go(context), String=string, **where, **extra))

    if in_quote:
        w(rule("RegExpr", attribute="Normal Text", context=go("QuotedBlockOpen"), String=rf"{FENCE_LINE}|:{{3,}}(?={LINE_BLOCK_DIV})", lookAhead="true"))
    if not in_quote:
        for column in LABEL_COLUMNS:
            add("Heading Marker", f"Heading{column}", rf"(?<=^.{{{column}}})" + HEADING)
    add("Heading Marker", "Heading", HEADING)
    add("Thematic Break", "#stay", r"\*{3,}[ \t]*$")
    # Of the divs only a figure group and a quote (`::: >`) take a caption (C2-B-147).
    quote_context = f"QuotedFigureGroup{depth}" if in_quote else "ItemFigureGroup" if chain else "FigureGroup"
    add("Quote Marker", quote_context,
        rf"(:{{3,}})(?={QUOTE_DIV})")
    if anchored:
        add("Div", "FigureGroup", rf"(:{{3,}})(?={FIGURE_DIV})")
        add("Div", "#stay", r":{3,}[ \t]*$")
        add("Div", "LineBlock", rf"(:{{3,}})(?={VERSE_DIV})")
    if chain:
        markers = "|".join(marker_indent("", behind=f"[^ ].{{{gap - 1}}}")[3:-1] for gap in FENCE_GAPS)
        add("Div", "ItemLineBlock", rf"(?|{markers}|())(:{{3,}})(?={LINE_BLOCK_DIV})")
    add("Div", "DivLine", DIV_OPEN)
    add("Attribute", "AfterBlank" if anchored else "#stay", ATTR_RUN + r"[ \t]*$")
    # The inline extension rule takes the rest of a leaf extension line (C2-B-238).
    add("Extension", "InlineLine", r":(?=:(?!_\[)[A-Za-z_](?:[A-Za-z0-9_-]*[A-Za-z0-9])?" + LEAF_LABEL
        + rf"(?:{ATTR_RUN}|\{{ *\}})*[ \t]*$)")
    if anchored:
        add("Footnote", "InlineLine", r"\[\^(?! *\])(?:\\.|[^\[\]\\])+\]:(?= .*\S)")
        add("Abbreviation", "PlainLine", r"\*\[[A-Za-z0-9]+\]:(?= [ \t]*\S)")
        add("Snippet", "InlineLine", SNIPPET + r":(?= [ \t]*[^ \t])")
        add("Reference", "RefDefTail", LINK_DEFINITION)
    if not in_quote:
        add("Quote Marker", "QuoteMarks1", r">(?= |$)")
    if anchored:
        add("Definition Marker", "DefList", r"::(?= )", lookAhead="true")
    else:
        add("Definition Marker", "QuotedTerm", r"::(?= )")
    if chain:
        add("List Marker", "=#stay", LIST_MARKER)
    else:
        add("List Marker", "AfterListMarkerInQuote" if in_quote else "AfterListMarker", LIST_MARKER)
    # Kate ignores a zero-length match even with lookAhead, so this one eats the pipe.
    add("Table Pipe", f"{table_prefix(depth)}TableRow", r"\|", lookAhead="true")


# An info string that holds a backtick makes the line no opener (C2-B-118).
# `into` prefixes the contexts of a fence in an item.
def fence_openers(w, langs, into="", own=""):
    where = {} if into else {"firstNonSpace": "true"}

    def go(context):
        return into + context

    w(rule("RegExpr", attribute="Fence", context=go("RawFence"),
           String=own + r"(`{3,}) ?=[A-Za-z]\w*\s*$", beginRegion="fence", **where))
    if "php" in langs:
        words = word_alt(langs["php"]["words"])
        for n in PHP_FENCE_LENGTHS:
            w(rule("RegExpr", attribute="Fence", context=go(f"FencePhp{n}"),
                   String=own + rf"(`{{{n}}}(?!`))(?=[^`]*$)( ?(?:{words}){INFO_END}{FENCE_HEAD})", beginRegion="fence", **where))
    for lang, spec in langs.items():
        w(rule("RegExpr", attribute="Fence", context=go(f"Fence_{lang}"),
               String=own + rf"(`{{3,}})(?=[^`]*$)( ?(?:{word_alt(spec['words'])}){INFO_END}{FENCE_HEAD})",
               beginRegion="fence", **where))
    w(rule("RegExpr", attribute="Fence", context=go("FenceGeneric"),
           String=own + rf"(`{{3,}})(?=[^`]*$)({FENCE_HEAD_ANY})", beginRegion="fence", **where))


def metadata_openers(w, metadata, opener):
    for fmt, _ctx in metadata:
        w(rule("RegExpr", attribute="Frontmatter Marker", context=f"Meta_{fmt}",
               String=rf"{opener}{fmt}[ \t]*$", beginRegion="frontmatter"))


def fence_head_attrs(w, item=""):
    ticks, head, none = ("%2", "%3", "%4") if item else ("%1", "%2", "%3")
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=rf"(?<={ticks}{head})(?=\{{){none}{FENCE_ATTRS}", dynamic="true"))


def item_openers(w, div=""):
    w(rule("RegExpr", attribute="Normal Text", context=f"{div}Item", String=marker_indent("") + LIST_MARKER, firstNonSpace="true", lookAhead="true"))
    w(rule("RegExpr", attribute="Normal Text", context=f"{div}IndentedItem", String=LIST_MARKER, firstNonSpace="true", lookAhead="true"))


def comment_rules(w):
    w(rule("RegExpr", attribute="Comment", context="CommentBlock",
           String=r"(%{3,}).*$", firstNonSpace="true", beginRegion="comment"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))


def text_in_container(w):
    """A container reads a metadata opener and a definition (C2-B-081) as text, so these rules come before Blocks."""
    w(rule("RegExpr", attribute="Normal Text", context="Paragraph", String=LINK_DEFINITION, firstNonSpace="true", lookAhead="true"))
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=ATTR_RUN + r"[ \t]*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Definition Marker", context="DivDefList", String=r"::(?= )", firstNonSpace="true", lookAhead="true"))


def build():
    langs = fence_languages()
    contexts = kate_contexts()
    metadata = tuple((fmt, contexts[fmt]) for fmt in ("yaml", "toml", "json"))
    lines = []
    w = lines.append

    w('<?xml version="1.0" encoding="UTF-8"?>')
    w("<!DOCTYPE language>")
    w("<!-- Generated by tools/generate.py. Do not edit by hand. -->")
    w(f'<language name="Carve" section="Markup" version="{VERSION}" kateversion="5.79" '
      'extensions="*.crv" mimetype="text/x-carve" casesensitive="1" '
      'author="markup-carve" license="MIT">')
    w("  <highlighting>")
    w("    <contexts>")

    # Only line 1 may open frontmatter, so Start hands every other line to Normal.
    w('      <context name="Start" attribute="Normal Text" lineEndContext="Normal" '
      'fallthroughContext="Normal">')
    for fmt, _ctx in metadata:
        w(rule("RegExpr", attribute="Frontmatter Marker", context=f"Frontmatter_{fmt}",
               String=rf"^--- ?{fmt}[ \t]*$", beginRegion="frontmatter"))
    w(rule("RegExpr", attribute="Frontmatter Marker", context="Frontmatter",
           String=r"^---\s*$", beginRegion="frontmatter"))
    w(rule("RegExpr", attribute="Frontmatter Marker", context="FrontmatterPlain",
           String=r"^--- ?[A-Za-z0-9]+[ \t]*$", beginRegion="frontmatter"))
    w("      </context>")
    for name, ctx in (("Frontmatter", contexts["yaml"]),
                      *((f"Frontmatter_{fmt}", embed) for fmt, embed in metadata),
                      ("FrontmatterPlain", None)):
        w(f'      <context name="{name}" attribute="Frontmatter" lineEndContext="#stay">')
        w(rule("RegExpr", attribute="Frontmatter Marker", context="#pop!Normal",
               String=r"^---\s*$", endRegion="frontmatter"))
        if ctx:
            w(rule("IncludeRules", context=ctx, includeAttrib="true"))
        w("      </context>")

    # Only the top level and a div there have items; other contexts include Blocks. In a div a
    # metadata opener is text (C2-B-232), so no blank or attribute line leads to AfterBlank.
    w('      <context name="Normal" attribute="Normal Text" lineEndContext="#stay" lineEmptyContext="AfterBlank">')
    w(rule("RegExpr", attribute="Normal Text", context="AfterBlank", String=r"[ \t]+$", column="0"))
    item_openers(w)
    w(rule("RegExpr", attribute="Div", context="Div", String=r"(?=(:{3,}))(:{3,})" + PLAIN_DIV, firstNonSpace="true"))
    w(rule("IncludeRules", context="Blocks"))
    w("      </context>")
    # %1 is the div's own colon run, %2 the shortest one of it and the divs around it: a bare run
    # closes the innermost div it is long enough for (C2-B-125).
    w('      <context name="Div" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="DivLine", String="(?<=:::)[ A-Za-z0-9_-]", lookAhead="true"))
    w(rule("RegExpr", attribute="Div", context="#pop", String=r"%1:*[ \t]*$", firstNonSpace="true", dynamic="true"))
    w(rule("RegExpr", attribute="Div", context="#pop", String=r"%2:*[ \t]*$", firstNonSpace="true", lookAhead="true", dynamic="true"))
    text_in_container(w)
    item_openers(w, "Div")
    w(rule("RegExpr", attribute="Div", context="Div", String=r"(:{3,})(?<=(%2))" + PLAIN_DIV, firstNonSpace="true", dynamic="true"))
    w(rule("RegExpr", attribute="Div", context="Div", String=r"(?=(:{3,}))(:{3,})" + PLAIN_DIV, firstNonSpace="true"))
    w(rule("IncludeRules", context="Blocks"))
    w("      </context>")
    # Metadata opens after a blank line or an attribute line (C2-B-232), and ends every item it stands
    # below. This context reads the first `-`, which no other one reads alone, so that the items can
    # pop one by one before Blocks reads the rest.
    w('      <context name="AfterBlank" attribute="Normal Text" lineEndContext="#stay" fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Normal Text", context="#stay", String=r"[ \t]+(?=$|%%(?!%))", column="0"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Frontmatter Marker", context="#pop",
           String=rf"-(?=-- ?(?:{'|'.join(fmt for fmt, _ctx in metadata)})[ \t]*$)", column="0"))
    w("      </context>")
    # An item lasts until a line that is not indented past its marker; a deeper marker opens an item
    # on top of it. Behind a tab the column is unknown: such an item, and a fence in it, last until
    # a line at column 0, but next to its marker the fence may be a block of its own.
    for div, name in itertools.product(("", "Div"), ("Item", "IndentedItem")):
        blank = "#stay" if div else "AfterBlank"
        w(f'      <context name="{div}{name}" attribute="Normal Text" lineEndContext="#stay" lineEmptyContext="{blank}">')
        if div:
            text_in_container(w)
        else:
            w(rule("RegExpr", attribute="Normal Text", context="AfterBlank", String=r"[ \t]+$", column="0"))
            w(rule("RegExpr", attribute="Normal Text", context="#pop", String="(?<=^-)--", lookAhead="true"))
        if name == "Item":
            w(rule("RegExpr", attribute="Normal Text", context="#pop", String=rf"(?<!%1)(?<!\t)[^ \t]|(?<=^%1)(?!{LIST_MARKER})[^ \t]",
                   firstNonSpace="true", lookAhead="true", dynamic="true"))
            w(rule("RegExpr", attribute="Normal Text", context=f"{div}Item", String=marker_indent("%1", 1) + LIST_MARKER,
                   firstNonSpace="true", lookAhead="true", dynamic="true"))
            for gap in FENCE_GAPS:
                w(rule("RegExpr", attribute="Normal Text", context=f"ItemFenceOpen{gap}", String=rf"(?<=^%1 {{{gap}}}){FENCE_LINE}",
                       firstNonSpace="true", lookAhead="true", dynamic="true"))
            w(rule("RegExpr", attribute="Normal Text", context="ItemFenceOpen", String=r"(?<=[ \t])" + FENCE_LINE,
                   firstNonSpace="true", lookAhead="true"))
        else:
            w(rule("RegExpr", attribute="Normal Text", context="#pop", String=rf"^(?!{LIST_MARKER})[^ \t]", lookAhead="true"))
            w(rule("RegExpr", attribute="Normal Text", context=f"#pop!{div}Item", String=marker_indent("") + LIST_MARKER, firstNonSpace="true", lookAhead="true"))
        w(rule("IncludeRules", context="Blocks"))
        w("      </context>")
    for gap in ("", *FENCE_GAPS):
        w(f'      <context name="ItemFenceOpen{gap}" attribute="Normal Text" lineEndContext="#pop" fallthroughContext="#pop">')
        fence_openers(w, langs, "#pop!Item", f"(?|{marker_indent('', behind=f'.{{{gap}}}')}|())" if gap else "()")
        w("      </context>")

    w('      <context name="Blocks" attribute="Normal Text" lineEndContext="#stay">')
    comment_rules(w)
    metadata_openers(w, metadata, "(?<=^-)-- ?")
    fence_openers(w, langs)
    block_rules(w, 0)
    w(rule("RegExpr", attribute="Normal Text", context="ImageLine", String=CAPTIONED_LINE,
           firstNonSpace="true", lookAhead="true"))
    # An indented paragraph sits in an item, where a list marker continues the list.
    w(rule("RegExpr", attribute="Normal Text", context="ListParagraph", String=r"(?<=[ \t])\S",
           firstNonSpace="true", lookAhead="true"))
    w(rule("RegExpr", attribute="Normal Text", context="Paragraph", String=r"\S",
           firstNonSpace="true", lookAhead="true"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    # After a quote's `>`: more `>` (counted), then a block that may sit in a quote.
    for d in range(1, MAX_QUOTE_DEPTH + 1):
        deeper = min(d + 1, MAX_QUOTE_DEPTH)
        w(f'      <context name="QuoteMarks{d}" attribute="Normal Text" lineEndContext="#pop" '
          f'fallthroughContext="#pop!QuoteBody{d}">')
        w(rule("DetectSpaces", attribute="Normal Text"))
        w(rule("RegExpr", attribute="Quote Marker", context=f"#pop!QuoteMarks{deeper}", String=r">(?= |$)"))
        w("      </context>")
        w(f'      <context name="QuoteBody{d}" attribute="Normal Text" lineEndContext="#pop" '
          'fallthroughContext="#pop!QuotedBlockOpen">')
        block_rules(w, d)
        w(rule("RegExpr", attribute="Normal Text", context="#pop!QuoteInline", String="%%", lookAhead="true"))
        w("      </context>")
    # A fence in a quote is plain code: an embedded language would read the marks. It ends with the
    # quote and with the item that the quote, or the fence in it, stands in. In a line block it is text.
    w('      <context name="QuotedBlockOpen" attribute="Normal Text" lineEndContext="#pop" fallthroughContext="#pop!QuoteInline">')
    w(rule("RegExpr", attribute="Fence", context="#pop!QuotedFence", String=behind(QUOTED_FENCE_OWNER) + r"(`{3,})(?=[^`]*$).*$", beginRegion="fence"))
    w(rule("RegExpr", attribute="Div", context="#pop!QuotedLineBlock", String=behind(QUOTED_FENCE_OWNER) + f"(:{{3,}})(?={LINE_BLOCK_DIV})"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop!QuoteText", String=behind(QUOTED_TEXT_OWNER) + ".", lookAhead="true"))
    w("      </context>")
    # Below text a deeper quote mark, or one left of the quote, opens no quote (C2-B-024), so nothing behind it opens a block.
    w('      <context name="QuoteText" attribute="Normal Text" lineEndContext="#stay" lineEmptyContext="#pop" dynamic="true">')
    w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r"(?:%1%2[ \t]*%3 +|(?!%1%2)[ \t]*)>(?: +>)*(?= |$)", column="0", dynamic="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#stay", String=r"(?!%1%2)\^ ", column="0", dynamic="true"))
    w(rule("RegExpr", attribute="Normal Text", context="AfterQuoteLine", String=".", column="0", lookAhead="true"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    for name, sign, attribute in (("QuotedFence", "`", "Code"), ("QuotedLineBlock", ":", "Normal Text")):
        region = {"endRegion": "fence"} if name == "QuotedFence" else {}
        w(f'      <context name="{name}" attribute="{attribute}" lineEndContext="#stay" lineEmptyContext="#pop" dynamic="true">')
        w(rule("RegExpr", attribute="Quote Marker", context=f"#pop!{name}Close",
               String=rf"%1%2[ \t]*%3(?= %4%5[ \t]*%6{sign}*[ \t]*$)", column="0", dynamic="true", **region))
        w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r"%1%2[ \t]*%3(?= %4%5|[ \t]*$)", column="0", dynamic="true"))
        w(rule("RegExpr", attribute="Normal Text", context="AfterQuoteLine", String=r".", column="0", lookAhead="true"))
        if name == "QuotedLineBlock":
            w(rule("RegExpr", attribute="Div Name", context="#stay", String="(?<=:)" + LINE_BLOCK_DIV))
            w(rule("IncludeRules", context="Inline"))
        w("      </context>")
    for name, attribute in (("QuotedFenceClose", "Fence"), ("QuotedLineBlockClose", "Div")):
        w(f'      <context name="{name}" attribute="{attribute}" lineEndContext="AfterQuoteLine">')
        w(rule("DetectSpaces", attribute="Normal Text"))
        w("      </context>")
    w('      <context name="QuoteInline" attribute="Normal Text" lineEndContext="AfterQuoteLine">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    # Below a quote's text line: a caption (C2-B-018), or anything else goes on.
    w('      <context name="AfterQuoteLine" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop#pop" fallthroughContext="#pop#pop">')
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
    w(rule("RegExpr", attribute="Caption Marker", context="#pop#pop!Caption", String=r"\^(?= )", firstNonSpace="true"))
    w("      </context>")
    w('      <context name="PlainLine" attribute="Normal Text" lineEndContext="#pop"/>')

    w('      <context name="CommentBlock" attribute="Comment" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Comment", context="#pop",
           String=r"^\s*%1%*\s*$", dynamic="true", endRegion="comment"))
    w(rule("DetectSpaces", attribute="Comment"))
    w(rule("IncludeRules", context="##Comments"))
    w("      </context>")

    for fmt, ctx in metadata:
        w(f'      <context name="Meta_{fmt}" attribute="Frontmatter" lineEndContext="#stay">')
        w(rule("RegExpr", attribute="Frontmatter Marker", context="#pop",
               String=r"^---\s*$", endRegion="frontmatter"))
        w(rule("IncludeRules", context=ctx, includeAttrib="true"))
        w("      </context>")

    for item in ("", "Item"):
        leave = [rule("RegExpr", attribute="Normal Text", context="#pop", String=LEAVE_ITEM, firstNonSpace="true", lookAhead="true", dynamic="true")] if item else []
        close = ITEM_FENCE_CLOSE if item else FENCE_CLOSE
        for name, after in (("RawFence", "#pop"), ("FenceGeneric", f"#pop!{item}AfterFence")):
            w(f'      <context name="{item}{name}" attribute="Code" lineEndContext="#stay" dynamic="true">')
            lines.extend(leave)
            w(rule("RegExpr", attribute="Fence", context=after, String=close,
                   firstNonSpace="true", dynamic="true", endRegion="fence"))
            if name == "FenceGeneric":
                fence_head_attrs(w, item)
            w("      </context>")
        for lang, spec in langs.items():
            w(f'      <context name="{item}Fence_{lang}" attribute="Code" lineEndContext="#stay" dynamic="true">')
            lines.extend(leave)
            w(rule("RegExpr", attribute="Fence", context=f"#pop!{item}AfterFence", String=close,
                   firstNonSpace="true", dynamic="true", endRegion="fence"))
            fence_head_attrs(w, item)
            for kind, attrs in FENCE_EXTRA.get(lang, []):
                w(rule(kind, **{"context": "#stay", **attrs}))
            if spec["context"] == "self":
                metadata_openers(w, metadata, "^---")
                w(rule("IncludeRules", context="Blocks"))
            else:
                w(rule("IncludeRules", context=spec["context"], includeAttrib="true"))
            w("      </context>")
    # The line below a closed code fence may be its caption.
    w('      <context name="AfterFence" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop" fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    w(rule("RegExpr", attribute="Caption Marker", context="#pop!Caption", String=r"\^(?= )", firstNonSpace="true"))
    w("      </context>")
    # A figure group can also sit in embedded Carve, where no item is below it.
    for name in ("ItemAfterFence", "ItemAfterGroup"):
        w(f'      <context name="{name}" attribute="Normal Text" lineEndContext="#stay" '
          'lineEmptyContext="#pop" fallthroughContext="#pop">')
        w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
        w(rule("DetectSpaces", attribute="Normal Text"))
        w(rule("RegExpr", attribute="Caption Marker", context="#pop!Caption", String=r"(?<=[ \t])\^(?= )",
               firstNonSpace="true"))
        w("      </context>")

    for item in ("", "Item") if "php" in langs else ():
        leave = [rule("RegExpr", attribute="Normal Text", context="#pop", String=LEAVE_ITEM, firstNonSpace="true", lookAhead="true", dynamic="true")] if item else []
        for n in PHP_FENCE_LENGTHS:
            ticks = rf"`{{{n},}}\s*$"
            w(f'      <context name="{item}FencePhp{n}" attribute="Code" lineEndContext="#stay" dynamic="true">')
            lines.extend(leave)
            w(rule("RegExpr", attribute="Fence", context=f"#pop!{item}AfterFence", String=(OWNED if item else INDENT) + ticks,
                   firstNonSpace="true", endRegion="fence", **({"dynamic": "true"} if item else {})))
            fence_head_attrs(w, item)
            w(rule("RegExpr", attribute="Embedded Keyword", context="#stay", String=r"<\?(?:php\b|=)?"))
            w(rule("StringDetect", attribute="Embedded Keyword", context=f"{item}FencePhpHtml{n}", String="?>"))
            w(rule("IncludeRules", context=langs["php"]["context"], includeAttrib="true"))
            w("      </context>")
            w(f'      <context name="{item}FencePhpHtml{n}" attribute="Code" lineEndContext="#stay">')
            if item:
                # `?>` cannot pass the item's indent on, so only a line at column 0 ends the fence here.
                w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"^[^ \t]", lookAhead="true"))
            w(rule("RegExpr", attribute="Fence", context="#pop", String=INDENT + ticks, firstNonSpace="true", lookAhead="true"))
            w(rule("RegExpr", attribute="Embedded Keyword", context="#pop", String=r"<\?(?:php\b|=)?"))
            w(rule("IncludeRules", context="##HTML", includeAttrib="true"))
            w("      </context>")

    w('      <context name="Heading" attribute="Heading" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    for column in LABEL_COLUMNS:
        w(f'      <context name="Heading{column}" attribute="Heading" lineEndContext="AfterHeading{column}">')
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")
        w(f'      <context name="AfterHeading{column}" attribute="Normal Text" lineEndContext="#stay" '
          'lineEmptyContext="#pop#pop" fallthroughContext="#pop#pop">')
        w(rule("RegExpr", attribute="Normal Text", context="#pop", String=rf" {{{column + 1},}}>", column="0", lookAhead="true"))
        w("      </context>")

    title_contexts(w)

    w('      <context name="FigureGroup" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="#pop!AfterFence", String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r"[ \t]*>(?=[ \t]*(?:\{|$))"))
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"[ \t]*figure(?=[ \t]*(?:\{|$))"))
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=r"[ \t]*\{[^{}]+\}"))
    w(rule("RegExpr", attribute="Quote Marker", context="NestedDiv",
           String=r"(:{3,})(?= +>[ \t]*(?:\{[^{}]+\}[ \t]*)*$)", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Div", context="NestedDiv", String=rf"({DIV_OPEN})(?!{LINE_BLOCK_DIV})(?=[ \t]*\S)", firstNonSpace="true"))
    text_in_container(w)
    w(rule("IncludeRules", context="Blocks"))
    w("      </context>")
    w('      <context name="ItemFigureGroup" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"^[^ \t]", lookAhead="true"))
    w(rule("RegExpr", attribute="Div", context="#pop!ItemAfterGroup",
           String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("IncludeRules", context="Blocks"))
    w("      </context>")
    for depth in range(1, MAX_QUOTE_DEPTH + 1):
        close = rf"^\s*(?:>\s*){{{depth}}}%1:*[ \t]*$"
        w(f'      <context name="QuotedFigureGroup{depth}" attribute="Normal Text" '
          'lineEndContext="#stay" dynamic="true">')
        w(rule("RegExpr", attribute="Quote Marker", context="#pop!QuotedFigureClose",
               String=close, dynamic="true", lookAhead="true"))
        w(rule("IncludeRules", context="Blocks"))
        w("      </context>")
    w('      <context name="QuotedFigureClose" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r"^\s*(?:>\s*)+"))
    w(rule("RegExpr", attribute="Div", context="#pop!AfterFence", String=r":{3,}[ \t]*$"))
    w("      </context>")
    w('      <context name="NestedDiv" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="#pop", String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("RegExpr", attribute="Quote Marker", context="NestedDiv",
           String=r"(:{3,})(?= +>[ \t]*(?:\{[^{}]+\}[ \t]*)*$)", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Div", context="NestedDiv", String=rf"({DIV_OPEN})(?!{LINE_BLOCK_DIV})(?=[ \t]*\S)", firstNonSpace="true"))
    text_in_container(w)
    w(rule("IncludeRules", context="Blocks"))
    w("      </context>")
    w('      <context name="LineBlock" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="#pop", String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"[ \t]*[|\\][ \t]*$"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w('      <context name="ItemLineBlock" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"^[^ \t]", lookAhead="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=LEAVE_ITEM_TEXT, firstNonSpace="true", lookAhead="true", dynamic="true"))
    comment_rules(w)
    w(rule("RegExpr", attribute="Div", context="#pop", String=r"^\s*%2:*[ \t]*$", dynamic="true"))
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"[ \t]*[|\\][ \t]*$"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w('      <context name="RefDefTail" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("DetectSpaces", attribute="Normal Text"))
    w(rule("RegExpr", attribute="URL", context="#pop!RefDefRest", String=r"[^ \t]+"))
    w("      </context>")
    w('      <context name="RefDefRest" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("DetectSpaces", attribute="Normal Text"))
    w(rule("RegExpr", attribute="Link Title", context="#stay", String=r""""[^"]*"|'[^']*'"""))
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=r"\{[^}]*\}"))
    w("      </context>")
    w('      <context name="InlineLine" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    # A description list lasts across blank lines while `::` or `:` lines follow;
    # a marker-less line right below a description is its lazy continuation.
    for div, after in (("", "!AfterBlank"), ("Div", "")):
        w(f'      <context name="{div}DefList" attribute="Normal Text" lineEndContext="#stay" '
          f'lineEmptyContext="{div}DefListGap">')
        w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Normal Text", context=f"{div}DefListGap", String=r"[ \t]+$", column="0"))
        w(rule("RegExpr", attribute="Definition Marker", context=f"{div}Term", String=r"::(?= )", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Definition Marker", context="#stay", String=r":(?= )", firstNonSpace="true"))
        # Interrupters (C2-B-014, -019, -200) hand the line back to Normal. A list
        # marker is no interrupter here (C2-B-022): it stays a lazy line.
        w(rule("RegExpr", attribute="Normal Text", context="#pop", firstNonSpace="true", lookAhead="true",
               String=INTERRUPTER))
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")
        w(f'      <context name="{div}DefListGap" attribute="Normal Text" lineEndContext="#stay" '
          f'lineEmptyContext="#stay" fallthroughContext="#pop#pop{after}">')
        w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Normal Text", context="#stay", String=r"[ \t]+$", column="0"))
        w(rule("DetectSpaces", attribute="Normal Text"))
        w(rule("RegExpr", attribute="Definition Marker", context="#pop", String=r"::?(?= )",
               firstNonSpace="true", lookAhead="true"))
        w("      </context>")

        w(f'      <context name="{div}Term" attribute="Term" lineEndContext="{div}AfterTerm">')
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")
        # Below Term and DefList: a marker goes back to DefList, a gap to DefListGap,
        # anything else ends the list.
        w(f'      <context name="{div}AfterTerm" attribute="Normal Text" lineEndContext="#stay" '
          f'lineEmptyContext="#pop#pop!{div}DefListGap" fallthroughContext="#pop#pop#pop">')
        w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Normal Text", context=f"#pop#pop!{div}DefListGap", String=r"[ \t]+$", column="0"))
        w(rule("DetectSpaces", attribute="Normal Text"))
        w(rule("RegExpr", attribute="Definition Marker", context="#pop#pop", String=r"::?(?= )",
               firstNonSpace="true", lookAhead="true"))
        w(rule("RegExpr", attribute="Term", context="#pop", String=r"(?<=[ \t])\S", firstNonSpace="true",
               lookAhead="true"))
        w("      </context>")

    w('      <context name="QuotedTerm" attribute="Term" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    # Every line of an open paragraph that is no interrupter is a lazy line of it
    # (C2-B-012), so `text` then `- x` or `= H` is one paragraph.
    w('      <context name="Paragraph" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=INTERRUPTER,
           firstNonSpace="true", lookAhead="true"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    # The line after an image or display math line may be its caption.
    w('      <context name="ImageLine" attribute="Normal Text" lineEndContext="AfterImageLine">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w('      <context name="AfterImageLine" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop#pop" fallthroughContext="#pop#pop!Paragraph">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Caption Marker", context="#pop#pop!Caption", String=r"\^(?= )",
           firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    w("      </context>")
    # An item's paragraph: a list marker continues the list (C2-B-015).
    w('      <context name="ListParagraph" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=INTERRUPTER + "|" + LIST_MARKER,
           firstNonSpace="true", lookAhead="true"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    # After a list marker (and a task box) the item's first block may open (C2-B-229).
    w('      <context name="AfterListMarker" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop!ListParagraph">')
    w(rule("RegExpr", attribute="Task", context="#stay", String=r" \[[ xX_/!\->?]\](?= [ \t]*\S)"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    for gap in FENCE_GAPS:
        w(rule("RegExpr", attribute="Normal Text", context=f"#pop!ItemFenceOpen{gap}", lookAhead="true",
               String=marker_indent("", behind=f"[^ \\t].{{{gap - 1}}}") + FENCE_LINE))
    w(rule("RegExpr", attribute="Normal Text", context="#pop!ItemFenceOpen", String=FENCE_LINE, lookAhead="true"))
    block_rules(w, 0, chain=True)
    w("      </context>")
    w('      <context name="AfterListMarkerInQuote" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop!QuotedBlockOpen">')
    # These are no text: the line below them may open a quote.
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r" +(?=(?:#{1,6}|={1,6}|>) |[|%{]|:::|\*{3,}[ \t]*$)", lookAhead="true"))
    w(rule("RegExpr", attribute="Task", context="#stay", String=r" \[[ xX_/!\->?]\](?= [ \t]*\S)"))
    w(rule("RegExpr", attribute="Normal Text", context="#stay", String=rf" +(?={LIST_MARKER}|{FENCE_LINE})"))
    w(rule("RegExpr", attribute="List Marker", context="#stay", String=r"(?<= )" + LIST_MARKER))
    w(rule("RegExpr", attribute="Normal Text", context="#pop!QuotedBlockOpen", String=r"(?<= )" + FENCE_LINE, lookAhead="true"))
    w("      </context>")

    # A lineEndContext that pops (`#pop!X`, `#pop#pop`) leaves the pushed context
    # unused in KSyntaxHighlighting 6.32, so the row stays below AfterTableRow and
    # AfterTableRow's fallthrough drops both. A table in a quote gets its own family:
    # a continuation row (C2-B-175) must stand in the same container as its row.
    for d in range(0, MAX_QUOTE_DEPTH + 1):
        q = table_prefix(d)
        w(f'      <context name="{q}TableRow" attribute="Normal Text" lineEndContext="{q}AfterTableRow">')
        # The closing pipe opens no cell, so the row's own line end is the one that runs.
        w(rule("RegExpr", attribute="Table Pipe", context="#stay", String=r"\|(?=" + ROW_TAIL + ")"))
        w(rule("RegExpr", attribute="Attribute", context="#stay", String=" ?" + ATTR_RUN))
        w(rule("RegExpr", attribute="Comment", context="#stay", String=ROW_COMMENT))
        w(rule("RegExpr", attribute="Table Pipe", context="TableHeaderCell", String=r"\|=(?=[ \t{<>?~|]|$)"))
        w(rule("DetectChar", attribute="Table Pipe", context="TableCell", char="|"))
        w("      </context>")
        w(f'      <context name="{q}AfterTableRow" attribute="Normal Text" lineEndContext="#stay" '
          'lineEmptyContext="#pop#pop" fallthroughContext="#pop#pop">')
        w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"[ \t]+$", column="0", lookAhead="true"))
        w(rule("DetectSpaces", attribute="Normal Text"))
        if d:
            w(rule("RegExpr", attribute="Quote Marker", context=f"#pop#pop!{q}Continuation",
                   String=rf">(?=(?: +>){{{d - 1}}} +\+.*\|[ \t]*$)", firstNonSpace="true"))
        else:
            w(rule("RegExpr", attribute="Table Pipe", context="#pop#pop!TableContinuation",
                   String=r"\+(?=.*\|[ \t]*$)", firstNonSpace="true"))
            w(rule("RegExpr", attribute="Caption Marker", context="#pop#pop!Caption",
                   String=r"\^(?= )", firstNonSpace="true"))
        w("      </context>")
        # A continuation adds plain content to the cells above: no header, span or attribute.
        w(f'      <context name="{q}TableContinuation" attribute="Normal Text" lineEndContext="{q}AfterTableRow">')
        w(rule("DetectChar", attribute="Table Pipe", context="#stay", char="|"))
        w(rule("IncludeRules", context="CellInline"))
        w("      </context>")
        if d:
            w(f'      <context name="{q}Continuation" attribute="Normal Text" lineEndContext="#pop">')
            w(rule("DetectSpaces", attribute="Normal Text"))
            w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r">(?= |$)"))
            w(rule("DetectChar", attribute="Table Pipe", context=f"#pop!{q}TableContinuation", char="+"))
            w("      </context>")
    for name, attr in (("TableHeaderCell", "Table Header"), ("TableCell", "Normal Text")):
        w(f'      <context name="{name}" attribute="{attr}" lineEndContext="#pop">')
        w(rule("DetectChar", attribute="Table Pipe", context="#pop", char="|", lookAhead="true"))
        w(rule("RegExpr", attribute="Attribute", context="CellAfterPrefix", String=r"(?<=\||\|=)(?:\{[^{}|]*\})+"))
        w(rule("RegExpr", attribute="Span Mark", context="#stay", String=r"(?<=\||\|=)[ \t]*[<^][ \t]*(?=\|)"))
        w(rule("IncludeRules", context="CellInline"))
        w("      </context>")

    w('      <context name="CellAfterPrefix" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Span Mark", context="#pop", String=r"[ \t]*[<^][ \t]*(?=\|)"))
    w("      </context>")

    w('      <context name="Caption" attribute="Caption" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    inline_contexts(w)
    cell_contexts(w)

    w("    </contexts>")
    w("    <itemDatas>")
    for name, ds, extra, spell in STYLES:
        w(f'      <itemData name="{name}" defStyleNum="{ds}"{extra} '
          f'spellChecking="{"true" if spell else "false"}"/>')
    w("    </itemDatas>")
    w("  </highlighting>")
    w("  <general>")
    w("    <comments>")
    w('      <comment name="singleLine" start="%%" position="afterwhitespace"/>')
    w('      <comment name="multiLine" start="{%" end="%}"/>')
    w("    </comments>")
    w('    <keywords casesensitive="1"/>')
    w("  </general>")
    w("</language>")
    return "\n".join(lines) + "\n"


def main():
    text = build()
    if "--check" in sys.argv[1:]:
        if OUT.read_text(encoding="utf-8") != text:
            sys.exit("carve.xml is out of date: run tools/generate.py")
        print("carve.xml is up to date")
        return
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
