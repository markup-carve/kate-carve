#!/usr/bin/env python3
"""Generate carve.xml, the KSyntaxHighlighting definition for Carve 0.2.

Usage: tools/generate.py [--check]
"""
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "carve.xml"
VERSION = 1


def a(value):
    return quoteattr(str(value))


def rule(kind, **kw):
    attrs = " ".join(f"{k}={a(v)}" for k, v in kw.items())
    return f"        <{kind} {attrs}/>"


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


SIGIL = r"(?<![\p{L}\p{N}])"
RUN_FREE = r"(?=[A-Za-z0-9_.-]*+(?![\p{L}\p{N}\p{M}]))"
# C2-I-092: dot-joined runs holding a letter, no trailing dot or hyphen, not glued to a letter.
NAME = r"(?=[\w.-]*[A-Za-z])[A-Za-z0-9_-](?:[A-Za-z0-9_-]|\.(?=[A-Za-z0-9_]))*(?<!-)(?![\p{L}\p{N}\p{M}])"

PAIRED = r"(?=(\[(?:[^\[\]\n\\]|\\.|(?1))*\]))"

BRACED = (
    ("Underline", "{_", "_}"), ("Strike", "{~", "~}"), ("Highlight", "{=", "=}"),
    ("Superscript", "{^", "^}"), ("Subscript", "{,", ",}"),
    ("Emphasis", "{/", "/}"), ("Strong", "{*", "*}"),
)
# A code span opens only at the start of a whole run: escapes are consumed before the code
# rule, and a run it cannot open is consumed whole right after it (in the context's color).
UNMATCHED_RUN = r"`+"
# Inside a code span a backslash is literal, so a backtick after one can still close it.
SPAN_CHAR = r'\\[^`]|\\(?=`)'
# A style lookahead skips a code span whole and takes an unmatched run as text; atomic, so
# it never finds its closer inside a span.
CODE_SKIP = r"(?>(?<skip>`++)(?:(?!(?<!`)\k<skip>(?!`)).)*(?<!`)\k<skip>(?!`)|`++)"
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
_ATTR_PART = (r"""(?:[.#][-0-9A-Za-z_]+|:(?:[0-9A-Za-z]+(?:-[0-9A-Za-z]+)*)?"""
              r"""|[A-Za-z_][-0-9A-Za-z_]*=(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^\t "'\\|}]+)"""
              r"""|[A-Za-z][-0-9A-Za-z_]*)""")
FENCE_ATTRS = rf"(?:\{{ *{_ATTR_PART}(?: +{_ATTR_PART})* *\}})+[ \t]*$"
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
FENCE_CLOSE = r"^\s*%1`*\s*$"
# A php fence switches to HTML after `?>`. That context cannot inherit the opener's
# length (Kate passes captures only to the context a rule enters), so php fences
# get one context family per opener length; longer fences keep plain PHP.
PHP_FENCE_LENGTHS = range(3, 10)
# Quote depth is counted up to this; a continuation row must match its row's depth.
MAX_QUOTE_DEPTH = 6
# C2-B-014, -019, -200: the lines that end a paragraph without a blank line.
INTERRUPTER = r"`{3,}(?=[^`]*$)|:{3,}|%{3,}|\||\*{3,}[ \t]*$"
# C2-B-197, -198: a paragraph of one image or display math line takes a caption.
CAPTIONED_LINE = (r"(?:!(?<alt>\[(?:[^\[\]\\]|\\.|(?&alt))*\])"
                  r"(?:(?<dst>\((?:[^()\\]|\\.|(?&dst))*\))|\[[^\]]+\]|(?<=[^\s\[]\])\[\])"
                  r"|\$\$(?<ticks>`+)[^`].*?\k<ticks>)(?:\{[^{}]*\})*[ \t]*$")

