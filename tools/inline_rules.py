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
# A code span opens only at the start of a whole run: escapes are consumed before the code
# rule, and a run it cannot open is consumed whole right after it (in the context's color).
DELIMITER_RUN = r"\*{2,}|/{2,}"
UNMATCHED_RUN = r"`+"
# Inside a code span a backslash is literal, so a backtick after one can still close it.
SPAN_CHAR = r'\\[^`]|\\(?=`)'
# A style lookahead skips a code span whole and takes an unmatched run as text; atomic, so
# it never finds its closer inside a span.
CODE_SKIP = r"(?>(?<skip>`++)(?:(?!(?<!`)\k<skip>(?!`)).)*(?<!`)\k<skip>(?!`)|`++)"

ATTR_PART = (r"""(?:[.#][-0-9A-Za-z_]+|:(?:[0-9A-Za-z]+(?:-[0-9A-Za-z]+)*)?"""
              r"""|[A-Za-z_][-0-9A-Za-z_]*=(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^\t "'\\|}]+)"""
              r"""|[A-Za-z][-0-9A-Za-z_]*)""")
# C2-I-035: even an unattached valid block is an atom.
ATTR_BLOCK = rf"\{{ *{ATTR_PART}(?: +{ATTR_PART})* *\}}"
ATTR_RUN = f"(?:{ATTR_BLOCK})+"


def typography(close=""):
    """The spec's closed set of typographic spellings. A longer run of `-` or `=` at a `<` or
    `>` is text; an opener or an escape starts a new run, the span's `close` ends one."""
    c = re.escape(close)
    end = rf"(?={c}\}})|" if close else ""
    dash = r"(?:(?<![-<])|(?<=\{-)|(?<=\\[-<]))"
    equals = r"(?:(?<![=<])|(?<=\{=)|(?<=\\[=<]))"
    compare = r"(?:(?<![<>=!])|(?<=\{=)|(?<=\\[<>=!]))"
    plus = r"(?:(?<![+-])|(?<=\{[+-])|(?<=\\\+))"
    return (rf"(?:{dash}---?>|{equals}===?>|<(?:---?|===?)>"
            rf"|<---?(?:{end}(?![->]))|<===?(?:{end}(?![=>]))"
            rf"|{compare}[!<>]=(?:{end}(?![<>=!]))|{dash}-{{2,}}(?:{end}(?![->]))"
            rf"|{plus}\+-(?:{end}(?![+-])))" + (rf"(?<!{c}(?=\}}))" if close else r"|\.\.\.|\(tm\)"))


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
LABEL = (r"(?<lbl>\[(?:\\.|\{%.*?%\}|(?&skipcode)|(?&lbl)|"
         + NO_LINE_COMMENT + r"[^\[\]\n\\`])*+\])")
# Both footnote forms end at the bracket, even when parentheses follow.
BRACKET = (r"(?<bracket>\^(?&lbl)|" + FOOTNOTE + "|!?" + LABEL
           + "(?:" + DESTINATION + r"|\[[^\]\n]*\])?)")
# Subroutine calls restore the opening mark when a nested braced form ends.
BRACED_SKIP = (r"(?<bs>\{(?<bo>[_~=^,/*+-])(?!\k<bo>\})(?:\\.|\{%.*?%\}|(?&skipcode)|(?&bracket)|"
               + ATTR_BLOCK + "|" + EDITORIAL + "|" + AUTOLINK + r"|\{(?<unclosed>[_~=^,/*+-])(?!.*?\k<unclosed>\})|(?&bs)|" + NO_LINE_COMMENT
               + r"(?!\k<bo>\})[^\\\n`{]|\{(?![_~=^,/*%+-]))*+\k<bo>\})")


def braced_pattern(boundary=""):
    """C2-I-059: a closer of the parent can win inside a braced opener."""
    return BRACED_SKIP.replace(NO_LINE_COMMENT, NO_LINE_COMMENT + boundary)


def reject_unpaired(w, boundary=""):
    # Consume the opener as text if the enclosing context closes first.
    definitions = "(?(DEFINE)(?<skipcode>" + CODE_SKIP + ")" + BRACKET + ")"
    opener = r"\{[_~=^,/*+-]"
    w(rule("RegExpr", context="#stay",
           String="(?=" + opener + ")(?!" + definitions + braced_pattern(boundary) + ")" + opener))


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
    braced = (r"(?<bs>\{(?<bo>[_~=^,/*+-])(?!\k<bo>\})(?:\\.|(?&skipcode)|(?&bracket)|"
              + TITLE_EDITORIAL + "|" + TITLE_URL + r"|\{(?<unclosed>[_~=^,/*+-])(?!.*?\k<unclosed>\})|(?&bs)|" + NO_LINE_COMMENT + f"(?!{close})"
              + r'(?!\k<bo>\})[^"\\`{])*+\k<bo>\})')
    step = (r'\\.|(?<skipcode>' + code + ')|' + bracket + '|' + TITLE_EDITORIAL + '|' + TITLE_URL + '|' + braced
            + '|' + NO_LINE_COMMENT + rf'[^"{re.escape(mark)}`\[\\]')
    if stop and parent in (r"\*", "/"):
        stop = rf"(?!{parent}(?!{parent}))"
        step = rf"{parent}{{2,}}+|" + step
    return paired_style(mark, step, stop)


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
    return paired_style(mark, step, not_stop)


