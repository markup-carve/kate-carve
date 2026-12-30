"""Inline contexts and shared PCRE patterns for the Kate definition."""

import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr


def a(value):
    return quoteattr(str(value))


def rule(kind, **kw):
    attrs = " ".join(f"{k}={a(v)}" for k, v in kw.items())
    return f"        <{kind} {attrs}/>"


SIGIL = r"(?<![\p{L}\p{N}])"
RUN_FREE = r"(?=[A-Za-z0-9_.-]*+(?![\p{L}\p{N}\p{M}]))"
# C2-I-092: dot-joined runs holding a letter, no trailing dot or hyphen, not glued to a letter.
NAME = r"(?=[\w.-]*[A-Za-z])[A-Za-z0-9_-](?:[A-Za-z0-9_-]|\.(?=[A-Za-z0-9_]))*(?<!-)(?![\p{L}\p{N}\p{M}])"

PAIRED = r"(?=(\[(?:[^\[\]\n\\]|\\.|(?1))*\]))"

BRACED = (
    ("Underline", "{_", "_}"), ("Strike", "{~", "~}"), ("Highlight", "{=", "=}"),
    ("Superscript", "{^", "^}"), ("Subscript", "{,", ",}"),
    ("Insertion", "{+", "+}"), ("Deletion", "{-", "-}"),
    ("Emphasis", "{/", "/}"), ("Strong", "{*", "*}"),
)
# The marks that also stand in a typographic spelling.
SIGN_MARKS = "=+-"
# A code span opens only at the start of a whole run: escapes are consumed before the code
# rule, and a run it cannot open is consumed whole right after it (in the context's color).
DELIMITER_RUN = r"\*{2,}|/{2,}"
UNMATCHED_RUN = r"`+"
# Inside a code span a backslash is literal, so a backtick after one can still close it.
SPAN_CHAR = r'\\[^`]|\\(?=`)'
# A style lookahead skips a code span whole and takes an unmatched run as text; atomic, so
# it never finds its closer inside a span.
ESCAPE = r"\\[!-/:-@\[-`{-~]|\\$"
CODE_SPAN = r"(?<!(?<!\\)`)(`++)(?:[^`]++|(?!\1(?!`))`++)*+\1"
CODE_SKIP = r"(?>(?<skip>`++)(?:[^`\n]++|(?!\k<skip>(?!`))`++)*+\k<skip>|`++)"

ATTR_PART = (r"""(?:[.#][-0-9A-Za-z_]+|:(?:[0-9A-Za-z]+(?:-[0-9A-Za-z]+)*)?"""
              r"""|[A-Za-z_][-0-9A-Za-z_]*=(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^\t "'\\|}]+)"""
              r"""|[A-Za-z][-0-9A-Za-z_]*)""")
# C2-I-035: even an unattached valid block is an atom.
ATTR_BLOCK = rf"\{{ *{ATTR_PART}(?: +{ATTR_PART})* *\}}"
ATTR_RUN = f"(?:{ATTR_BLOCK})+"
# Inside a quoted title no part holds a double quote.
TITLE_ATTR_RUN = ATTR_RUN.replace(r"""(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|""", r"""(?:'(?:[^"'\\]|\\.)*'|""")

def typography(mark="", after=""):
    """The spec's closed set of typographic spellings; a longer run at a `<` or `>` is text.

    `mark` is the mark of the braced form around the text: the one in `{=` or `=}` is no neighbor
    and no part of a spelling. `after` names what ends right before the text: an "escape" is no
    neighbor of a dash or an arrow, a "glyph" is none of any spelling (C2-I-117).
    """
    def m(char):
        return re.escape(char) + (r"(?!\})" if char == mark else "")

    def before(chars, free=("glyph",)):
        if after in free:
            return ""
        opened = rf"|(?<=(?:(?<!\\)|(?<=\\\\))\{{{re.escape(mark)})" if mark and mark in chars else ""
        return f"(?:(?<![{chars}]){opened})"

    dash, equals, plus = m("-"), m("="), m("+")
    run = ("escape", "glyph")
    spellings = [rf"{before('-<', run)}{dash}{dash}(?:{dash})?>", rf"{before('-<', run)}(?:{dash}){{2,}}(?!{dash}|>)",
                 rf"{before('=<', run)}{equals}{equals}(?:{equals})?>"]
    if after != "escape":
        spellings += [
            rf"<(?:{dash}{dash}(?:{dash})?|{equals}{equals}(?:{equals})?)>",
            rf"<{dash}{dash}(?:{dash})?(?!{dash}|>)", rf"<{equals}{equals}(?:{equals})?(?!{equals}|>)",
            rf"{before('<>=!')}[!<>]{equals}(?!{equals}|[<>!])",
            rf"{before('+-')}{plus}{dash}(?!{plus}|{dash})",
            r"\.\.\.", r"\(tm\)"]
    return "(?:" + "|".join(spellings) + ")"


