"""
SEO content analyzer of the admin panel. It only *suggests*: there is no score, nothing is saved and nothing
blocks saving. It reads the values of the edit form as they are now (saved or not) and judges, per language,
what a visitor's page would really contain (same fallbacks as the site).
"""
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

from django.conf import settings
from django.utils.html import strip_tags

from blog.models import IMAGE_PLACEHOLDER, Article, ArticleCategory
from config.sanitizer import sanitize_html
from shop.models import Category, Product, ProductImage, split_terms

from .panel_i18n import TEXTS, t

# Guidance, not rules of any search engine.
TITLE_RANGE = (30, 60)
META_RANGE = (70, 160)
MAX_DENSITY = 3.0          # percent of the words
GOOD, WARN, BAD, INFO = "good", "warn", "bad", "info"
LANGS = (("fa", "فارسی"), ("ar", "العربية"), ("en", "English"))


@dataclass(frozen=True)
class Spec:
    model: type
    title: str                  # the field printed as <h1>
    body: str                   # main text of the page ("" = the page shows none)
    body_is_html: bool = True
    min_words: int = 0          # below half of it = BAD, below it = WARN
    links: bool = False         # suggest an internal link
    translated: bool = True


SPECS = {
    "products": Spec(Product, "name", "description", min_words=80),
    "categories": Spec(Category, "name", "description", body_is_html=False, min_words=30),
    "articles": Spec(Article, "title", "content", min_words=300, links=True),
    "article-categories": Spec(ArticleCategory, "name", "", translated=False),
}


# ---------------------------------------------------------------- text
_CHARS = str.maketrans("يىكۀةأإٱ۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "ییکههااا" + "0123456789" * 2)
_MARKS = re.compile(r"[\u064B-\u065F\u0670\u0640]")          # vowel marks and tatweel
_SUFFIXES = {"ها", "های", "هایی", "تر", "ترین"}              # written after a half space: ست‌های = ست


def words(text):
    """Comparable words: Arabic/Persian letter variants, half spaces and punctuation no longer matter."""
    text = _MARKS.sub("", str(text or "").lower().translate(_CHARS))
    return [w for w in re.findall(r"[^\W_]+", text) if w not in _SUFFIXES]


def count_phrase(haystack, phrase):
    n = len(phrase)
    if not n:
        return 0
    return sum(1 for i in range(len(haystack) - n + 1) if haystack[i:i + n] == phrase)


# ---------------------------------------------------------------- HTML
class _Page(HTMLParser):
    BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "blockquote", "figure", "table", "ul", "ol"}

    def __init__(self):
        super().__init__()
        self.text, self.headings, self.images, self.links, self.paragraphs = [], [], [], [], []
        self._heading = self._p = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in self.BLOCK:
            self.text.append("\n")
        if re.fullmatch(r"h[1-6]", tag):
            self._heading = [int(tag[1]), ""]
            self.headings.append(self._heading)
        elif tag == "p":
            self._p = [""]
            self.paragraphs.append(self._p)
        elif tag == "img":
            self.images.append((attrs.get("alt") or "").strip())
        elif tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"].strip())

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self.text.append("\n")
        if re.fullmatch(r"h[1-6]", tag):
            self._heading = None
        elif tag == "p":
            self._p = None

    def handle_data(self, data):
        self.text.append(data)
        if self._heading:
            self._heading[1] += data
        if self._p:
            self._p[0] += data


def parse_body(value, is_html):
    page = _Page()
    if is_html:
        page.feed(sanitize_html(IMAGE_PLACEHOLDER.sub("", value or "")))    # what the site really prints
        page.close()
    else:
        page.text.append(value or "")
    plain = "".join(page.text)
    first = next((p[0] for p in page.paragraphs if p[0].strip()), "")
    if not first:
        first = next((line for line in plain.split("\n") if line.strip()), "")
    return page, plain, first


def link_kind(href):
    parts = urlsplit(href)
    if parts.scheme and parts.scheme not in ("http", "https"):
        return None                                                          # mailto:, tel: ...
    if not parts.netloc:
        return "internal" if parts.path else None                           # "#section" is not a link to a page
    host = (urlsplit(settings.SITE_URL).hostname or "").removeprefix("www.")
    return "internal" if (parts.hostname or "").removeprefix("www.") == host else "external"


