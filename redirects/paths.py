"""
How addresses are written in redirect rules, and how a rule (or a chain of rules) is followed.

An address without a language prefix ("/product/x/") stands for all languages: the visitor keeps the language
they came with. One with a prefix ("/fa/product/x/") is for that language only and wins over the general one.
"""
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from django.conf import settings

LANGS = tuple(code for code, _ in settings.LANGUAGES)
_PREFIX = re.compile(rf"^/({'|'.join(LANGS)})(/.*)$")
TRACKING = re.compile(r"^(utm_\w+|gclid|fbclid|yclid|msclkid)$")
MAX_HOPS = 10


def split_lang(path):
    match = _PREFIX.match(path)
    return (match.group(1), match.group(2)) if match else (None, path)


def clean_query(query):
    pairs = sorted((k, v) for k, v in parse_qsl(query, keep_blank_values=True) if not TRACKING.match(k))
    return "&".join(f"{k}={v}" for k, v in pairs)


def site_host(host):
    own = (urlsplit(settings.SITE_URL).hostname or "").removeprefix("www.")
    return bool(own) and (host or "").removeprefix("www.") == own


def normalize(value):
    """
    One spelling per address: readable (not %-encoded), our own domain removed, a leading and a trailing slash,
    sorted query. Addresses of other sites are returned as they are. Raises ValueError for unusable input.
    """
    value = (value or "").strip()
    if not value or any(c in value for c in "\\\r\n\t"):
        raise ValueError(value)
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError(value)
        if not site_host(parts.hostname):
            return value
    path = "/" + unquote(parts.path).lstrip("/")
    if not path.endswith("/") and "." not in path.rsplit("/", 1)[-1]:
        path += "/"
    query = clean_query(parts.query)
    return f"{path}?{query}" if query else path


def is_external(address):
    return not address.startswith("/")


def follow(lang, path, query, fetch, with_bare_path=True):
    """
    Follow the rules from one requested address to the end, so the visitor gets ONE redirect, never a chain.
    `fetch(keys)` returns {old_path: (new_path, status, pk)}. Returns (target, status, pk of the first rule),
    None when no rule fits, and raises LoopError when the rules run in a circle.
    """
    prefix = f"/{lang}" if lang else ""
    first, status, seen = None, 301, set()
    for _hop in range(MAX_HOPS):
        keys = []
        for p in ([f"{path}?{query}"] if query else []) + ([path] if with_bare_path or not query else []):
            keys += [prefix + p, p] if prefix else [p]
        rules = fetch(keys)
        key = next((k for k in keys if k in rules), None)
        if key is None:
            break
        here = (lang, path, query)
        seen.add(here)
        new, code, pk = rules[key]
        first = first or pk
        status = 302 if code == 302 else status
        if is_external(new):
            return new, status, first
        parts = urlsplit(new)
        new_lang, path = split_lang(parts.path)
        lang = new_lang or lang
        prefix = f"/{lang}" if lang else ""
        query, with_bare_path = parts.query, True
        if (lang, path, query) in seen:
            raise LoopError
    else:
        raise LoopError
    if first is None:
        return None
    return prefix + path + (f"?{query}" if query else ""), status, first


class LoopError(Exception):
    pass
