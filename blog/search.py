"""
Site search (products + articles) used by the live header box and the full results page.

Products are priced in the visitor's currency exactly like on the home page, so a product
without a price in that currency is not offered. Only active products and published
articles are searched.
"""
import re
from decimal import ROUND_HALF_UP, Decimal

from django.core.paginator import Paginator
from django.db.models import Avg, Case, Count, IntegerField, Q, Value, When
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import get_language

from localdates import calendars
from shop.currency import format_money
from shop.models import Review

from .homepage import _cards, _catalog
from .models import Article

MIN_CHARS = 2
MAX_CHARS = 100
MAX_TERMS = 6

KINDS = ("all", "products", "articles")
SORTS = ("relevance", "newest", "oldest")

SUGGEST_PRODUCTS = 5
SUGGEST_ARTICLES = 3
PER_PAGE = {"products": 12, "articles": 9}
ALL_PRODUCTS = 8
ALL_ARTICLES = 3

PRODUCT_NAME_FIELDS = ("name", "name_en", "name_ar")
PRODUCT_FIELDS = PRODUCT_NAME_FIELDS + (
    "sku", "focus_keyword", "related_keywords",
    "categories__name", "categories__name_en", "categories__name_ar",
)
ARTICLE_NAME_FIELDS = ("title", "title_en", "title_ar")
ARTICLE_FIELDS = ARTICLE_NAME_FIELDS + (
    "excerpt", "excerpt_en", "excerpt_ar", "focus_keyword", "related_keywords",
)

# Persian and Arabic keyboards type different code points for the same letter.
_TO_PERSIAN = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک"})
_TO_ARABIC = str.maketrans({"ی": "ي", "ک": "ك"})


def normalize_query(raw):
    text = re.sub(r"\s+", " ", raw or "").strip()
    return text[:MAX_CHARS].strip()


def _variants(text):
    return {text, text.translate(_TO_PERSIAN), text.translate(_TO_ARABIC)}


def _any_field(text, fields):
    q = Q()
    for variant in _variants(text):
        for field in fields:
            q |= Q(**{f"{field}__icontains": variant})
    return q


def _match_all_terms(qs, query, fields):
    """Every word must appear in at least one of the fields."""
    for term in query.split(" ")[:MAX_TERMS]:
        qs = qs.filter(_any_field(term, fields))
    return qs


def _rank(qs, query, name_fields):
    """0 = the whole phrase is in the name/title, 1 = only the separate words match somewhere."""
    return qs.annotate(rank=Case(
        When(_any_field(query, name_fields), then=Value(0)),
        default=Value(1), output_field=IntegerField()))


def search_products(query, currency, sort="relevance"):
    qs = _match_all_terms(_catalog(currency), query, PRODUCT_FIELDS).distinct()
    if sort == "oldest":
        return qs.order_by("created_at", "pk")
    if sort == "newest":
        return qs.order_by("-created_at", "-pk")
    return _rank(qs, query, PRODUCT_NAME_FIELDS).order_by("rank", "-created_at", "-pk")


def search_articles(query, sort="relevance"):
    qs = _match_all_terms(Article.objects.published(), query, ARTICLE_FIELDS)
    if sort == "oldest":
        return qs.order_by("published_at", "pk")
    if sort == "newest":
        return qs.order_by("-published_at", "-pk")
    return _rank(qs, query, ARTICLE_NAME_FIELDS).order_by("rank", "-published_at", "-pk")


def article_url(article):
    return reverse("article_detail", kwargs={"slug": article.slug})


# --- live suggestions (JSON) -------------------------------------------------

def _product_json(card, currency):
    language = get_language()
    return {
        "type": "product",
        "title": card.product.localized_name,
        "url": card.product.get_absolute_url(),
        "image": card.image.url if card.image else "",
        "meta": card.category,
        "price": format_money(card.final, currency, language),
        "old_price": format_money(card.regular, currency, language) if card.on_sale else "",
    }


def _article_json(article):
    image = article.localized_featured_image
    return {
        "type": "article",
        "title": article.localized_title,
        "url": article_url(article),
        "image": image.url if image else "",
        "meta": calendars.format_date(article.published_at, "j F Y") if article.published_at else "",
        "price": "",
        "old_price": "",
    }


def suggest(query, currency):
    products = _cards(list(search_products(query, currency)[:SUGGEST_PRODUCTS]), currency)
    articles = list(search_articles(query)[:SUGGEST_ARTICLES])
    return {
        "query": query,
        "products": [_product_json(c, currency) for c in products],
        "articles": [_article_json(a) for a in articles],
        "all_url": f"{reverse('search')}?{urlencode({'q': query})}",
    }


# --- results page ------------------------------------------------------------

def _ratings(product_ids):
    rows = (Review.objects.filter(product_id__in=list(product_ids), status=Review.Status.APPROVED)
            .order_by().values("product").annotate(avg=Avg("rating"), n=Count("id")))
    return {r["product"]: (Decimal(str(r["avg"])).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP), r["n"])
            for r in rows}


def _product_items(cards):
    """[{'card', 'hover', 'rating', 'reviews'}]: card + second picture for the hover effect + stars."""
    rated = _ratings(c.product.pk for c in cards)
    items = []
    for card in cards:
        main = card.image.name if card.image else None
        hover = next((img for img in (g.localized_image for g in card.product.gallery.all())
                      if img and img.name != main), None)
        avg, count = rated.get(card.product.pk, (None, 0))
        items.append({"card": card, "hover": hover, "rating": avg, "reviews": count})
    return items


def _page_links(page_obj):
    """Page numbers with None where "…" goes."""
    return [n if isinstance(n, int) else None
            for n in page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)]


def results_context(query, kind, sort, page_number, currency):
    ctx = {
        "query": query, "search_query": query, "kind": kind, "sort": sort,
        "has_query": len(query) >= MIN_CHARS,
        "product_items": [], "article_items": [],
        "product_total": 0, "article_total": 0, "total_count": 0,
        "more_products": False, "more_articles": False,
        "page_obj": None, "pages": [],
        "base_qs": urlencode({"q": query, "type": kind, "sort": sort}),
    }
    if not ctx["has_query"]:
        return ctx

    products = search_products(query, currency, sort)
    articles = search_articles(query, sort)
    ctx["product_total"], ctx["article_total"] = products.count(), articles.count()
    ctx["total_count"] = ctx["product_total"] + ctx["article_total"]

    if kind == "products":
        page = Paginator(products, PER_PAGE["products"]).get_page(page_number)
        ctx["product_items"] = _product_items(_cards(list(page.object_list), currency))
    elif kind == "articles":
        page = Paginator(articles, PER_PAGE["articles"]).get_page(page_number)
        ctx["article_items"] = list(page.object_list)
    else:
        page = None
        ctx["product_items"] = _product_items(_cards(list(products[:ALL_PRODUCTS]), currency))
        ctx["article_items"] = list(articles[:ALL_ARTICLES])
        ctx["more_products"] = ctx["product_total"] > len(ctx["product_items"])
        ctx["more_articles"] = ctx["article_total"] > len(ctx["article_items"])

    if page is not None:
        ctx["page_obj"], ctx["pages"] = page, _page_links(page)
    return ctx