LINE_COMMENT = r"(?<=\s)%%(?!%).*$"
CELL_COMMENT = r"(?<=\s)%%(?!%)(?:\\.|" + CODE_SKIP + r"|[^|`\\])*"
LEAF_LABEL = r"(?<leaf>\[(?:[^\[\]\n\\`]|\\.|" + CODE_SKIP + r"|(?&leaf))*+\])"
CELL_PAIRED = r"(?=(?<pair>\[(?:[^\[\]\n\\`]|\\.|" + CODE_SKIP + r"|(?&pair))*\]))"
NO_LINE_COMMENT = r"(?!(?<=\s)%%(?!%))"
# A label may hold spaces and escaped brackets, but not only spaces.
FOOTNOTE = r"\[\^(?! *\])(?:[^\]\\%]++|\\.|" + NO_LINE_COMMENT + r"%)++\]"
TITLE_FOOTNOTE = FOOTNOTE.replace(r"[^\]", r"[^\]\x22")
AUTOLINK = (r"""<[A-Za-z][A-Za-z0-9+.\-]*:(?:[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]"""
            r"""|[^\x00-\x7f\s\p{Cc}\p{Cf}])++>|<[^@>\s]+@[^>\s]+>""")
EDITORIAL = "(?!" + ATTR_BLOCK + ")" + r"\{#(?!#\}).+?#\}"
TITLE_EDITORIAL = "(?!" + ATTR_BLOCK + ")" + r'\{#(?!#\})(?:\\.|[^"\\])+?#\}'
TITLE_URL = AUTOLINK.replace("[^@>", '[^"@>').replace("[^>", '[^">')
# Quotes start a title only after whitespace. Apostrophes in paths are literal.
DESTINATION = (r"""\((?<path>(?:\\[()\\]|\\(?![()\\])|[^() \t\n\\]++|\((?&path)\))*+)"""
               r"""(?: (?:"(?:[^"\\]|\\.)*+"|'(?:[^'\\]|\\.)*+') *)?\)""")
LABEL = (r"(?<lbl>\[(?:[^\[\]\n\\`%{]++|\\.|\{%.*?%\}|(?&skipcode)|(?&lbl)|"
         + NO_LINE_COMMENT + r"[^\[\]\n\\`])*+\])")
# Both footnote forms end at the bracket, even when parentheses follow.
BRACKET = (r"(?<bracket>\^(?&lbl)|" + FOOTNOTE + "|!?" + LABEL
           + "(?:" + DESTINATION + r"|\[[^\]\n]*\])?)")
TITLE_COMMENT = r'\{%(?:[^"\\%]++|\\.|%(?!\}))*+%\}'
TITLE_ATOM = f"(?>{TITLE_COMMENT}|{TITLE_ATTR_RUN})"


def later(close):
    """The closer of a braced form stands further on. Steps over whole runs, not characters."""
    mark = re.escape(close[0])
    return rf"(?:[^{mark}]++|{mark}(?!\}}))*+{mark}"


UNCLOSED = r"\{(?:" + "|".join(rf"{re.escape(close[0])}(?!{later(close)})" for _, _, close in BRACED) + ")"
# Subroutine calls restore the opening mark when a nested braced form ends.
BRACED_SKIP = (r"(?<bs>\{(?<bo>[_~=^,/*+-])(?!\k<bo>\})(?:[^\\\n`{}\[\]<!%^_~=,/*+-]++|\\.|\{%.*?%\}|(?&skipcode)|(?&bracket)|"
               + ATTR_BLOCK + "|" + EDITORIAL + "|" + AUTOLINK + "|" + UNCLOSED + "|(?&bs)|" + NO_LINE_COMMENT
               + r"(?!\k<bo>\})[^\\\n`{]|\{(?![_~=^,/*%+-]))*+\k<bo>\})")


def braced_pattern(boundary=""):
    """C2-I-059: a closer of the parent can win inside a braced opener."""
    return BRACED_SKIP.replace(NO_LINE_COMMENT, NO_LINE_COMMENT + boundary)


# Predictions look for a closer from every opener. The step limit keeps a long line of openers
# linear; at the limit PCRE reports no match, so such an opener stays plain text.
STEP_LIMIT = "(*LIMIT_MATCH=20000)"