# ---------------------------------------------------------------- reading the form
class Values:
    """Posted form values, with the saved object for anything the form does not have."""

    def __init__(self, data, obj):
        self.data, self.obj = data, obj

    def raw(self, name):
        if name in self.data:
            return str(self.data.get(name) or "").strip()
        return str(getattr(self.obj, name, "") or "").strip()

    def own(self, base, lang):
        return self.raw(base if lang == "fa" else f"{base}_{lang}")

    def shown(self, base, lang):
        """Like shop.models.localized: an empty translation shows the Persian text."""
        return self.own(base, lang) or self.raw(base)

    def rows(self, prefix):
        """Rows of one inline table that are not marked for deletion."""
        try:
            total = min(int(self.data.get(f"{prefix}-TOTAL_FORMS", 0)), 200)
        except ValueError:
            return
        for i in range(total):
            key = f"{prefix}-{i}-"
            if not self.data.get(key + "DELETE"):
                yield lambda name, key=key: str(self.data.get(key + name) or "").strip()


def _check(level, label, text, **kw):
    return {"level": level, "label": t(label), "text": t(text).format(**kw)}


# ---------------------------------------------------------------- the checks
def _keyword_terms(values, lang):
    focus = values.raw("focus_keyword")
    terms = [x for x in [focus, *split_terms(values.raw("focus_keyword_synonyms"))] if x]
    if lang == "en":            # there is one keyword field for all languages: only Latin terms fit English text
        terms = [x for x in terms if re.search(r"[A-Za-z]", x)]
    elif lang == "ar":
        terms = []
    return focus, [words(x) for x in terms if words(x)]


def _has(text, terms):
    tokens = words(text)
    return any(count_phrase(tokens, term) for term in terms)


def _duplicates(spec, obj, lang, title, meta):
    """Other live pages with the same title / meta description in this language."""
    same_title, same_meta = [], []
    for other_spec in SPECS.values():
        model = other_spec.model
        qs = model.objects.all()
        if model is Article:
            qs = qs.filter(status=Article.Status.PUBLISHED, noindex=False)
        else:
            qs = qs.filter(is_active=True)
        if model is spec.model and obj.pk:
            qs = qs.exclude(pk=obj.pk)
        bases = [other_spec.title, "seo_title", "meta_description"]
        excerpt = {Article: ["excerpt", "content"]}.get(model, ["description"])
        fields = list(bases + excerpt)
        if other_spec.translated:
            fields += [f"{b}_{x}" for b in bases + excerpt for x in ("en", "ar")]
        for row in qs.values(*fields):
            def shown(base):
                return (row.get(f"{base}_{lang}") if lang != "fa" else "") or row[base] or ""
            name = shown(other_spec.title)
            if words(shown("seo_title") or name) == words(title) and words(title):
                same_title.append(name)
            other_meta = shown("meta_description")
            if not other_meta:
                for base in excerpt:
                    other_meta = strip_tags(IMAGE_PLACEHOLDER.sub("", shown(base)))[:160]
                    if other_meta:
                        break
            if words(meta) and words(other_meta) == words(meta):
                same_meta.append(name)
    return same_title, same_meta


