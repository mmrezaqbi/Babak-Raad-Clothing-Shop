import json

from django import template
from django.conf import settings
from django.urls import reverse, translate_url
from django.utils import translation
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

# og:locale wants language_TERRITORY, not just the language code
OG_LOCALES = {"fa": "fa_IR", "en": "en_US", "ar": "ar_AR"}


def _site_root():
    return settings.SITE_URL.rstrip("/")


@register.simple_tag(takes_context=True)
def abs_url_for_lang(context, lang, query=""):
    """
    آدرس کامل صفحهٔ فعلی به زبان lang، بدون query string.
    فقط صفحه‌هایی که یک query مهم دارند (مثل دستهٔ فروشگاه) آن را در `query` می‌دهند: "category=slug".
    """
    request = context['request']
    url = _site_root() + translate_url(request.path, lang)
    return f"{url}?{query}" if query else url


@register.filter
def abs_url(value):
    """
    Absolute URL for a path or a file field's .url (/media/x.jpg -> https://example.com/media/x.jpg).
    Uses SITE_URL, not request.get_host(), so it is right behind a proxy and in the sitemap. "" for empty values.
    """
    if not value:
        return ""
    value = str(value)
    if value.startswith(("http://", "https://")):
        return value
    return _site_root() + "/" + value.lstrip("/")


@register.simple_tag
def og_locale(lang):
    return OG_LOCALES.get(lang, lang)


@register.simple_tag
def og_locale_alternates(current):
    """<meta property="og:locale:alternate"> for the other languages of the site."""
    return format_html_join_meta(
        "og:locale:alternate", [loc for code, loc in OG_LOCALES.items() if code != current])


def format_html_join_meta(prop, values):
    return mark_safe("\n  ".join(
        format_html('<meta property="{}" content="{}">', prop, v) for v in values))


@register.simple_tag
def json_ld(data):
    """
    <script type="application/ld+json"> for a dict. "<" is escaped so the text can never close the <script> tag.
    """
    if not data:
        return ""
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return mark_safe(f'<script type="application/ld+json">{payload}</script>')


@register.simple_tag(takes_context=True)
def organization_jsonld(context):
    """schema.org/Organization + WebSite (with the site search box) for the home page."""
    request = context["request"]
    site = context.get("site")
    root = _site_root()
    name = (getattr(site, "site_name", "") or "Babak Raad")
    lang = getattr(request, "LANGUAGE_CODE", None) or settings.LANGUAGE_CODE
    with translation.override(lang):
        home = reverse("home")
        search_path = reverse("search")
    org = {"@type": "Organization", "@id": root + "/#organization", "name": name, "url": root + home}
    description = getattr(site, "default_meta_description", "") or getattr(site, "tagline", "")
    if description:
        org["description"] = description
    address = getattr(site, "address", "")
    if address:
        org["address"] = {"@type": "PostalAddress", "streetAddress": address}
    logo = getattr(site, "logo", None)
    if logo:
        org["logo"] = abs_url(logo.url)
    phone = getattr(site, "phone", "")
    email = getattr(site, "email", "")
    if phone or email:
        contact = {"@type": "ContactPoint", "contactType": "customer service"}
        if phone:
            contact["telephone"] = phone
        if email:
            contact["email"] = email
        org["contactPoint"] = contact
    same_as = [s.url for s in context.get("social_links", []) if getattr(s, "url", "").startswith("http")]
    if same_as:
        org["sameAs"] = same_as
    website = {
        "@type": "WebSite", "@id": root + "/#website", "name": name, "url": root + home,
        "inLanguage": lang, "publisher": {"@id": root + "/#organization"},
        "potentialAction": {
            "@type": "SearchAction",
            "target": {"@type": "EntryPoint", "urlTemplate": root + search_path + "?q={search_term_string}"},
            "query-input": "required name=search_term_string",
        },
    }
    return json_ld({"@context": "https://schema.org", "@graph": [org, website]})


@register.simple_tag(takes_context=True)
def breadcrumb_jsonld(context, *crumbs):
    """
    schema.org/BreadcrumbList. Pass alternating name, path pairs: {% breadcrumb_jsonld "Home" "/fa/" "Shop" "/fa/shop/" %};
    the last item may be given without a path (the current page).
    """
    request = context["request"]
    items, pos = [], 1
    pairs = list(crumbs)
    while pairs:
        name = pairs.pop(0)
        path = pairs.pop(0) if pairs else request.path
        items.append({"@type": "ListItem", "position": pos, "name": str(name), "item": abs_url(path)})
        pos += 1
    return json_ld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items})


@register.simple_tag(takes_context=True)
def article_jsonld(context, article):
    """schema.org/Article for a blog article (headline, dates, image, author = the site)."""
    request = context["request"]
    site = context.get("site")
    root = _site_root()
    lang = getattr(request, "LANGUAGE_CODE", None) or settings.LANGUAGE_CODE
    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": article.localized_title[:110],
        "description": article.meta_description_or_excerpt,
        "inLanguage": lang,
        "mainEntityOfPage": {"@type": "WebPage", "@id": abs_url(request.path)},
        "author": {"@type": "Organization", "name": getattr(site, "site_name", "") or "Babak Raad"},
        "publisher": {"@type": "Organization", "name": getattr(site, "site_name", "") or "Babak Raad",
                      "@id": root + "/#organization"},
    }
    image = article.localized_featured_image
    if image:
        data["image"] = [abs_url(image.url)]
    if article.published_at:
        data["datePublished"] = article.published_at.isoformat()
    if article.updated_at:
        data["dateModified"] = article.updated_at.isoformat()
    logo = getattr(site, "logo", None)
    if logo:
        data["publisher"]["logo"] = {"@type": "ImageObject", "url": abs_url(logo.url)}
    return json_ld(data)


@register.simple_tag
def itemlist_jsonld(urls, name=""):
    """
    schema.org/ItemList for a listing page (shop, category): `urls` are the addresses of the items shown on the page,
    in order. Search engines use it to understand the page is a product list.
    """
    urls = [u for u in (urls or []) if u]
    if not urls:
        return ""
    data = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "url": abs_url(u)} for i, u in enumerate(urls, start=1)
        ],
    }
    if name:
        data["name"] = str(name)
    return json_ld(data)