def braced_opener(w, boundary=""):
    """Enter a braced form only when it closes before the enclosing context, else take `{x` as text."""
    definitions = "(?(DEFINE)(?<skipcode>" + CODE_SKIP + ")" + BRACKET + ")"
    # Cheap first test.
    closes = "|".join(f"{re.escape(close[0])}(?={later(close)})" for _, _, close in BRACED)
    w(rule("RegExpr", context="BracedOpen", lookAhead="true",
           String=STEP_LIMIT + r"(?=\{(?:" + closes + "))" + definitions + "(?=" + braced_pattern(boundary) + r")\{"))
    # A sign may start with one of the last three marks.
    w(rule("RegExpr", context="#stay", String=r"\{(?:[_~^,/*]|(?=[=+-]))"))


def paired_style(mark, step, boundary=""):
    """Match one opener. C2-I-049/051: skip runs, nest open-only marks, close first."""
    m = re.escape(mark)
    before = r"(?<![\p{L}\p{N}])" if mark == "*" else r"(?<![\p{L}\p{N}:])"
    close = rf"(?<=\S){m}(?![\p{{L}}\p{{N}}{m}])"
    # Kate consumes escapes and delimiter runs whole before trying an opener.
    # Inside the prediction the same run must be one atomic step. A nested
    # opener takes its own closer before the enclosing scan can continue.
    nested = rf"{before}(?!{close}){m}(?&pair)"
    # Whitespace on both sides makes a mark neither opener nor closer.
    literal = rf"(?<=\s){m}(?=\s)"
    body = (rf"(?<pair>(?![\s{m}])(?:{boundary}(?>{m}{{2,}}+|{literal}|{nested}|{step}))*+"
            rf"{boundary}{close})")
    return before + boundary + m + "(?=" + body + ")"


def title_style(mark, code, link, parent=""):
    stop = f"(?!{parent})" if parent and parent != re.escape(mark) else ""
    # Title atoms stop at the enclosing quote. Keep their existing bounded
    # code and label rules, including escaped quotes in link destinations.
    bracket = (r"(?<bracket>\^\[(?:\\.|[^\]\\\x22])*\]|" + TITLE_FOOTNOTE + "|" + link + ")")
    # A bare closer wins over a later braced closer (C2-I-059).
    m = re.escape(mark)
    close = rf"(?<=\S){m}(?![\p{{L}}\p{{N}}{m}])"
    braced = (r"(?<bs>\{(?<bo>[_~=^,/*+-])(?!\k<bo>\})(?:\\.|" + TITLE_ATOM + r"|(?&skipcode)|(?&bracket)|"
              + TITLE_EDITORIAL + "|" + TITLE_URL + "|" + UNCLOSED + "|(?&bs)|" + NO_LINE_COMMENT + f"(?!{close})"
              + r'(?!\k<bo>\})[^"\\`{])*+\k<bo>\})')
    step = (r'\\.|' + TITLE_ATOM + '|(?<skipcode>' + code + ')|' + bracket + '|' + TITLE_EDITORIAL + '|' + TITLE_URL + '|' + braced
            + '|' + NO_LINE_COMMENT + rf'[^"{re.escape(mark)}`\[\\]')
    if stop and parent in (r"\*", "/"):
        stop = rf"(?!{parent}(?!{parent}))"
        step = rf"{parent}{{2,}}+|" + step
    return STEP_LIMIT + paired_style(mark, step, stop)


def style_opener(mark, stop=""):
    """Predict a pair without crossing the enclosing context."""
    m = re.escape(mark)
    if stop in (r"\*", "/"):
        # A run of the parent's mark is literal even inside a child.
        not_stop = rf"(?!{stop}(?!{stop}))"
    else:
        not_stop = f"(?!{stop})" if stop else ""
    # Plain text runs without per-character lookaheads: characters that may start a
    # construct, a comment or the parent's closer go one at a time through the last branch.
    stop_first = (stop[:2] if stop.startswith("\\") else stop[:1]) if stop else ""
    special = r"\[{<!%\^" + stop_first
    guard = rf"(?!(?<=\S){m}(?![\p{{L}}\p{{N}}{m}]))"
    step = (r"\\.|\{%.*?%\}|</#[^>\s]+>|" + AUTOLINK + "|" + ATTR_BLOCK + "|" + EDITORIAL
            + "|(?<skipcode>" + CODE_SKIP + ")|" + BRACKET + "|" + braced_pattern(guard)
            + rf"|[^{m}\n\\`{special}]++|" + not_stop + NO_LINE_COMMENT + f"[{special}]")
    if stop in (r"\*", "/"):
        step = rf"{stop}{{2,}}+|" + step
    return STEP_LIMIT + paired_style(mark, step, not_stop)