def analyze_language(spec, values, lang, site_name):
    obj = values.obj
    h1 = values.shown(spec.title, lang) if spec.translated else values.raw(spec.title)
    if spec.translated and lang != "fa":
        own = [values.own(b, lang) for b in (spec.title, spec.body, "seo_title", "meta_description")]
        if not any(own):
            return [_check(INFO, "ترجمه", "برای این زبان ترجمه‌ای ثبت نشده است؛ سایت متن فارسی را نشان می‌دهد.")]
    get = values.shown if spec.translated else (lambda base, _lang: values.raw(base))
    body = get(spec.body, lang) if spec.body else ""
    body_translated = lang == "fa" or not spec.body or bool(values.own(spec.body, lang)) or not values.raw(spec.body)

    seo_title = get("seo_title", lang)
    title = seo_title or h1
    meta = get("meta_description", lang)
    page, plain, first = parse_body(body, spec.body_is_html)
    out = []

    # --- title and description --------------------------------------------------
    low, high = TITLE_RANGE
    full = len(f"{title} - {site_name}")
    if not title:
        out.append(_check(BAD, "عنوان سئو", "عنوان خالی است."))
    else:
        level = GOOD if low <= len(title) <= high else WARN
        out.append(_check(level, "طول عنوان سئو",
                          "{n} نویسه (پیشنهاد: {low} تا {high})؛ با نام سایت {full} نویسه.",
                          n=len(title), low=low, high=high, full=full))
    if not seo_title:
        out.append(_check(INFO, "عنوان سئو", "عنوان سئو نوشته نشده؛ نام/عنوان صفحه استفاده می‌شود."))
    elif lang != "fa" and spec.translated and not values.own("seo_title", lang):
        out.append(_check(BAD, "عنوان سئو", "عنوان سئوی این زبان خالی است و عنوان سئوی فارسی نمایش داده می‌شود."))

    low, high = META_RANGE
    if not meta:
        out.append(_check(WARN, "توضیحات متا", "نوشته نشده؛ سایت بخشی از ابتدای متن را به‌جای آن می‌گذارد."))
    else:
        level = GOOD if low <= len(meta) <= high else WARN
        out.append(_check(level, "طول توضیحات متا", "{n} نویسه (پیشنهاد: {low} تا {high}).", n=len(meta), low=low, high=high))
        if lang != "fa" and spec.translated and not values.own("meta_description", lang):
            out.append(_check(BAD, "توضیحات متا", "توضیحات متای این زبان خالی است و متن فارسی نمایش داده می‌شود."))

    effective_meta = meta
    if not effective_meta:
        excerpt = get("excerpt", lang) if spec.model is Article else ""
        effective_meta = strip_tags(excerpt)[:160] or strip_tags(IMAGE_PLACEHOLDER.sub("", body))[:160]
    same_title, same_meta = _duplicates(spec, obj, lang, title, effective_meta)
    for found, label, text in ((same_title, "عنوان تکراری", "عنوان این صفحه با این موارد یکی است: {names}"),
                               (same_meta, "توضیحات متای تکراری", "توضیحات متا با این موارد یکی است: {names}")):
        if found:
            out.append(_check(BAD, label, text, names="، ".join(found[:5])))
    if values.data.get("noindex"):
        out.append(_check(INFO, "noindex", "این صفحه برای موتورهای جست‌وجو ایندکس نمی‌شود."))

    # --- keyword ----------------------------------------------------------------
    focus, terms = _keyword_terms(values, lang)
    if not focus:
        out.append(_check(WARN, "کلیدواژه کانونی", "ثبت نشده؛ بررسی‌های کلیدواژه انجام نشد."))
    elif not terms:
        out.append(_check(INFO, "کلیدواژه کانونی",
                          "کلیدواژه برای زبان فارسی است؛ بررسی آن در این زبان انجام نشد (برای انگلیسی، مترادف انگلیسی اضافه کنید)."))
    else:
        places = [("کلیدواژه در عنوان سئو", title), ("کلیدواژه در H1", h1)]
        if spec.body and body_translated:
            places.append(("کلیدواژه در پاراگراف اول", first))
        for label, text in places:
            found = _has(text, terms)
            out.append(_check(GOOD if found else WARN, label, "وجود دارد." if found else "دیده نشد."))
        if meta:
            found = _has(meta, terms)
            out.append(_check(GOOD if found else INFO, "کلیدواژه در توضیحات متا", "وجود دارد." if found else "دیده نشد."))

    # --- body -------------------------------------------------------------------
    if spec.body and not body_translated:
        out.append(_check(WARN, "محتوا", "متن این زبان ترجمه نشده؛ متن فارسی نمایش داده می‌شود."))
    elif spec.body:
        tokens = words(plain)
        total = len(tokens)
        if total >= spec.min_words:
            out.append(_check(GOOD, "طول محتوا", "{n} کلمه.", n=total))
        else:
            out.append(_check(BAD if total < spec.min_words / 2 else WARN, "محتوای کوتاه",
                              "{n} کلمه (پیشنهاد: دست‌کم {low}).", n=total, low=spec.min_words))
        if terms and total:
            found = [(count_phrase(tokens, term), len(term)) for term in terms]
            hits = sum(n for n, _ in found)
            density = 100 * sum(n * size for n, size in found) / total
            if not hits:
                level, text = WARN, "کلیدواژه در متن دیده نشد."
            elif density > MAX_DENSITY and hits >= 4:
                level, text = WARN, "{n} بار ({d}٪)؛ تکرار زیاد است و ممکن است غیرطبیعی به نظر برسد."
            else:
                level, text = INFO, "{n} بار ({d}٪)."
            out.append(_check(level, "تکرار کلیدواژه", text, n=hits, d=f"{density:.1f}"))
        related = [x for x in split_terms(values.raw("related_keywords")) if words(x)]
        if related and lang == "fa":
            missing = [x for x in related if not count_phrase(tokens, words(x))]
            if missing:
                out.append(_check(INFO, "کلمات مرتبط", "در متن نیامده‌اند: {names}", names="، ".join(missing[:8])))
            else:
                out.append(_check(GOOD, "کلمات مرتبط", "همه در متن آمده‌اند."))

    if spec.body and body_translated and spec.body_is_html:
        levels = [level for level, _ in page.headings]
        problems = []
        if 1 in levels:
            problems.append(_check(BAD, "ساختار تیترها", "متن H1 دارد؛ صفحه خودش یک H1 دارد. از H2 استفاده کنید."))
        previous = 1
        for level in levels:
            if level > previous + 1:
                problems.append(_check(WARN, "ساختار تیترها", "پرش از H{a} به H{b}.", a=previous, b=level))
                break
            previous = level
        if any(not text.strip() for _, text in page.headings):
            problems.append(_check(WARN, "ساختار تیترها", "تیتر خالی وجود دارد."))
        if not levels and len(words(plain)) > 300:
            problems.append(_check(WARN, "ساختار تیترها", "متن بلند است و تیتر H2 ندارد."))
        if problems:
            out += problems
        elif levels:
            out.append(_check(GOOD, "ساختار تیترها", "مرتب است."))

        kinds = [link_kind(href) for href in page.links]
        inner, outer = kinds.count("internal"), kinds.count("external")
        level = WARN if spec.links and not inner else INFO
        out.append(_check(level, "لینک‌ها", "داخلی: {a}، خارجی: {b}.", a=inner, b=outer))

    # --- pictures ---------------------------------------------------------------
    missing, total = _missing_alts(spec, values, lang, page if body_translated else None)
    if missing:
        out.append(_check(WARN, "متن جایگزین تصاویر (Alt)", "{n} تصویر از {total} تصویر Alt اختصاصی ندارد.",
                          n=missing, total=total))
    elif total:
        out.append(_check(GOOD, "متن جایگزین تصاویر (Alt)", "همهٔ {total} تصویر Alt دارند.", total=total))
    return out


