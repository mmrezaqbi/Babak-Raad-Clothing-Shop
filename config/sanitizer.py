"""
Allow-list HTML sanitizer for the rich text written in the panel (articles, product descriptions, site pages).

Nothing from the input is copied through: the output is rebuilt from the allowed tags and attributes only, and all
text and attribute values are escaped again. Unknown tags are removed (their text stays); script, style, SVG and
other active content is removed together with what is inside it.
"""
import re
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit

VOID = {"br", "hr", "img", "source", "wbr", "col"}
ALLOWED = {
    "a", "abbr", "address", "article", "aside", "b", "bdi", "bdo", "blockquote", "br", "caption", "cite", "code",
    "col", "colgroup", "dd", "del", "details", "dfn", "div", "dl", "dt", "em", "figcaption", "figure", "footer",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "i", "iframe", "img", "ins", "kbd", "li", "main", "mark",
    "nav", "ol", "p", "pre", "q", "s", "section", "small", "source", "span", "strong", "sub", "summary", "sup",
    "table", "tbody", "td", "tfoot", "th", "thead", "time", "tr", "u", "ul", "video", "wbr",
}
# Removed with their content. (Void tags such as <embed> are not listed: they have no content to skip.)
DROP_CONTENT = {"script", "style", "template", "noscript", "svg", "math", "object", "applet", "frameset",
                "title", "textarea", "select", "xmp", "noembed", "noframes"}

GLOBAL_ATTRS = {"class", "id", "dir", "lang", "title", "style", "aria-label", "aria-hidden"}
TAG_ATTRS = {
    "a": {"href", "target", "rel", "name"},
    "img": {"src", "alt", "width", "height", "loading", "decoding"},
    "iframe": {"src", "width", "height", "allowfullscreen", "loading"},
    "video": {"src", "poster", "controls", "width", "height", "preload", "playsinline", "muted", "loop"},
    "source": {"src", "type"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
    "col": {"span"},
    "colgroup": {"span"},
    "ol": {"start", "type", "reversed"},
    "li": {"value"},
    "time": {"datetime"},
    "details": {"open"},
}
BOOLEAN_ATTRS = {"allowfullscreen", "controls", "playsinline", "muted", "loop", "reversed", "open"}

# Players that may be embedded: host -> required start of the path.
IFRAME_SOURCES = {
    "www.youtube.com": "/embed/",
    "youtube.com": "/embed/",
    "www.youtube-nocookie.com": "/embed/",
    "player.vimeo.com": "/video/",
    "www.aparat.com": "/video/video/embed/",
    "aparat.com": "/video/video/embed/",
    "www.google.com": "/maps/embed",
}

STYLE_PROPERTIES = {
    "text-align", "text-decoration", "text-indent", "color", "background-color", "font-weight", "font-style",
    "font-size", "line-height", "direction", "vertical-align", "float", "clear", "display", "list-style-type",
    "width", "max-width", "min-width", "height", "max-height", "min-height", "object-fit", "aspect-ratio",
    "margin", "margin-top", "margin-bottom", "margin-left", "margin-right",
    "padding", "padding-top", "padding-bottom", "padding-left", "padding-right",
    "border", "border-top", "border-bottom", "border-left", "border-right", "border-radius", "border-collapse",
    "border-color", "border-style", "border-width",
}
_BAD_STYLE_VALUE = re.compile(r"url\s*\(|expression|javascript:|image-set|@|\\|<|/\*", re.I)
_SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*):", re.I)
_DATA_IMAGE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,[a-z0-9+/=]+$", re.I)

# Opening one of these closes an open tag of the same family, as browsers do with unclosed <p>, <li>, <td> ...
BLOCKS = {"address", "article", "aside", "blockquote", "details", "div", "dl", "figure", "footer", "h1", "h2",
          "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"}
IMPLICIT_CLOSE = {
    "li": ({"li"}, {"ul", "ol"}),
    "dt": ({"dt", "dd"}, {"dl"}),
    "dd": ({"dt", "dd"}, {"dl"}),
    "tr": ({"tr"}, {"table", "thead", "tbody", "tfoot"}),
    "td": ({"td", "th"}, {"tr", "table"}),
    "th": ({"td", "th"}, {"tr", "table"}),
}