def signs_before_closer(w, mark, target, autolink=AUTOLINK):
    w(rule("RegExpr", attribute="Typography", context=target, String=f"(?!{autolink})" + typography(mark)))
    # Keep the closer out of the spelling the rule for unbraced text would read.
    w(rule("RegExpr", context="#stay", String=f"(?!{autolink})(?=" + typography() + rf"(?<={re.escape(mark)})\}})[-<>=!+]"))


def after_contexts(w, prefix, color, autolink=AUTOLINK):
    """What follows an escape or a glyph directly has no neighbor before it."""
    for suffix, mark in (("", ""), *((name, op[1]) for name, op, _close in BRACED if op[1] in SIGN_MARKS)):
        for after, target in (("escape", f"#pop!{prefix}AfterGlyph{suffix}"), ("glyph", "#stay")):
            w(f'      <context name="{prefix}After{after.capitalize()}{suffix}" attribute="{color}" '
              'lineEndContext="#pop" fallthroughContext="#pop">')
            w(rule("RegExpr", attribute="Typography", context=target,
                   String=f"(?!{autolink})" + typography(mark, after)))
            w("      </context>")


def image_opener(w, suffix=""):
    # The alternative text of an image with a destination is literal.
    w(rule("RegExpr", attribute="Link", context="ImageText" + suffix, String=STEP_LIMIT
           + "(?(DEFINE)(?<skipcode>" + CODE_SKIP + "))!(?=" + LABEL + DESTINATION + r")\["))


def image_text(w):
    w(rule("RegExpr", attribute="Escape", context="#stay", String=ESCAPE))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"\{%.*?%\}"))
    w(rule("RegExpr", attribute="Code", context="#stay", String=CODE_SPAN))
    w(rule("RegExpr", context="#stay", String=UNMATCHED_RUN))
    w(rule("DetectChar", attribute="Link", context="ImageNested", char="["))