STYLES = [
    ("Normal Text", "dsNormal", "", True),
    ("Heading", "dsFunction", ' bold="1"', True),
    ("Heading Marker", "dsFunction", ' bold="1"', False),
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

    add("Heading Marker", "Heading", r"(?:#{1,6}|={1,6})(?= [ \t]*\S)")
    add("Thematic Break", "#stay", r"\*{3,}[ \t]*$")
    # Of the divs only a figure group and a quote (`::: >`) take a caption (C2-B-147).
    quote_context = f"QuotedFigureGroup{depth}" if in_quote else "ItemFigureGroup" if chain else "FigureGroup"
    add("Quote Marker", quote_context,
        r"(:{3,})(?=[ \t]*>[ \t]*(?:\{[^{}]+\}[ \t]*)*$)")
    if anchored:
        add("Div", "FigureGroup", r"(:{3,})(?=[ \t]*figure[ \t]*(?:\{[^{}]+\}[ \t]*)*$)")
        add("Div", "#stay", r":{3,}[ \t]*$")
        add("Div", "LineBlock", r"(:{3,})(?=[ \t]*[|\\][ \t]*$)")
    add("Div", "DivLine", r":{3,}")
    add("Attribute", "#stay", r"(?:\{[#.a-zA-Z%][^{}]*\})+[ \t]*$")
    if anchored:
        add("Footnote", "InlineLine", r"\[\^[^\]\s]+\]:")
        add("Abbreviation", "PlainLine", r"\*\[[A-Za-z0-9]+\]:(?= \S)")
        add("Snippet", "InlineLine", r"\{\$[A-Za-z0-9_-]+\}:(?= )")
        add("Reference", "RefDefTail", r"\[[^\]]+\]:(?=\s)")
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
def fence_openers(w, langs, anchored):
    where = {"firstNonSpace": "true"} if anchored else {}

    def go(context):
        return context if anchored else f"Item{context}"

    w(rule("RegExpr", attribute="Fence", context=go("RawFence"),
           String=r"(`{3,})=[A-Za-z]\w*\s*$", beginRegion="fence", **where))
    if "php" in langs and anchored:
        words = word_alt(langs["php"]["words"])
        for n in PHP_FENCE_LENGTHS:
            w(rule("RegExpr", attribute="Fence", context=go(f"FencePhp{n}"),
                   String=rf"(`{{{n}}}(?!`))(?=[^`]*$)((?:{words}){INFO_END}{FENCE_HEAD})", beginRegion="fence", **where))
    for lang, spec in langs.items():
        w(rule("RegExpr", attribute="Fence", context=go(f"Fence_{lang}"),
               String=rf"(`{{3,}})(?=[^`]*$)((?:{word_alt(spec['words'])}){INFO_END}{FENCE_HEAD})",
               beginRegion="fence", **where))
    w(rule("RegExpr", attribute="Fence", context=go("FenceGeneric"),
           String=rf"(`{{3,}})(?=[^`]*$)({FENCE_HEAD_ANY})", beginRegion="fence", **where))


# Attribute blocks glued to a span, link or code span (AfterSpan); quoted values may hold braces.
ATTR_BLOCK = r"""\{(?:"(?:[^"\\\n]|\\.)*+"|'(?:[^'\\\n]|\\.)*+'|[^{}"'\n])*+\}"""
GLUED_ATTRS = rf"(?:{ATTR_BLOCK})*+"
# Not text inside a skipped construct either: a line comment runs to the end of the line.
NO_LINE_COMMENT = r"(?!(?<=\s)%%(?!%))"
# A link destination (balanced parentheses, quoted title) or reference, as Carve reads them.
LINK_TAIL = (r"""(?:(?<dst>\((?:\\.|"(?:[^"\\\n]|\\.)*+"|'(?:[^'\\\n]|\\.)*+'|(?&dst)|[^()\\\n"'])*+\))"""
             r"|\[[^\]\n]*\])?")


def code_skip(name):
    return CODE_SKIP.replace("skip>", name + ">")


def braced_skip():
    """A braced style whole, with comments, nested braced styles and code spans inside it.

    Possessive loop: each character has one reading, so unclosed openers cannot backtrack
    exponentially. A recursion restores `bo`, so each level closes on its own mark."""
    return (r"(?<bs>\{(?<bo>[_~=^,/*])(?:\\.|\{%.*?%\}|" + code_skip("bskip") + r"|(?&bs)|"
            + NO_LINE_COMMENT + r"(?!\k<bo>\})[^\\\n`{]|\{(?![_~=^,/*%]))*+\k<bo>\})")


def style_opener(mark, stop=""):
    """A `*` or `/` that opens: a closer follows, with no other mark of its kind (or `stop`) between."""
    m = re.escape(mark)
    before = r"(?<![\p{L}\p{N}*])" if mark == "*" else r"(?<![\p{L}\p{N}/:])"
    not_stop = f"(?!{stop})" if stop else ""
    label = (r"(?<lbl>\[(?:\\.|\{%.*?%\}|" + code_skip("lskip") + r"|(?&lbl)|"
             + NO_LINE_COMMENT + r"[^\[\]\n\\`])*+\])")
    # Each step takes a whole nested construct (escape, comment, autolink, cross reference,
    # code span, braced style, link, each with its glued attributes, or attributes glued to a
    # closed span or symbol) or a run of plain text, atomically: marks inside a construct
    # never pair here. `stop` is the parent's closer: it ends the search and is never a
    # closer here.
    # Plain text runs without per-character lookaheads: characters that may start a
    # construct, a comment or the parent's closer go one at a time through the last branch.
    stop_first = (stop[:2] if stop.startswith("\\") else stop[:1]) if stop else ""
    special = r"\[{<!%" + stop_first
    step = (r"(?>\\.|\{%.*?%\}|<(?:https?|ftp|mailto):[^>\s]+>|<[^@>\s]+@[^>\s]+>|</#[^>\s]+>"
            r"|(?:" + CODE_SKIP + "|" + braced_skip() + "|!?" + label + LINK_TAIL + ")" + GLUED_ATTRS
            + r"|(?<=\S[*/:])" + ATTR_BLOCK + GLUED_ATTRS
            + rf"|[^{m}\n\\`{special}]++|" + not_stop + NO_LINE_COMMENT + f"[{special}])")
    return (before + not_stop + m
            + rf"(?=(?![\s{m}]){step}*?(?<=\S){not_stop}{m}(?![\p{{L}}\p{{N}}{m}]))")


def bounded_styles(w, stop):
    """Style openers inside a context closed by `stop`: a style there closes before it."""
    w(rule("RegExpr", attribute="Strong", context="StrongSpan", String=style_opener("*", stop=stop)))
    w(rule("RegExpr", attribute="Emphasis", context="EmphSpan", String=style_opener("/", stop=stop)))
    w(rule("RegExpr", context="#stay", String=r"[*/]"))


def fence_head_attrs(w):
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=rf"(?<=%1%2)(?=\{{)%3{FENCE_ATTRS}", dynamic="true"))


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

    w('      <context name="Normal" attribute="Normal Text" lineEndContext="#stay">')
    w(rule("RegExpr", attribute="Comment", context="CommentBlock",
           String=r"(%{3,}).*$", firstNonSpace="true", beginRegion="comment"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    for fmt, _ctx in metadata:
        w(rule("RegExpr", attribute="Frontmatter Marker", context=f"Meta_{fmt}",
               String=rf"---{fmt}\s*$", column="0", beginRegion="frontmatter"))
    fence_openers(w, langs, anchored=True)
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
          'fallthroughContext="#pop!QuoteInline">')
        block_rules(w, d)
        w("      </context>")
    w('      <context name="QuoteInline" attribute="Normal Text" lineEndContext="AfterQuoteLine">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    # Below a quote's text line: a caption (C2-B-018), or anything else goes on.
    w('      <context name="AfterQuoteLine" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop#pop" fallthroughContext="#pop#pop">')
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"[ \t]+$", column="0"))
    w(rule("RegExpr", attribute="Caption Marker", context="#pop#pop!Caption", String=r"\^(?= )", firstNonSpace="true"))
    w("      </context>")
    w('      <context name="PlainLine" attribute="Normal Text" lineEndContext="#pop"/>')

    w('      <context name="CommentBlock" attribute="Comment" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Comment", context="#pop",
           String=r"^\s*%1(?!%)\s*$", dynamic="true", endRegion="comment"))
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
        # In an item, a line that is not indented into it ends the item and the fence.
        leave = [rule("RegExpr", attribute="Normal Text", context="#pop", String=r"^[^ \t]", lookAhead="true")] if item else []
        for name, after in (("RawFence", "#pop"), ("FenceGeneric", f"#pop!{item}AfterFence")):
            w(f'      <context name="{item}{name}" attribute="Code" lineEndContext="#stay" dynamic="true">')
            w(rule("RegExpr", attribute="Fence", context=after, String=FENCE_CLOSE,
                   dynamic="true", endRegion="fence"))
            for r in leave:
                w(r)
            if name == "FenceGeneric":
                fence_head_attrs(w)
            w("      </context>")
        for lang, spec in langs.items():
            w(f'      <context name="{item}Fence_{lang}" attribute="Code" lineEndContext="#stay" dynamic="true">')
            w(rule("RegExpr", attribute="Fence", context=f"#pop!{item}AfterFence", String=FENCE_CLOSE,
                   dynamic="true", endRegion="fence"))
            for r in leave:
                w(r)
            fence_head_attrs(w)
            for kind, attrs in FENCE_EXTRA.get(lang, []):
                w(rule(kind, **{"context": "#stay", **attrs}))
            if spec["context"] == "self":
                w(rule("IncludeRules", context="Normal"))
            else:
                w(rule("IncludeRules", context=spec["context"], includeAttrib="true"))
            w("      </context>")
    # The line below a closed code fence may be its caption.
    w('      <context name="AfterFence" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop" fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    w(rule("RegExpr", attribute="Caption Marker", context="#pop!Caption", String=r"\^(?= )", firstNonSpace="true"))
    w("      </context>")
    w('      <context name="ItemAfterFence" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop" fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0"))
    w(rule("RegExpr", attribute="Caption Marker", context="#pop!Caption", String=r"(?<=[ \t])\^(?= )",
           firstNonSpace="true"))
    w("      </context>")

    if "php" in langs:
        for n in PHP_FENCE_LENGTHS:
            close = rf"^\s*`{{{n},}}\s*$"
            w(f'      <context name="FencePhp{n}" attribute="Code" lineEndContext="#stay" dynamic="true">')
            w(rule("RegExpr", attribute="Fence", context="#pop!AfterFence", String=close, endRegion="fence"))
            fence_head_attrs(w)
            w(rule("RegExpr", attribute="Embedded Keyword", context="#stay", String=r"<\?(?:php\b|=)?"))
            w(rule("StringDetect", attribute="Embedded Keyword", context=f"FencePhpHtml{n}", String="?>"))
            w(rule("IncludeRules", context=langs["php"]["context"], includeAttrib="true"))
            w("      </context>")
            w(f'      <context name="FencePhpHtml{n}" attribute="Code" lineEndContext="#stay">')
            w(rule("RegExpr", attribute="Fence", context="#pop", String=close, lookAhead="true"))
            w(rule("RegExpr", attribute="Embedded Keyword", context="#pop", String=r"<\?(?:php\b|=)?"))
            w(rule("IncludeRules", context="##HTML", includeAttrib="true"))
            w("      </context>")

    w('      <context name="Heading" attribute="Heading" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    w('      <context name="DivLine" attribute="Div" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"\s*[|\\]"))
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"\s*[A-Za-z][\w-]*"))
    w(rule("RegExpr", attribute="Div Title", context="#stay", String=r'\s*"[^"\\`/*{\[!$<@#:^%]*"'))
    w(rule("RegExpr", attribute="Div Title", context="DivTitleStart",
           String=r'\s*"(?=(?:\\.|[^"\\])*")'))
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=r"\s*\{[^}]*\}"))
    w("      </context>")
    w('      <context name="DivTitleStart" attribute="Div Title" lineEndContext="#pop" '
      'fallthroughContext="#pop!DivTitle">')
    w(rule("RegExpr", attribute="Comment", context="#pop!DivTitle",
           String=r'%%(?!%)(?:\\.|[^"\\])*'))
    w("      </context>")
    w('      <context name="DivTitle" attribute="Div Title" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Div Title", context="#stay", String=r"\\."))
    w(rule("DetectChar", attribute="Div Title", context="#pop", char='"'))
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleInline" attribute="Div Title" lineEndContext="#stay">')
    w(rule("RegExpr", attribute="Comment", context="#stay",
           String=r'(?<=\s)%%(?!%)(?:\\.|[^"\\])*'))
    # A title ends at its quote; an inline closer in a following label or
    # attribute cannot pair with an opener here. Test the complete span before
    # opening a style context; nested spans then use these same bounded rules.
    # A whole run: a code span when a run of its length closes it, else literal text.
    # Atomic, so a matched span is never re-read as text to find a closer inside it.
    code_inside_title = (r'(?>(?<title_ticks>`++)(?:(?!(?<!`)\k<title_ticks>(?!`)|")[^"\\]|' + SPAN_CHAR +
                         r')*(?<!`)\k<title_ticks>(?!`)|`++)')
    title_destination = r'(?<title_dest>\((?:\\.|[^"()\\]|(?&title_dest))*\))'
    title_image_label = r'(?<title_image_label>\[(?:\\.|[^"\[\]\\]|(?&title_image_label))*\])'
    image_in_label = r'(?<image_in_label>\[(?:\\.|[^"\[\]\\]|(?&image_in_label))*\])'
    code_in_label = (r'(?>(?<label_ticks>`++)(?:(?!(?<!`)\k<label_ticks>(?!`)|")[^"\\]|' + SPAN_CHAR +
                     r')*(?<!`)\k<label_ticks>(?!`)|`++)')
    title_label = (r'(?<title_label>\[(?:\\.|' + code_in_label + r'|!' + image_in_label +
                   r'|(?!(?<=\s)%%(?!%))[^"\[\]\\`]|(?&title_label))*\])')
    title_link_open = r'(?=' + title_label + r')\['
    title_image_open = r'!(?=' + title_image_label + r')\['
    link_inside_title = (r'(?:!' + title_image_label + r'|' + title_label + r')'
                         r'(?:' + title_destination + r'|\[[^"\]]*\])?')
    for name, prefix in (("Math", r"\$\$?"), ("Code", "")):
        w(rule("RegExpr", attribute=name, context="#stay",
               String=prefix + r'(`++)(?!`)(?:' + SPAN_CHAR + r'|[^"\\])*?(?<!`)\1(?!`)'))
    w(rule("RegExpr", context="#stay", String=UNMATCHED_RUN))
    for _name, opener, closer in BRACED:
        plain = r'(?!(?:' + re.escape(closer) + r'|(?<=\s)%%(?!%)))[^"\\`\[]'
        bounded = r'(?:\\.|' + code_inside_title + '|' + link_inside_title + '|' + plain + r')*?'
        w(rule("RegExpr", attribute=_name, context=f"TitleBraced_{_name}",
               String=re.escape(opener) + "(?=" + bounded + re.escape(closer) + ")"))
    title_strong = (r'(?<![\p{L}\p{N}*])\*(?=[^\s*])'
                    r'(?:\\.|' + code_inside_title + '|' + link_inside_title +
                    r'|(?!(?<=\s)%%(?!%))[^"*`\[\\])*?'
                    r'(?<=\S)\*(?![\p{L}\p{N}*])')
    title_emph = (r'(?<![\p{L}\p{N}/:])/(?=[^\s/])'
                  r'(?:\\.|' + code_inside_title + '|' + link_inside_title +
                  r'|(?!(?<=\s)%%(?!%))[^"/`\[\\])*?'
                  r'(?<=\S)/(?![\p{L}\p{N}/])')
    w(rule("RegExpr", attribute="Strong", context="TitleStrong",
           String=r"(?=" + title_strong + r")\*"))
    w(rule("RegExpr", attribute="Emphasis", context="TitleEmph",
           String=r"(?=" + title_emph + r")/"))
    w(rule("RegExpr", attribute="Extension", context="TitleExtension",
           String=SIGIL + r'(?<!:):[A-Za-z_](?:[A-Za-z0-9_-]*[A-Za-z0-9])?'
                  r'(?=' + title_label + r')\['))
    w(rule("RegExpr", attribute="Mention", context="#stay", String=SIGIL + "@" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Tag", context="#stay",
           String=SIGIL + r"(?:(?<!\{)|(?<=\\\{)|(?![^{}\n]*\}))#" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Symbol", context="#stay",
           String=SIGIL + r":[A-Za-z0-9+-][A-Za-z0-9_+-]*(?<!-):"))
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=r'\[\^[^\]"\s]+\]'))
    w(rule("RegExpr", attribute="Footnote", context="#stay",
           String=r'\^\[(?:\\.|[^"\]\\])*\]'))
    w(rule("RegExpr", attribute="Link", context="TitleImage", String=title_image_open))
    w(rule("RegExpr", attribute="Link", context="TitleLink",
           String=title_link_open))
    w(rule("RegExpr", attribute="Cross Reference", context="#stay", String=r'</#[^>"\s]+>'))
    w("      </context>")
    def nested_title_rules(parent_close, parent_attribute):
        for child_name, opener, closer in BRACED:
            plain = (r'(?!(?:' + re.escape(closer) + '|' + parent_close +
                     r'|(?<=\s)%%(?!%)))[^"\\`\[]')
            body = r'(?:\\.|' + code_inside_title + '|' + link_inside_title + '|' + plain + r')*?'
            w(rule("RegExpr", attribute=child_name, context=f"TitleBraced_{child_name}",
                   String=re.escape(opener) + "(?=" + body + re.escape(closer) + ")"))
        strong = title_strong.replace(r'[^"*`\[\\]',
                                      r'(?!(?:' + parent_close + r'))[^"*`\[\\]')
        emph = title_emph.replace(r'[^"/`\[\\]',
                                  r'(?!(?:' + parent_close + r'))[^"/`\[\\]')
        # The parent's closer is never this span's closer either.
        strong = strong.replace(r'(?<=\S)\*', r'(?<=\S)(?!(?:' + parent_close + r'))\*')
        emph = emph.replace(r'(?<=\S)/', r'(?<=\S)(?!(?:' + parent_close + r'))/')
        w(rule("RegExpr", attribute="Strong", context="TitleStrong", String=r"(?=" + strong + r")\*"))
        w(rule("RegExpr", attribute="Emphasis", context="TitleEmph", String=r"(?=" + emph + r")/"))
        w(rule("RegExpr", attribute=parent_attribute, context="#stay", String=r'[*/]|\{[_~=^,/*]'))

    for name, _opener, closer in BRACED:
        w(f'      <context name="TitleBraced_{name}" attribute="{name}" lineEndContext="#pop">')
        w(rule("RegExpr", attribute=name, context="#stay", String=r"\\."))
        w(rule("StringDetect", attribute=name, context="#pop", String=closer))
        nested_title_rules(re.escape(closer), name)
        w(rule("IncludeRules", context="TitleInline"))
        w("      </context>")
    w('      <context name="TitleLink" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="#stay", String=r"\\."))
    w(rule("DetectChar", attribute="Link", context="TitleLinkNested", char="["))
    w(rule("DetectChar", attribute="Link", context="#pop!TitleLinkTail", char="]"))
    nested_title_rules(r'\]', "Link")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleLinkNested" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="#stay", String=r"\\."))
    w(rule("DetectChar", attribute="Link", context="TitleLinkNested", char="["))
    w(rule("DetectChar", attribute="Link", context="#pop", char="]"))
    nested_title_rules(r'\]', "Link")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleImage" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="#stay", String=r"\\."))
    w(rule("DetectChar", attribute="Link", context="TitleImageNested", char="["))
    w(rule("DetectChar", attribute="Link", context="#pop!TitleLinkTail", char="]"))
    w("      </context>")
    w('      <context name="TitleImageNested" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="#stay", String=r"\\."))
    w(rule("DetectChar", attribute="Link", context="TitleImageNested", char="["))
    w(rule("DetectChar", attribute="Link", context="#pop", char="]"))
    w("      </context>")
    w('      <context name="TitleLinkTail" attribute="Div Title" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="URL", context="#pop", String=title_destination))
    w(rule("RegExpr", attribute="Reference", context="#pop", String=r'\[[^"\]]*\]'))
    w("      </context>")
    w('      <context name="TitleExtension" attribute="Extension" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Extension", context="#stay", String=r"\\."))
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=r'\[\^[^\]"\s]+\]'))
    w(rule("RegExpr", attribute="Footnote", context="#stay",
           String=r'\^\[(?:\\.|[^"\]\\])*\]'))
    w(rule("RegExpr", attribute="Link", context="TitleImage", String=title_image_open))
    w(rule("RegExpr", attribute="Link", context="TitleLink", String=title_link_open))
    w(rule("DetectChar", attribute="Extension", context="TitleExtensionNested", char="["))
    w(rule("DetectChar", attribute="Extension", context="#pop", char="]"))
    nested_title_rules(r'\]', "Extension")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleExtensionNested" attribute="Extension" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Extension", context="#stay", String=r"\\."))
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=r'\[\^[^\]"\s]+\]'))
    w(rule("RegExpr", attribute="Footnote", context="#stay",
           String=r'\^\[(?:\\.|[^"\]\\])*\]'))
    w(rule("RegExpr", attribute="Link", context="TitleImage", String=title_image_open))
    w(rule("RegExpr", attribute="Link", context="TitleLink", String=title_link_open))
    w(rule("DetectChar", attribute="Extension", context="TitleExtensionNested", char="["))
    w(rule("DetectChar", attribute="Extension", context="#pop", char="]"))
    nested_title_rules(r'\]', "Extension")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleStrong" attribute="Strong" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Strong", context="#stay", String=r"\\."))
    w(rule("RegExpr", attribute="Strong", context="#pop",
           String=r'(?<=\S)\*(?![\p{L}\p{N}*])'))
    nested_title_rules(r'\*', "Strong")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleEmph" attribute="Emphasis" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Emphasis", context="#stay", String=r"\\."))
    w(rule("RegExpr", attribute="Emphasis", context="#pop",
           String=r'(?<=\S)/(?![\p{L}\p{N}/])'))
    nested_title_rules(r'/', "Emphasis")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")

    w('      <context name="FigureGroup" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="#pop!AfterFence", String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r"[ \t]*>(?=[ \t]*(?:\{|$))"))
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"[ \t]*figure(?=[ \t]*(?:\{|$))"))
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=r"[ \t]*\{[^{}]+\}"))
    w(rule("RegExpr", attribute="Quote Marker", context="NestedDiv",
           String=r"(:{3,})(?=[ \t]*>[ \t]*(?:\{[^{}]+\}[ \t]*)*$)", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Div", context="NestedDiv", String=r"(:{3,})(?=[ \t]*\S)", firstNonSpace="true"))
    w(rule("IncludeRules", context="Normal"))
    w("      </context>")
    w('      <context name="ItemFigureGroup" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"^[^ \t]", lookAhead="true"))
    w(rule("RegExpr", attribute="Div", context="#pop!ItemAfterFence",
           String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("IncludeRules", context="Normal"))
    w("      </context>")
    for depth in range(1, MAX_QUOTE_DEPTH + 1):
        close = rf"^\s*(?:>\s*){{{depth}}}%1:*[ \t]*$"
        w(f'      <context name="QuotedFigureGroup{depth}" attribute="Normal Text" '
          'lineEndContext="#stay" dynamic="true">')
        w(rule("RegExpr", attribute="Quote Marker", context="#pop!QuotedFigureClose",
               String=close, dynamic="true", lookAhead="true"))
        w(rule("IncludeRules", context="Normal"))
        w("      </context>")
    w('      <context name="QuotedFigureClose" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Quote Marker", context="#stay", String=r"^\s*(?:>\s*)+"))
    w(rule("RegExpr", attribute="Div", context="#pop!AfterFence", String=r":{3,}[ \t]*$"))
    w("      </context>")
    w('      <context name="NestedDiv" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="#pop", String=r"^\s*%1:*[ \t]*$", dynamic="true"))
    w(rule("RegExpr", attribute="Quote Marker", context="NestedDiv",
           String=r"(:{3,})(?=[ \t]*>[ \t]*(?:\{[^{}]+\}[ \t]*)*$)", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Div", context="NestedDiv", String=r"(:{3,})(?=[ \t]*\S)", firstNonSpace="true"))
    w(rule("IncludeRules", context="Normal"))
    w("      </context>")
    w('      <context name="LineBlock" attribute="Normal Text" lineEndContext="#stay" dynamic="true">')
    w(rule("RegExpr", attribute="Div", context="#pop!AfterFence", String=r"^\s*%1:*[ \t]*$", dynamic="true"))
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
    w('      <context name="DefList" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="DefListGap">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="DefListGap", String=r"[ \t]+$", column="0"))
    w(rule("RegExpr", attribute="Definition Marker", context="Term", String=r"::(?= )", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Definition Marker", context="#stay", String=r":(?= )", firstNonSpace="true"))
    # Interrupters (C2-B-014, -019, -200) hand the line back to Normal. A list
    # marker is no interrupter here (C2-B-022): it stays a lazy line.
    w(rule("RegExpr", attribute="Normal Text", context="#pop", firstNonSpace="true", lookAhead="true",
           String=INTERRUPTER))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w('      <context name="DefListGap" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#stay" fallthroughContext="#pop#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#stay", String=r"[ \t]+$", column="0"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    w(rule("RegExpr", attribute="Definition Marker", context="#pop", String=r"::?(?= )",
           firstNonSpace="true", lookAhead="true"))
    w("      </context>")

    w('      <context name="QuotedTerm" attribute="Term" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w('      <context name="Term" attribute="Term" lineEndContext="AfterTerm">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    # Below Term and DefList: a marker goes back to DefList, a gap to DefListGap,
    # anything else ends the list.
    w('      <context name="AfterTerm" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop#pop!DefListGap" fallthroughContext="#pop#pop#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop!DefListGap", String=r"[ \t]+$", column="0"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    w(rule("RegExpr", attribute="Definition Marker", context="#pop#pop", String=r"::?(?= )",
           firstNonSpace="true", lookAhead="true"))
    w(rule("RegExpr", attribute="Term", context="#pop", String=r"(?<=[ \t])\S", firstNonSpace="true",
           lookAhead="true"))
    w("      </context>")

    # Every line of an open paragraph that is no interrupter is a lazy line of it
    # (C2-B-012), so `text` then `- x` or `= H` is one paragraph.
    w('      <context name="Paragraph" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0"))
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
    w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"[ \t]+$", column="0"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    w("      </context>")
    # An item's paragraph: a list marker continues the list (C2-B-015).
    w('      <context name="ListParagraph" attribute="Normal Text" lineEndContext="#stay" '
      'lineEmptyContext="#pop">')
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=r"[ \t]+$", column="0"))
    w(rule("RegExpr", attribute="Normal Text", context="#pop", String=INTERRUPTER + "|" + LIST_MARKER,
           firstNonSpace="true", lookAhead="true"))
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    # After a list marker (and a task box) the item's first block may open (C2-B-229).
    w('      <context name="AfterListMarker" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop!ListParagraph">')
    w(rule("RegExpr", attribute="Task", context="#stay", String=r" \[[ xX_/!\->?]\](?= [ \t]*\S)"))
    w(rule("DetectSpaces", attribute="Normal Text"))
    fence_openers(w, langs, anchored=False)
    block_rules(w, 0, chain=True)
    w("      </context>")
    w('      <context name="AfterListMarkerInQuote" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Task", context="#pop", String=r" \[[ xX_/!\->?]\](?= [ \t]*\S)"))
    w(rule("RegExpr", attribute="Normal Text", context="#stay", String=r" +(?=" + LIST_MARKER + ")"))
    w(rule("RegExpr", attribute="List Marker", context="#stay", String=r"(?<= )" + LIST_MARKER))
    w("      </context>")

    # A lineEndContext that pops (`#pop!X`, `#pop#pop`) leaves the pushed context
    # unused in KSyntaxHighlighting 6.32, so the row stays below AfterTableRow and
    # AfterTableRow's fallthrough drops both. A table in a quote gets its own family:
    # a continuation row (C2-B-175) must stand in the same container as its row.
    for d in range(0, MAX_QUOTE_DEPTH + 1):
        q = table_prefix(d)
        w(f'      <context name="{q}TableRow" attribute="Normal Text" lineEndContext="{q}AfterTableRow">')
        # The closing pipe opens no cell, so the row's own line end is the one that runs.
        w(rule("RegExpr", attribute="Table Pipe", context="#stay", String=r"\|(?=[ \t]*$)"))
        w(rule("RegExpr", attribute="Table Pipe", context="TableHeaderCell", String=r"\|=(?=[ \t{<>?~|]|$)"))
        w(rule("DetectChar", attribute="Table Pipe", context="TableCell", char="|"))
        w("      </context>")
        w(f'      <context name="{q}AfterTableRow" attribute="Normal Text" lineEndContext="#stay" '
          'lineEmptyContext="#pop#pop" fallthroughContext="#pop#pop">')
        w(rule("RegExpr", attribute="Comment", context="#stay", String=r"%%(?!%).*$", firstNonSpace="true"))
        w(rule("RegExpr", attribute="Normal Text", context="#pop#pop", String=r"[ \t]+$", column="0"))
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
        w(f'      <context name="{q}TableContinuation" attribute="Normal Text" lineEndContext="#pop">')
        w(rule("DetectChar", attribute="Table Pipe", context=f"#pop!{q}TableRow", char="|", lookAhead="true"))
        w(rule("IncludeRules", context="Inline"))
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
        w(rule("RegExpr", attribute="Attribute", context="CellAfterPrefix", String=r"(?<=\||\|=)(?:\{[^{}]*\})+"))
        w(rule("RegExpr", attribute="Span Mark", context="#stay", String=r"(?<=\||\|=)[ \t]*[<^][ \t]*(?=\|)"))
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")

    w('      <context name="AfterSpan" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Attribute", context="#pop", String=r"(?:\{[^{}]+\})+"))
    w("      </context>")
    w('      <context name="CellAfterPrefix" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Span Mark", context="#pop", String=r"[ \t]*[<^][ \t]*(?=\|)"))
    w("      </context>")

    w('      <context name="Caption" attribute="Caption" lineEndContext="#pop">')
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    w('      <context name="Inline" attribute="Normal Text" lineEndContext="#stay">')
    w(rule("RegExpr", attribute="Escape", context="#stay", String=r"\\[!-/:-@\[-`{-~]|\\$"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"\{%.*?%\}"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"(?<=\s)%%(?!%).*$"))
    # A quoted path or option value may contain `}}`; only an outside pair closes.
    # Curly-quoted paths can contain literal ASCII quotes and backslashes.
    w(rule("RegExpr", attribute="Include", context="#stay",
           String=r'\{\{(?:[^}"\\“]|\\.|"(?:[^"\\]|\\.)*"|“[^”]*”|}(?!}))*\}\}'))
    w(rule("RegExpr", attribute="Math", context="MathSpan", String=r"\$\$?(`++)(?=.*?(?<!`)\1(?!`))"))
    w(rule("RegExpr", attribute="Code", context="CodeSpan", String=r"(`++)(?=.*?(?<!`)\1(?!`))"))
    w(rule("RegExpr", context="#stay", String=UNMATCHED_RUN))
    w(rule("RegExpr", attribute="Cross Reference", context="#stay", String=r"</#[^>\s]+>"))
    w(rule("RegExpr", attribute="Mention", context="#stay", String=SIGIL + "@" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Tag", context="#stay", String=SIGIL + r"(?:(?<!\{)|(?<=\\\{)|(?![^{}\n]*\}))#" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Extension", context="ExtensionBody",
           String=SIGIL + r":[A-Za-z_](?:[A-Za-z0-9_-]*[A-Za-z0-9])?" + PAIRED + r"\["))
    w(rule("RegExpr", attribute="Symbol", context="#stay",
           String=SIGIL + r":[A-Za-z0-9+-][A-Za-z0-9_+-]*(?<!-):"))
    w(rule("RegExpr", attribute="URL", context="#stay",
           String=r"<(?:https?|ftp|mailto):[^>\s]+>|<[^@>\s]+@[^>\s]+>"))
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=r"\[\^[^\]\s]+\]"))
    w(rule("RegExpr", attribute="Footnote", context="InlineNote", String=r"\^" + PAIRED + r"\["))
    w(rule("RegExpr", attribute="Link", context="LinkText", String=r"!?" + PAIRED + r"\["))
    for name, op, close in BRACED:
        w(rule("RegExpr", attribute=name, context=f"Braced_{name}",
               String=re.escape(op) + "(?=.*?" + re.escape(close) + ")"))
    # A delimiter opens only when a closer follows with no other delimiter between, also
    # not one inside a word: Carve pairs the nearest, so `/usr/bin ... /em/` is one span.
    w(rule("RegExpr", attribute="Strong", context="StrongSpan", String=style_opener("*")))
    w(rule("RegExpr", attribute="Emphasis", context="EmphSpan", String=style_opener("/")))
    w("      </context>")

    for name, attr in (("CodeSpan", "Code"), ("MathSpan", "Math")):
        w(f'      <context name="{name}" attribute="{attr}" lineEndContext="#pop" dynamic="true">')
        w(rule("RegExpr", attribute=attr, context="#pop!AfterSpan", String=r"(?<!`)%1(?![`])(?=\{)", dynamic="true"))
        w(rule("RegExpr", attribute=attr, context="#pop", String=r"(?<!`)%1(?!`)", dynamic="true"))
        w("      </context>")

    w('      <context name="InlineNote" attribute="Footnote" lineEndContext="#pop">')
    w(rule("DetectChar", attribute="Footnote", context="#pop", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    w('      <context name="LinkText" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="#pop!LinkTail", String=r"\](?=[(\[{])"))
    w(rule("DetectChar", attribute="Link", context="#pop", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w('      <context name="LinkTail" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="URL", context="#pop!AfterSpan",
           String=r'\((?:[^()\s]|\([^()\s]*\))*(?:\s+"[^"]*")?\)'))
    w(rule("RegExpr", attribute="Reference", context="#pop!AfterSpan", String=r"\[[^\]]*\]"))
    w(rule("RegExpr", attribute="Attribute", context="#pop", String=r"\{[^}]*\}"))
    w("      </context>")

    for name, _op, close in BRACED:
        w(f'      <context name="Braced_{name}" attribute="{name}" lineEndContext="#pop">')
        w(rule("StringDetect", attribute=name, context="#pop", String=close))
        bounded_styles(w, re.escape(close))
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")

    w('      <context name="ExtensionBody" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("DetectChar", attribute="Extension", context="#pop", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    # Inside a span every mark of the parent ahead is its closer (its lookahead stopped
    # there), so a nested span may not cross it, and a mark that cannot open stays text.
    for name, attr, mark, other, other_attr in (("StrongSpan", "Strong", "*", "/", "Emphasis"),
                                                ("EmphSpan", "Emphasis", "/", "*", "Strong")):
        w(f'      <context name="{name}" attribute="{attr}" lineEndContext="#pop">')
        w(rule("RegExpr", attribute=attr, context="#pop",
               String=r"(?<=\S)" + re.escape(mark) + rf"(?![\p{{L}}\p{{N}}{re.escape(mark)}])"))
        w(rule("RegExpr", attribute=other_attr, context="StrongSpan" if other == "*" else "EmphSpan",
               String=style_opener(other, stop=re.escape(mark))))
        w(rule("RegExpr", context="#stay", String=re.escape(other)))
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")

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
