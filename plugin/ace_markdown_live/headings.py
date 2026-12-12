"""GitHub heading anchors: find the source line of a link fragment (ADR-009)."""
import html
import re
import unicodedata

try:
    from urllib.parse import unquote
except ImportError:  # pragma: no cover
    from urllib import unquote

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)+")
_LIST_OR_OTHER = re.compile(r"^ {0,3}(?:[-+*][ \t]|\d{1,9}[.)][ \t]|\||<)")


def heading_text(source):
    """Remove inline Markdown and HTML from the source of a heading."""
    codes = []

    def keep_code(match):
        codes.append(match.group(2).strip())
        return "\x00%d\x00" % (len(codes) - 1)

    text = re.sub(r"(`+)(.+?)(?<!`)\1(?!`)", keep_code, source)
    text = re.sub(r"<!--.*?-->", "", text)
    text = re.sub(r"<((?:https?://|mailto:)[^<>\s]*)>", r"\1", text)
    text = re.sub(r"</?[A-Za-z][^<>]*>", "", text)
    text = re.sub(r"!\[[^\]]*\](\([^()]*(\([^()]*\)[^()]*)*\)|\[[^\]]*\])", "", text)
    text = re.sub(r"\[([^\]]*)\](\([^()]*(\([^()]*\)[^()]*)*\)|\[[^\]]*\])", r"\1", text)
    text = re.sub(r"\[\^[^\]]*\]", "", text)
    text = re.sub(r"\*+|~~", "", text)
    text = re.sub(r"(?<![^\W_])_+(?=\S)|(?<=\S)_+(?![^\W_])", "", text)
    text = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)
    text = html.unescape(text)
    return re.sub("\x00(\\d+)\x00", lambda m: codes[int(m.group(1))], text).strip()


def slugify(text):
    kept = []
    for char in text.lower():
        category = unicodedata.category(char)
        if category[0] in "LNM" or category == "Pc" or char in "- ":
            kept.append(char)
    return "".join(kept).replace(" ", "-")


def headings(text):
    """Return [(line, heading source text)] with zero-based line numbers."""
    lines = text.split("\n")
    found = []
    fence = None
    paragraph = []  # (line, text) of the open paragraph, for setext headings
    start = 0
    in_comment = False

    if lines and lines[0].rstrip() == "---":
        for index in range(1, len(lines)):
            if lines[index].rstrip() in ("---", "..."):
                start = index + 1
                break

    for number in range(start, len(lines)):
        line = lines[number].rstrip("\r")
        if in_comment:
            in_comment = "-->" not in line
            continue
        if fence:
            match = _FENCE.match(_QUOTE.sub("", line))
            if (match and match.group(1)[0] == fence[0]
                    and len(match.group(1)) >= len(fence) and not match.group(2).strip()):
                fence = None
            continue
        bare = _QUOTE.sub("", line)
        match = _FENCE.match(bare)
        if match and not (match.group(1)[0] == "`" and "`" in match.group(2)):
            fence = match.group(1)
            paragraph = []
            continue
        if bare.lstrip().startswith("<!--"):
            in_comment = "-->" not in bare
            paragraph = []
            continue
        match = _ATX.match(bare)
        if match:
            content = re.sub(r"(^|[ \t]+)#+$", "", match.group(2) or "")
            found.append((number, content.strip()))
            paragraph = []
            continue
        match = _SETEXT.match(bare)
        if match and paragraph:
            found.append((paragraph[0][0], " ".join(part for _, part in paragraph)))
            paragraph = []
            continue
        if not bare.strip() or match or _LIST_OR_OTHER.match(bare):
            paragraph = []
        elif paragraph or not bare.startswith(("    ", "\t")):
            paragraph.append((number, bare.strip()))
    return found


def anchors(text):
    """Return [(slug, line)] with the GitHub duplicate suffixes."""
    seen = {}
    result = []
    for line, source in headings(text):
        original = slug = slugify(heading_text(source))
        while slug in seen:
            seen[original] += 1
            slug = "%s-%d" % (original, seen[original])
        seen[slug] = 0
        result.append((slug, line))
    return result


def find_heading_line(text, fragment):
    """Return the zero-based line for a fragment, or None."""
    wanted = unquote(fragment or "").lstrip("#")
    if wanted.startswith("user-content-"):
        wanted = wanted[len("user-content-"):]
    if not wanted:
        return None
    lowered = wanted.lower()
    for slug, line in anchors(text):
        if slug == lowered:
            return line
    pattern = re.compile(
        r"""<[A-Za-z][^<>]*?\s(?:id|name)\s*=\s*(["'])%s\1""" % re.escape(wanted), re.IGNORECASE)
    match = pattern.search(text)
    if match:
        return text.count("\n", 0, match.start())
    return None