def link_contexts(w, suffix, color):
    w(f'      <context name="ImageText{suffix}" attribute="Link" lineEndContext="#pop">')
    image_text(w)
    w(rule("DetectChar", attribute="Link", context="#pop!LinkTail" + suffix, char="]"))
    w("      </context>")
    w(f'      <context name="LinkText{suffix}" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="#pop!LinkTail" + suffix, String=r"\](?=[(\[{])"))
    w(rule("DetectChar", attribute="Link", context="#pop", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")
    w(f'      <context name="LinkTail{suffix}" attribute="{color}" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="URL", context="#pop!AfterSpan",
           String=r'\((?:[^()\s]|\([^()\s]*\))*(?: (?:"[^"\\]*"|\'[^\'\\]*\') *)?\)'))
    # Complex destinations keep the surrounding color but consume the entire
    # tail, so punctuation in a title cannot close an enclosing style.
    w(rule("RegExpr", attribute=color, context="#pop!AfterSpan", String=DESTINATION))
    w(rule("RegExpr", attribute="Reference", context="#pop!AfterSpan", String=r"\[[^\]]*\]"))
    w(rule("RegExpr", attribute="Attribute", context="#pop", String=ATTR_RUN + r"|\{[^}]*\}"))
    w("      </context>")


def delimiter_run(stop):
    """Leave the final mark of a braced closer for its context (C2-I-057)."""
    if stop in (r"\*\}", r"/\}"):
        mark = stop[:-2]
        return rf"{mark}+(?={stop})|{DELIMITER_RUN}"
    return DELIMITER_RUN


def bounded_styles(w, stop):
    """Style openers inside a context closed by `stop`: a style there closes before it."""
    braced_opener(w, f"(?!{stop})")
    w(rule("RegExpr", context="#stay", String=delimiter_run(stop)))
    w(rule("RegExpr", attribute="Strong", context="StrongSpan", String=style_opener("*", stop=stop)))
    w(rule("RegExpr", attribute="Emphasis", context="EmphSpan", String=style_opener("/", stop=stop)))
    w(rule("RegExpr", context="#stay", String=r"[*/]"))


def title_contexts(w):
    w('      <context name="DivLine" attribute="Div" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"\s*[|\\]"))
    w(rule("RegExpr", attribute="Div Name", context="#stay", String=r"\s*[A-Za-z][\w-]*"))
    w(rule("RegExpr", attribute="Div Title", context="#stay", String=r'\s*"[^"\\`/*{\[!$<>@#:^%=+.(-]*"'))
    w(rule("RegExpr", attribute="Div Title", context="DivTitleStart",
           String=r'\s*"(?=(?:\\.|[^"\\])*")'))
    w(rule("RegExpr", attribute="Attribute", context="#stay", String=r"\s*\{[^}]*\}"))
    w("      </context>")
    after_contexts(w, "Title", "Div Title", TITLE_URL)
    for name, run in (("TitleAfterSpan", rf"(?:{TITLE_ATTR_RUN}|\{{=[A-Za-z0-9_-]+\}})+"), ("TitleAfterMark", TITLE_ATTR_RUN)):
        w(f'      <context name="{name}" attribute="Div Title" lineEndContext="#pop" fallthroughContext="#pop">')
        w(rule("RegExpr", attribute="Attribute", context="#pop", String=run))
        w("      </context>")
    w('      <context name="DivTitleStart" attribute="Div Title" lineEndContext="#pop" '
      'fallthroughContext="#pop!DivTitle">')
    w(rule("RegExpr", attribute="Comment", context="#pop!DivTitle",
           String=r'%%(?!%)(?:\\.|[^"\\])*'))
    w("      </context>")
    w('      <context name="DivTitle" attribute="Div Title" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Div Title", context="TitleAfterEscape", String=r"\\."))
    w(rule("DetectChar", attribute="Div Title", context="#pop", char='"'))
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleInline" attribute="Div Title" lineEndContext="#stay">')
    w(rule("RegExpr", attribute="Comment", context="#stay",
           String=r'(?<=\s)%%(?!%)(?:\\.|[^"\\])*'))
    w(rule("RegExpr", attribute="Editorial", context="TitleAfterMark", String=TITLE_EDITORIAL))
    w(rule("RegExpr", attribute="URL", context="TitleAfterMark", String=TITLE_URL))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=TITLE_COMMENT))
    w(rule("RegExpr", context="#stay", String=TITLE_ATTR_RUN))
    w(rule("RegExpr", attribute="Typography", context="TitleAfterGlyph", String=typography()))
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
        w(rule("RegExpr", attribute=name, context="TitleAfterSpan",
               String=prefix + r'(`++)(?!`)(?:' + SPAN_CHAR + r'|[^"\\])*?(?<!`)\1(?!`)'))
    w(rule("RegExpr", context="#stay", String=UNMATCHED_RUN))
    for _name, opener, closer in BRACED:
        plain = "(?!" + TITLE_ATOM + ")" + r'(?!(?:' + re.escape(closer) + r'|(?<=\s)%%(?!%)))[^"\\`\[]'
        bounded = r'(?:\\.|' + TITLE_ATOM + '|' + code_inside_title + '|' + link_inside_title + '|' + plain + r')*?'
        w(rule("RegExpr", attribute=_name, context=f"TitleBraced_{_name}",
               String=STEP_LIMIT + re.escape(opener) + "(?!" + re.escape(closer) + ")(?=" + bounded + re.escape(closer) + ")"))
    def title_styles(parent=""):
        w(rule("RegExpr", context="#stay", String=delimiter_run(parent)))
        for mark, attr, target in (("*", "Strong", "TitleStrong"), ("/", "Emphasis", "TitleEmph")):
            w(rule("RegExpr", attribute=attr, context=target,
                   String=title_style(mark, code_inside_title, link_inside_title, parent)))

    title_styles()
    w(rule("RegExpr", attribute="Extension", context="TitleExtension",
           String=SIGIL + r'(?<!:):[A-Za-z_](?:[A-Za-z0-9_-]*[A-Za-z0-9])?'
                  r'(?=' + title_label + r')\['))
    w(rule("RegExpr", attribute="Mention", context="#stay", String=SIGIL + "@" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Tag", context="#stay",
           String=SIGIL + r"(?:(?<!\{)|(?<=\\\{)|(?![^{}\n]*\}))#" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Symbol", context="TitleAfterMark",
           String=SIGIL + r":[A-Za-z0-9+-][A-Za-z0-9_+-]*(?<!-):"))
    w(rule("RegExpr", attribute="Footnote", context="TitleAfterMark", String=TITLE_FOOTNOTE))
    w(rule("RegExpr", attribute="Footnote", context="TitleAfterMark",
           String=r'\^\[(?:\\.|[^"\]\\])*\]'))
    w(rule("RegExpr", attribute="Link", context="TitleImage", String=title_image_open))
    w(rule("RegExpr", attribute="Link", context="TitleLink",
           String=title_link_open))
    w(rule("RegExpr", attribute="Cross Reference", context="#stay", String=r'</#[^>"\s]+>'))
    w("      </context>")
    def nested_title_rules(parent_close, parent_attribute):
        for child_name, opener, closer in BRACED:
            plain = ("(?!" + TITLE_ATOM + ")" + r'(?!(?:' + re.escape(closer) + '|' + parent_close +
                     r'|(?<=\s)%%(?!%)))[^"\\`\[]')
            body = r'(?:\\.|' + TITLE_ATOM + '|' + code_inside_title + '|' + link_inside_title + '|' + plain + r')*?'
            w(rule("RegExpr", attribute=child_name, context=f"TitleBraced_{child_name}",
                   String=STEP_LIMIT + re.escape(opener) + "(?!" + re.escape(closer) + ")(?=" + body + re.escape(closer) + ")"))
        title_styles(parent_close)
        w(rule("RegExpr", attribute=parent_attribute, context="#stay", String=r'[*/]|\{(?:[_~^,/*]|(?==))'))

    for name, _opener, closer in BRACED:
        signs = closer[0] in SIGN_MARKS
        escape = "TitleAfterEscape" + (name if signs else "")
        w(f'      <context name="TitleBraced_{name}" attribute="{name}" lineEndContext="#pop">')
        w(rule("RegExpr", attribute=name, context=escape, String=r"\\."))
        w(rule("StringDetect", attribute=name, context="#pop!TitleAfterMark", String=closer))
        if signs:
            signs_before_closer(w, closer[0], "TitleAfterGlyph" + name, TITLE_URL)
        nested_title_rules(re.escape(closer), name)
        w(rule("IncludeRules", context="TitleInline"))
        w("      </context>")
    w('      <context name="TitleLink" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="TitleAfterEscape", String=r"\\."))
    w(rule("DetectChar", attribute="Link", context="TitleLinkNested", char="["))
    w(rule("DetectChar", attribute="Link", context="#pop!TitleLinkTail", char="]"))
    nested_title_rules(r'\]', "Link")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleLinkNested" attribute="Link" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Link", context="TitleAfterEscape", String=r"\\."))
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
    w(rule("RegExpr", attribute="URL", context="#pop!TitleAfterMark", String=title_destination))
    w(rule("RegExpr", attribute="Reference", context="#pop!TitleAfterMark", String=r'\[[^"\]]*\]'))
    w(rule("RegExpr", attribute="Attribute", context="#pop", String=TITLE_ATTR_RUN))
    w("      </context>")
    w('      <context name="TitleExtension" attribute="Extension" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Extension", context="TitleAfterEscape", String=r"\\."))
    w(rule("RegExpr", attribute="Footnote", context="TitleAfterMark", String=TITLE_FOOTNOTE))
    w(rule("RegExpr", attribute="Footnote", context="TitleAfterMark",
           String=r'\^\[(?:\\.|[^"\]\\])*\]'))
    w(rule("RegExpr", attribute="Link", context="TitleImage", String=title_image_open))
    w(rule("RegExpr", attribute="Link", context="TitleLink", String=title_link_open))
    w(rule("DetectChar", attribute="Extension", context="TitleExtensionNested", char="["))
    w(rule("DetectChar", attribute="Extension", context="#pop!TitleAfterMark", char="]"))
    nested_title_rules(r'\]', "Extension")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleExtensionNested" attribute="Extension" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Extension", context="TitleAfterEscape", String=r"\\."))
    w(rule("RegExpr", attribute="Footnote", context="TitleAfterMark", String=TITLE_FOOTNOTE))
    w(rule("RegExpr", attribute="Footnote", context="TitleAfterMark",
           String=r'\^\[(?:\\.|[^"\]\\])*\]'))
    w(rule("RegExpr", attribute="Link", context="TitleImage", String=title_image_open))
    w(rule("RegExpr", attribute="Link", context="TitleLink", String=title_link_open))
    w(rule("DetectChar", attribute="Extension", context="TitleExtensionNested", char="["))
    w(rule("DetectChar", attribute="Extension", context="#pop", char="]"))
    nested_title_rules(r'\]', "Extension")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleStrong" attribute="Strong" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Strong", context="TitleAfterEscape", String=r"\\."))
    w(rule("RegExpr", attribute="Strong", context="#pop!TitleAfterMark",
           String=r'(?<=\S)\*(?![\p{L}\p{N}*])'))
    nested_title_rules(r'\*', "Strong")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")
    w('      <context name="TitleEmph" attribute="Emphasis" lineEndContext="#pop">')
    w(rule("RegExpr", attribute="Emphasis", context="TitleAfterEscape", String=r"\\."))
    w(rule("RegExpr", attribute="Emphasis", context="#pop!TitleAfterMark",
           String=r'(?<=\S)/(?![\p{L}\p{N}/])'))
    nested_title_rules(r'/', "Emphasis")
    w(rule("IncludeRules", context="TitleInline"))
    w("      </context>")