def safe_url(value, schemes=("http", "https")):
    """`value` if it is relative or uses one of `schemes`, else None."""
    compact = re.sub(r"[\x00-\x20]", "", value)     # browsers ignore these inside "java\tscript:"
    match = _SCHEME.match(compact)
    if match and match.group(1).lower() not in schemes:
        return None
    return value.strip()


def _iframe_allowed(src):
    try:
        parts = urlsplit(src)
        host = parts.netloc.lower()
    except ValueError:
        return False
    prefix = IFRAME_SOURCES.get(host)       # netloc with "user@" or ":port" never matches
    return (parts.scheme == "https" and prefix is not None and parts.path.startswith(prefix)
            and ".." not in parts.path)


def safe_style(value):
    kept = []
    for declaration in value.split(";"):
        name, sep, val = declaration.partition(":")
        name, val = name.strip().lower(), val.strip()
        if sep and name in STYLE_PROPERTIES and val and not _BAD_STYLE_VALUE.search(val):
            kept.append(f"{name}: {val}")
    return "; ".join(kept)


def _attributes(tag, attrs):
    allowed = GLOBAL_ATTRS | TAG_ATTRS.get(tag, set())
    out = {}
    for name, value in attrs:
        if name not in allowed or name in out:
            continue
        value = value or ""
        if name == "href":
            value = safe_url(value, ("http", "https", "mailto", "tel"))
        elif name in ("src", "poster"):
            if not (tag == "img" and name == "src" and _DATA_IMAGE.match(value.strip())):
                value = safe_url(value)
        elif name == "style":
            value = safe_style(value) or None
        if value is not None:
            out[name] = value
    return out


class _Sanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.open = []          # allowed tags that are open in the output
        self.skip = []          # DROP_CONTENT tags we are inside of

    def handle_starttag(self, tag, attrs):
        if tag in DROP_CONTENT:
            self.skip.append(tag)
            return
        if self.skip or tag not in ALLOWED:
            return
        attributes = _attributes(tag, attrs)
        if tag == "iframe":
            if not _iframe_allowed(attributes.get("src", "")):
                return
            attributes["sandbox"] = "allow-scripts allow-same-origin allow-popups allow-presentation"
            attributes["referrerpolicy"] = "strict-origin-when-cross-origin"
        elif tag == "a" and attributes.get("target"):
            attributes["rel"] = " ".join(sorted(set(attributes.get("rel", "").split()) | {"noopener"}))
        self._close_implicitly(tag)
        text = "".join(f" {k}" if k in BOOLEAN_ATTRS else f' {k}="{escape(v)}"' for k, v in attributes.items())
        self.out.append(f"<{tag}{text}>")
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag in DROP_CONTENT:
            return                          # <svg/>: nothing to skip
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.skip:
            if tag in self.skip:
                del self.skip[len(self.skip) - 1 - self.skip[::-1].index(tag):]
            return
        if tag in self.open:
            self._close_until(tag)

    def handle_data(self, data):
        if not self.skip:
            self.out.append(escape(data, quote=False))

    def _close_until(self, tag):
        while self.open:
            closed = self.open.pop()
            self.out.append(f"</{closed}>")
            if closed == tag:
                return

    def _close_implicitly(self, tag):
        if tag in BLOCKS and "p" in self.open:
            self._close_until("p")
        if tag in IMPLICIT_CLOSE:
            siblings, parents = IMPLICIT_CLOSE[tag]
            for name in reversed(self.open):
                if name in parents:
                    return
                if name in siblings:
                    self._close_until(name)
                    return

    def result(self):
        while self.open:
            self.out.append(f"</{self.open.pop()}>")
        return "".join(self.out)


def sanitize_html(value):
    """A safe version of the HTML fragment `value` (a plain str; the caller marks it safe)."""
    if not value:
        return ""
    parser = _Sanitizer()
    parser.feed(str(value))
    parser.close()
    return parser.result()