def _missing_alts(spec, values, lang, page):
    """(pictures without their own alt text, pictures checked). The featured picture of a product uses its name."""
    alts = list(page.images) if page else []
    suffix = "" if lang == "fa" else f"_{lang}"
    if spec.model is Article:
        if getattr(values.obj, "featured_image", None) or values.data.get("has_file:featured_image"):
            alts.append(values.own("featured_image_alt", lang))
        for row in values.rows(values.data.get("seo_gallery", "")):
            if row("id") or row("has_file:image"):
                alts.append(row(f"alt_text{suffix}"))
    elif spec.model is Product:
        saved = {}
        if values.obj.pk:
            saved = {str(g.pk): g for g in ProductImage.objects.filter(product=values.obj)}
        for row in values.rows(values.data.get("seo_gallery", "")):
            picture = row(f"has_file:image{suffix}") or getattr(saved.get(row("id")), f"image{suffix}", None)
            if picture:                                     # every language has its own gallery
                alts.append(row(f"alt_text{suffix}"))
    return sum(1 for a in alts if not a), len(alts)


def analyze(key, obj, data, site_name):
    """[{code, label, checks: [{level, label, text}], counts}] for every language of the page."""
    spec = SPECS[key]
    values = Values(data, obj)
    report = []
    for code, label in LANGS:
        if code != "fa" and not spec.translated:
            continue
        checks = analyze_language(spec, values, code, site_name)
        order = {BAD: 0, WARN: 1, INFO: 2, GOOD: 3}
        checks.sort(key=lambda c: order[c["level"]])
        counts = {level: sum(c["level"] == level for c in checks) for level in (BAD, WARN)}
        report.append({"code": code, "label": label, "checks": checks, "counts": counts})
    return report


