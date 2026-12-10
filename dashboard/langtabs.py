"""
Which form fields belong to which language, so the panel can show them in language tabs.

Two naming styles exist in the project:
  * ``title_fa`` / ``title_en`` / ``title_ar``  (dashboard models)
  * ``name`` / ``name_en`` / ``name_ar``        (shop, blog, payments: the plain field is Persian)
"""
import re

TAB_LANGS = ("fa", "ar", "en")                     # order of the tabs
TAB_LABELS = {"fa": "فارسی", "ar": "العربية", "en": "English"}   # always written in their own language
_SUFFIX = re.compile(r"^(.+)_(fa|en|ar)$")
_LABEL_NOTE = re.compile(r"\s*\((?:فارسی|English|العربية)\)")


def split(name, names):
    """(language, base name) of a field; language is None for fields shared by all languages."""
    match = _SUFFIX.match(name)
    if match:
        return match.group(2), match.group(1)
    if f"{name}_en" in names or f"{name}_ar" in names:
        return "fa", name
    return None, name


def strip_language_note(label):
    """'عنوان نمایشی (English)' -> 'عنوان نمایشی' (the tab already says which language it is)."""
    return _LABEL_NOTE.sub("", label)


def arrange(fieldsets):
    """
    Split ((title, (field, ...)), ...) into
      panes:  [(language, [(title, [field, ...]), ...]), ...]   one per tab, same field order in every tab
      shared: [(title, [field, ...]), ...]                      fields that have no translation
    """
    names = {n for _, fields in fieldsets for n in fields}
    variants = {}                                   # base -> {language: field name}
    for _, fields in fieldsets:
        for n in fields:
            lang, base = split(n, names)
            if lang:
                variants.setdefault(base, {})[lang] = n

    shared, sections = [], []                       # sections: (title, [base, ...]) ordered by the Persian field
    for title, fields in fieldsets:
        rest, bases = [], []
        for n in fields:
            lang, base = split(n, names)
            if lang is None:
                rest.append(n)
            elif lang == "fa":
                bases.append(base)
        if rest:
            shared.append((title, rest))
        if bases:
            sections.append((title, bases))

    panes = []
    for lang in TAB_LANGS:
        groups = [(title, [variants[b][lang] for b in bases if lang in variants[b]]) for title, bases in sections]
        groups = [(title, fields) for title, fields in groups if fields]
        if groups:
            panes.append((lang, groups))
    return panes, shared


def arrange_sections(fieldsets):
    """
    One entry per fieldset, so every fieldset can become one tab of the edit form:
      [{"title": str, "shared": [field, ...], "langs": [(language, [field, ...]), ...], "lang_first": bool}, ...]

    ``shared``  fields that have no translation.
    ``langs``   the translatable fields of this fieldset, once per language (same order in every language); the
                English / Arabic variants follow their Persian field even when they sit in another fieldset
                (e.g. the "translation" fieldsets), which therefore disappear as separate tabs.
    ``lang_first``  the fieldset starts with a translatable field (a name or title), so those come first.
    """
    names = {n for _, fields in fieldsets for n in fields}
    variants = {}
    for _, fields in fieldsets:
        for n in fields:
            lang, base = split(n, names)
            if lang:
                variants.setdefault(base, {})[lang] = n

    out = []
    for title, fields in fieldsets:
        shared, bases, lang_first = [], [], None
        for n in fields:
            lang, base = split(n, names)
            if lang is None:
                shared.append(n)
            elif lang == "fa":
                bases.append(base)
            else:
                continue
            if lang_first is None:
                lang_first = lang == "fa"
        langs = []
        for lang in TAB_LANGS:
            picked = [variants[b][lang] for b in bases if lang in variants[b]]
            if picked:
                langs.append((lang, picked))
        if shared or langs:
            out.append({"title": title, "shared": shared, "langs": langs, "lang_first": bool(lang_first)})
    return out