def link_contexts(w, suffix, color):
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
    reject_unpaired(w, f"(?!{stop})")
    w(rule("RegExpr", context="#stay", String=delimiter_run(stop)))
    w(rule("RegExpr", attribute="Strong", context="StrongSpan", String=style_opener("*", stop=stop)))
    w(rule("RegExpr", attribute="Emphasis", context="EmphSpan", String=style_opener("/", stop=stop)))
    w(rule("RegExpr", context="#stay", String=r"[*/]"))


def title_contexts(w):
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
    w(rule("RegExpr", attribute="Editorial", context="#stay", String=TITLE_EDITORIAL))
    w(rule("RegExpr", attribute="URL", context="#stay", String=TITLE_URL))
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
               String=re.escape(opener) + "(?!" + re.escape(closer) + ")(?=" + bounded + re.escape(closer) + ")"))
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
    w(rule("RegExpr", attribute="Symbol", context="#stay",
           String=SIGIL + r":[A-Za-z0-9+-][A-Za-z0-9_+-]*(?<!-):"))
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=TITLE_FOOTNOTE))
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
                   String=re.escape(opener) + "(?!" + re.escape(closer) + ")(?=" + body + re.escape(closer) + ")"))
        title_styles(parent_close)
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
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=TITLE_FOOTNOTE))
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
    w(rule("RegExpr", attribute="Footnote", context="#stay", String=TITLE_FOOTNOTE))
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


def inline_contexts(w):
    w('      <context name="Inline" attribute="Normal Text" lineEndContext="#stay">')
    w(rule("RegExpr", attribute="Escape", context="#stay", String=r"\\[!-/:-@\[-`{-~]|\\$"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=r"\{%.*?%\}"))
    w(rule("RegExpr", attribute="Comment", context="#stay", String=LINE_COMMENT))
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
    w(rule("RegExpr", attribute="Symbol", context="AfterMark",
           String=SIGIL + r":[A-Za-z0-9+-][A-Za-z0-9_+-]*(?<!-):"))
    w(rule("RegExpr", attribute="URL", context="AfterMark",
           String=AUTOLINK))
    w(rule("RegExpr", attribute="Footnote", context="AfterMark", String=FOOTNOTE))
    w(rule("RegExpr", attribute="Footnote", context="InlineNote", String=r"\^" + PAIRED + r"\["))
    w(rule("RegExpr", attribute="Link", context="LinkText", String=r"!?" + PAIRED + r"\["))
    w(rule("RegExpr", attribute="Editorial", context="AfterMark", String=EDITORIAL))
    w(rule("RegExpr", context="#stay", String=ATTR_RUN + r"|\{(?=--\})"))
    w(rule("RegExpr", attribute="Typography", context="#stay", String=typography()))
    # Use the same balanced prediction in the consuming context. In
    # particular a closer in code or a link title does not open a style.
    reject_unpaired(w)
    for name, op, close in BRACED:
        w(rule("StringDetect", attribute=name, context=f"Braced_{name}", String=op))
    w(rule("RegExpr", context="#stay", String=DELIMITER_RUN))
    w(rule("RegExpr", attribute="Strong", context="StrongSpan", String=style_opener("*")))
    w(rule("RegExpr", attribute="Emphasis", context="EmphSpan", String=style_opener("/")))
    w("      </context>")

    for name, attr in (("CodeSpan", "Code"), ("MathSpan", "Math")):
        w(f'      <context name="{name}" attribute="{attr}" lineEndContext="#pop" dynamic="true">')
        w(rule("RegExpr", attribute=attr, context="#pop!AfterSpan", String=r"(?<!`)%1(?![`])(?=\{)", dynamic="true"))
        w(rule("RegExpr", attribute=attr, context="#pop", String=r"(?<!`)%1(?!`)", dynamic="true"))
        w("      </context>")

    w('      <context name="InlineNote" attribute="Footnote" lineEndContext="#pop">')
    w(rule("DetectChar", attribute="Footnote", context="#pop!AfterMark", char="]"))
    bounded_styles(w, r"\]")
    w(rule("IncludeRules", context="Inline"))
    w("      </context>")

    for suffix, color in (("", "Normal Text"), ("Strong", "Strong"), ("Emphasis", "Emphasis")):
        link_contexts(w, suffix, color)

    for name, _op, close in BRACED:
        w(f'      <context name="Braced_{name}" attribute="{name}" lineEndContext="#pop">')
        w(rule("StringDetect", attribute=name, context="#pop!AfterMark", String=close))
        if close[0] in "=+-":
            w(rule("RegExpr", attribute="Typography", context="#stay", String=typography(close[0])))
            w(rule("RegExpr", attribute=name, context="#stay", String=rf"[-<>=!+](?=[-<>=!+]*{re.escape(close)})"))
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
                code = code.replace("(?:(?!", rf"(?:(?!{closer[1]}\}}|", 1)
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
        reject_unpaired(w, rf"(?!(?<=\S){m}(?![\p{{L}}\p{{N}}{m}]))")
        # Skip ordinary words in one step even on long lines.
        w(rule("RegExpr", attribute=attr, context="#stay", String=r"[\p{L}\p{N} ]++"))
        w(rule("RegExpr", attribute=attr, context="#stay", String=ATTR_BLOCK))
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