def inline_contexts(w):
    w('      <context name="Inline" attribute="Normal Text" lineEndContext="#stay">')
    w(rule("RegExpr", attribute="Escape", context="AfterEscape", String=ESCAPE))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"\{%.*?%\}"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=LINE_COMMENT))
    # A quoted path or option value may contain `}}`; only an outside pair closes.
    # Curly-quoted paths can contain literal ASCII quotes and backslashes.
    w(rule("RegExpr", attribute="Include", context="#stay",
           String=r'\{\{(?:[^}"\\“]|\\.|"(?:[^"\\]|\\.)*"|“[^”]*”|}(?!}))*\}\}'))
    w(rule("RegExpr", attribute="Math", context="AfterSpan", String=r"\$\$?" + CODE_SPAN))
    w(rule("RegExpr", attribute="Code", context="AfterSpan", String=CODE_SPAN))
    w(rule("RegExpr", context="#stay", String=UNMATCHED_RUN))
    w(rule("RegExpr", attribute="Cross Reference", context="#stay", String=r"</#[^>\s]+>"))
    w(rule("RegExpr", attribute="Mention", context="#stay", String=SIGIL + "@" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Tag", context="#stay", String=SIGIL + r"(?:(?<!\{)|(?<=\\\{)|(?![^{}\n]*\}))#" + RUN_FREE + NAME))
    w(rule("RegExpr", attribute="Extension", context="ExtensionBody",
           String=SIGIL + r":[A-Za-z_](?:[A-Za-z0-9_-]*[A-Za-z0-9])?" + PAIRED + r"\["))
    w(rule("RegExpr", attribute="Symbol", context="AfterMark",
           String=SIGIL + r":[A-Za-z0-9+-][A-Za-z0-9_+-]*(?<!-):"))
    w(rule("RegExpr", attribute="URL", context="AfterMark",
           String=AUTOLINK))
    w(rule("RegExpr", attribute="Footnote", context="AfterMark", String=FOOTNOTE))
    w(rule("RegExpr", attribute="Footnote", context="InlineNote", String=r"\^" + PAIRED + r"\["))
    image_opener(w)
    w(rule("RegExpr", attribute="Link", context="LinkText", String=r"!?" + PAIRED + r"\["))
    w(rule("RegExpr", attribute="Editorial", context="AfterMark", String=EDITORIAL))
    w(rule("RegExpr", context="#stay", String=ATTR_RUN))
    w(rule("RegExpr", attribute="Typography", context="AfterGlyph", String=typography()))
    # Use the same balanced prediction in the consuming context. In
    # particular a closer in code or a link title does not open a style.
    braced_opener(w)
    w(rule("RegExpr", context="#stay", String=DELIMITER_RUN))
    w(rule("RegExpr", attribute="Strong", context="StrongSpan", String=style_opener("*")))
    w(rule("RegExpr", attribute="Emphasis", context="EmphSpan", String=style_opener("/")))
    w("      </context>")

    after_contexts(w, "", "Normal Text")
    w('      <context name="BracedOpen" attribute="Normal Text" lineEndContext="#pop" fallthroughContext="#pop">')
    for name, op, _close in BRACED:
        w(rule("StringDetect", attribute=name, context=f"#pop!Braced_{name}", String=op))
    w("      </context>")

    w('      <context name="InlineNote" attribute="Footnote" lineEndContext="#pop">')
    w(rule("DetectChar", attribute="Footnote", context="#pop!AfterMark", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    w('      <context name="ImageNested" attribute="Link" lineEndContext="#pop">')
    image_text(w)
    w(rule("DetectChar", attribute="Link", context="#pop", char="]"))
    w("      </context>")
    for suffix, color in (("", "Normal Text"), ("Strong", "Strong"), ("Emphasis", "Emphasis")):
        link_contexts(w, suffix, color)

    for name, _op, close in BRACED:
        w(f'      <context name="Braced_{name}" attribute="{name}" lineEndContext="#pop">')
        w(rule("StringDetect", attribute=name, context="#pop!AfterMark", String=close))
        if close[0] in SIGN_MARKS:
            w(rule("RegExpr", attribute="Escape", context="AfterEscape" + name, String=ESCAPE))
            signs_before_closer(w, close[0], "AfterGlyph" + name)
        bounded_styles(w, re.escape(close))
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")

    w('      <context name="ExtensionBody" attribute="Normal Text" lineEndContext="#pop">')
    w(rule("DetectChar", attribute="Extension", context="#pop!AfterMark", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    w('      <context name="AfterSpan" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Attribute", context="#pop", String=rf"(?:{ATTR_BLOCK}|\{{=[A-Za-z0-9_-]+\}})+"))
    w("      </context>")
    # Every other span takes attributes too, but no `{=format}`.
    w('      <context name="AfterMark" attribute="Normal Text" lineEndContext="#pop" '
      'fallthroughContext="#pop">')
    w(rule("RegExpr", attribute="Attribute", context="#pop", String=ATTR_RUN))
    w("      </context>")
    bare_contexts(w)


def within_cell(pattern):
    """Keep a pattern before the next `|`. Only an escape or a code span may hold one."""
    pattern = pattern.replace(PAIRED, CELL_PAIRED)
    parts = re.split("(" + re.escape(CODE_SKIP) + r"|\\\\\.|\\.|\[(?:\\.|[^\]\\])+\]|\.)", pattern)
    for i in range(1, len(parts), 2):
        if parts[i] == ".":
            # Atomic, because `\\|` is an escaped backslash and a separator. A comment closes inside backticks too.
            closer = re.match(r"[*+]\?([%#])", parts[i + 1])
            code = CODE_SKIP.replace("skip", f"skip{i}")
            if closer:
                code = code.replace(r"[^`\n]++", rf"(?:(?!{closer[1]}\}})[^`\n])++")
            parts[i] = r"(?>\\[\\|`]|" + code + r"|[^|\n])"
        elif parts[i].startswith("[^"):
            inner = parts[i][:-1] + "|]"
            # A class that takes a backslash takes an escaped separator too.
            parts[i] = inner if r"\\" in inner else r"(?>\\[\\|]|" + inner + ")"
    return "".join(parts)


def cell_contexts(w):
    """The inline contexts again for table cells, where no construct crosses a `|`."""
    lines = []
    inline_contexts(lines.append)
    contexts = ET.fromstring("<contexts>" + "\n".join(lines) + "</contexts>")
    names = {c.get("name") for c in contexts}
    for context in contexts:
        attrs = {**context.attrib, "name": "Cell" + context.get("name")}
        w("      <context " + " ".join(f"{k}={a(v)}" for k, v in attrs.items()) + ">")
        for r in context:
            attrs = dict(r.attrib)
            *pops, target = attrs["context"].split("!")
            if target in names:
                attrs["context"] = "!".join([*pops, "Cell" + target])
            if attrs.get("String") == LINE_COMMENT:
                attrs["String"] = CELL_COMMENT
            elif r.tag == "RegExpr" and attrs.get("attribute") not in ("Code", "Math"):
                attrs["String"] = within_cell(attrs["String"])
            w(rule(r.tag, **attrs))
        if context.get("name") != "Inline" and context.get("attribute") not in ("Code", "Math"):
            w(rule("DetectChar", attribute="Table Pipe", context="#pop", char="|", lookAhead="true"))
        w("      </context>")


def bare_contexts(w):
    # Close before opening another span of the same kind (C2-I-051).
    for name, attr, mark, other, other_attr in (("StrongSpan", "Strong", "*", "/", "Emphasis"),
                                                ("EmphSpan", "Emphasis", "/", "*", "Strong")):
        w(f'      <context name="{name}" attribute="{attr}" lineEndContext="#pop">')
        m = re.escape(mark)
        braced_opener(w, rf"(?!(?<=\S){m}(?![\p{{L}}\p{{N}}{m}]))")
        # Skip ordinary words in one step even on long lines.
        w(rule("RegExpr", attribute=attr, context="#stay", String=r"[\p{L}\p{N} ]++"))
        w(rule("RegExpr", attribute=attr, context="#stay", String=ATTR_BLOCK))
        image_opener(w, attr)
        w(rule("RegExpr", attribute="Link", context="LinkText" + attr,
               String=r"!?" + PAIRED + r"\[(?!\^)"))
        w(rule("RegExpr", context="#stay", String=DELIMITER_RUN))
        w(rule("RegExpr", attribute=attr, context="#pop!AfterMark",
               String=r"(?<=\S)" + re.escape(mark) + rf"(?![\p{{L}}\p{{N}}{re.escape(mark)}])"))
        w(rule("RegExpr", attribute=other_attr, context="StrongSpan" if other == "*" else "EmphSpan",
               String=style_opener(other, stop=re.escape(mark))))
        w(rule("RegExpr", context="#stay", String=re.escape(other)))
        w(rule("IncludeRules", context="Inline"))
        w("      </context>")