# ---------------------------------------------------------------- panel texts (English, Arabic)
TEXTS.update({
    "تحلیل سئو": ("SEO analysis", "تحليل السيو"),
    "تحلیل محتوای فعلی فرم": ("Analyse the form as it is now", "حلّل محتوى النموذج الحالي"),
    "این‌ها پیشنهاد هستند، نه امتیاز؛ ذخیره‌کردن را متوقف نمی‌کنند و چیزی را تغییر نمی‌دهند.": (
        "These are suggestions, not a score; they change nothing and never block saving.",
        "هذه اقتراحات وليست درجة؛ لا تغيّر شيئًا ولا تمنع الحفظ."),
    "تحلیل انجام نشد؛ دوباره تلاش کنید.": ("The analysis failed; try again.", "تعذّر التحليل؛ أعد المحاولة."),
    "مشکل": ("problems", "مشاكل"), "هشدار": ("warnings", "تحذيرات"),
    "خوب": ("Good", "جيد"), "توجه": ("Warning", "تنبيه"), "ایراد": ("Problem", "خطأ"), "نکته": ("Note", "ملاحظة"),
    "ترجمه": ("Translation", "الترجمة"),
    "برای این زبان ترجمه‌ای ثبت نشده است؛ سایت متن فارسی را نشان می‌دهد.": (
        "No translation for this language; the site shows the Persian text.", "لا توجد ترجمة لهذه اللغة؛ يعرض الموقع النص الفارسي."),
    "عنوان سئو": ("SEO title", "عنوان السيو"),
    "عنوان خالی است.": ("The title is empty.", "العنوان فارغ."),
    "طول عنوان سئو": ("SEO title length", "طول عنوان السيو"),
    "{n} نویسه (پیشنهاد: {low} تا {high})؛ با نام سایت {full} نویسه.": (
        "{n} characters (suggested: {low} to {high}); {full} with the site name.",
        "{n} حرفًا (المقترح: {low} إلى {high})؛ {full} مع اسم الموقع."),
    "عنوان سئو نوشته نشده؛ نام/عنوان صفحه استفاده می‌شود.": (
        "No SEO title; the page's name/title is used.", "لا يوجد عنوان سيو؛ يُستخدم اسم الصفحة."),
    "عنوان سئوی این زبان خالی است و عنوان سئوی فارسی نمایش داده می‌شود.": (
        "This language has no SEO title, so the Persian SEO title is shown.", "لا يوجد عنوان سيو لهذه اللغة فيظهر العنوان الفارسي."),
    "توضیحات متا": ("Meta description", "الوصف التعريفي"),
    "نوشته نشده؛ سایت بخشی از ابتدای متن را به‌جای آن می‌گذارد.": (
        "Not written; the site uses the start of the text instead.", "غير مكتوب؛ يستخدم الموقع بداية النص."),
    "طول توضیحات متا": ("Meta description length", "طول الوصف التعريفي"),
    "{n} نویسه (پیشنهاد: {low} تا {high}).": ("{n} characters (suggested: {low} to {high}).", "{n} حرفًا (المقترح: {low} إلى {high})."),
    "توضیحات متای این زبان خالی است و متن فارسی نمایش داده می‌شود.": (
        "This language has no meta description, so the Persian one is shown.", "لا يوجد وصف تعريفي لهذه اللغة فيظهر الفارسي."),
    "عنوان تکراری": ("Duplicate title", "عنوان مكرر"),
    "عنوان این صفحه با این موارد یکی است: {names}": ("Same title as: {names}", "العنوان نفسه في: {names}"),
    "توضیحات متای تکراری": ("Duplicate meta description", "وصف تعريفي مكرر"),
    "توضیحات متا با این موارد یکی است: {names}": ("Same meta description as: {names}", "الوصف نفسه في: {names}"),
    "این صفحه برای موتورهای جست‌وجو ایندکس نمی‌شود.": ("Search engines do not index this page.", "لا تفهرس محركات البحث هذه الصفحة."),
    "کلیدواژه کانونی": ("Focus keyword", "الكلمة الرئيسية"),
    "ثبت نشده؛ بررسی‌های کلیدواژه انجام نشد.": ("Not set; keyword checks were skipped.", "غير محددة؛ لم تُفحص الكلمة."),
    "کلیدواژه برای زبان فارسی است؛ بررسی آن در این زبان انجام نشد (برای انگلیسی، مترادف انگلیسی اضافه کنید).": (
        "The keyword is Persian, so it was not checked here (for English, add an English synonym).",
        "الكلمة الرئيسية فارسية فلم تُفحص هنا (للإنجليزية أضف مرادفًا إنجليزيًا)."),
    "کلیدواژه در عنوان سئو": ("Keyword in SEO title", "الكلمة في عنوان السيو"),
    "کلیدواژه در H1": ("Keyword in H1", "الكلمة في H1"),
    "کلیدواژه در پاراگراف اول": ("Keyword in first paragraph", "الكلمة في الفقرة الأولى"),
    "کلیدواژه در توضیحات متا": ("Keyword in meta description", "الكلمة في الوصف التعريفي"),
    "وجود دارد.": ("Present.", "موجودة."), "دیده نشد.": ("Not found.", "غير موجودة."),
    "محتوا": ("Content", "المحتوى"),
    "متن این زبان ترجمه نشده؛ متن فارسی نمایش داده می‌شود.": (
        "The text is not translated; the Persian text is shown.", "النص غير مترجم؛ يظهر النص الفارسي."),
    "طول محتوا": ("Content length", "طول المحتوى"), "{n} کلمه.": ("{n} words.", "{n} كلمة."),
    "محتوای کوتاه": ("Thin content", "محتوى قصير"),
    "{n} کلمه (پیشنهاد: دست‌کم {low}).": ("{n} words (suggested: at least {low}).", "{n} كلمة (المقترح: {low} على الأقل)."),
    "تکرار کلیدواژه": ("Keyword use", "تكرار الكلمة"),
    "کلیدواژه در متن دیده نشد.": ("The keyword is not in the text.", "الكلمة غير موجودة في النص."),
    "{n} بار ({d}٪)؛ تکرار زیاد است و ممکن است غیرطبیعی به نظر برسد.": (
        "{n} times ({d}%); this may read as unnatural repetition.", "{n} مرات ({d}%)؛ قد يبدو التكرار غير طبيعي."),
    "{n} بار ({d}٪).": ("{n} times ({d}%).", "{n} مرات ({d}%)."),
    "کلمات مرتبط": ("Related keywords", "الكلمات ذات الصلة"),
    "در متن نیامده‌اند: {names}": ("Not in the text: {names}", "غير موجودة في النص: {names}"),
    "همه در متن آمده‌اند.": ("All are in the text.", "كلها موجودة في النص."),
    "ساختار تیترها": ("Heading structure", "بنية العناوين"),
    "متن H1 دارد؛ صفحه خودش یک H1 دارد. از H2 استفاده کنید.": (
        "The text has an H1; the page already has one. Use H2.", "النص يحتوي H1 والصفحة لديها واحد؛ استخدم H2."),
    "پرش از H{a} به H{b}.": ("Jumps from H{a} to H{b}.", "قفزة من H{a} إلى H{b}."),
    "تیتر خالی وجود دارد.": ("There is an empty heading.", "يوجد عنوان فارغ."),
    "متن بلند است و تیتر H2 ندارد.": ("Long text without any H2.", "نص طويل بلا عناوين H2."),
    "مرتب است.": ("In order.", "مرتبة."),
    "لینک‌ها": ("Links", "الروابط"), "داخلی: {a}، خارجی: {b}.": ("Internal: {a}, external: {b}.", "داخلية: {a}، خارجية: {b}."),
    "متن جایگزین تصاویر (Alt)": ("Image alt text", "النص البديل للصور"),
    "{n} تصویر از {total} تصویر Alt اختصاصی ندارد.": (
        "{n} of {total} images have no alt text of their own.", "{n} من {total} صورة بلا نص بديل خاص."),
    "همهٔ {total} تصویر Alt دارند.": ("All {total} images have alt text.", "كل الصور ({total}) لها نص بديل."),
})
