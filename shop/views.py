import json
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.contrib import messages
from django.db.models import Prefetch
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers
from urllib.parse import quote
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from blog.homepage import related_cards
from cart.models import MAX_QUANTITY_PER_LINE

from .currency import CURRENCIES, SESSION_KEY, format_money, get_currency, label as currency_label
from .filters import DEFAULT_SORT, parse as parse_filters, shop_context
from dashboard.models import SiteSettings

from .forms import ReviewForm
from .models import Category, Product, Review, SizeChartRow, rating_summary


@require_POST
def set_currency(request):
    code = request.POST.get("currency")
    if code in CURRENCIES:
        request.session[SESSION_KEY] = code  # validated against the language when read
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        target = "/"
    return redirect(target)


INDEXABLE = "index, follow, max-image-preview:large, max-snippet:-1"


def _shop_seo(request, ctx):
    """
    Search-engine tags of the shop page. A page is either indexable and canonical to *itself*, or it is
    "noindex, follow" with no canonical / hreflang at all: the two signals must never contradict each other.
      - Indexable: /shop/ and /shop/?category=<slug> (one category that has products, nothing else), including
        their later pages (?page=2 ...), which are canonical to themselves and not to page 1. The category has its
        own title, description, heading, image and address (the SEO fields of the category in the panel).
      - Not indexable: every other combination of filters (also price), another sort order, and a category that
        is unknown, inactive or empty.
    Tracking parameters (?utm_..., ?gclid=) are not filters: they keep the canonical address of the clean page.
    """
    wanted = parse_filters(request.GET)
    other_filters = bool(wanted["color"] or wanted["size"] or wanted["fabric"] or wanted["season"]
                         or wanted["price_min"] is not None or wanted["price_max"] is not None)
    default_sort = wanted["sort"] == DEFAULT_SORT
    category = None
    if len(wanted["category"]) == 1 and not other_filters and default_sort:
        slug = wanted["category"][0]
        # category_options = active categories that have at least one active product (same list as the sitemap)
        if any(option["value"] == slug for option in ctx["category_options"]):
            category = Category.objects.filter(slug=slug).first()
    unfiltered = not (wanted["category"] or other_filters) and default_sort
    page = ctx["page_obj"].number                    # already clamped to a page that exists
    indexable = unfiltered or category is not None

    category_query = f"category={quote(category.slug)}" if category else ""
    page_query = f"page={page}" if page > 1 else ""
    return {
        "category": category,
        "category_url": f"{reverse('shop:list')}?{category_query}" if category else "",
        "robots": INDEXABLE if indexable else "noindex, follow",
        "indexable": indexable,
        "alternates": indexable and page == 1,       # the number of pages can differ between currencies / languages
        "canonical_query": "&".join(q for q in (category_query, page_query) if q) if indexable else "",
        "title": category.seo_title_or_name if category else "",
        "h1": category.localized_name if category else "",
        "description": category.meta_description_or_excerpt if category else "",
        "intro": category.localized_description if category and page == 1 else "",
        "image": category.image.url if category and category.image else "",
        "item_urls": [item["card"].product.get_absolute_url() for item in ctx["items"]] if indexable else [],
    }


@require_GET
@vary_on_headers("X-Requested-With")
def shop_list(request):
    """
    templates/shop.html: every product with filters (category, colour, size, fabric, season, price) and sorting.
    Called by static/js/shop.js with X-Requested-With: XMLHttpRequest it answers JSON (the results block + the
    live counts) instead of the whole page, so filters apply without a reload.
    """
    currency = get_currency(request)
    language = get_language()
    ctx = shop_context(request.GET, currency, lambda amount: format_money(amount, currency, language))
    ctx["currency_label"] = currency_label(currency, language)
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        response = JsonResponse({
            "results": render_to_string("partials/shop_results.html", ctx, request=request),
            "counts": ctx["counts"],
            "total": ctx["total"],
            "chips": len(ctx["chips"]),
        })
        response["Cache-Control"] = "no-store"
        return response
    ctx["seo"] = _shop_seo(request, ctx)
    return render(request, "shop.html", ctx)


# column attribute -> heading of the size chart
SIZE_CHART_COLUMNS = (
    ("chest", _("Chest")), ("waist", _("Waist")), ("hip", _("Hip")), ("shoulder", _("Shoulder")),
    ("sleeve", _("Sleeve")), ("length", _("Length")), ("note", _("Note")),
)


def _size_chart(product):
    """
    One table per garment (sweatshirt, trousers ...), in the order of the garments:
    [{'title': name or '', 'columns': [heading, ...], 'rows': [(size, [cell, ...]), ...]}, ...]
    Each table only has the columns that have data. Rows without a garment form one untitled table first.
    Empty list when the product has no size chart.
    """
    groups = {}  # garment id (None = no garment) -> [garment, [rows]]
    for r in product.size_chart.all():
        groups.setdefault(r.garment_id, [r.garment, []])[1].append(r)
    ordered = sorted(groups.values(), key=lambda g: (g[0] is not None, g[0].order if g[0] else 0, g[0].name if g[0] else ""))
    tables = []
    for garment, rows in ordered:
        used = [(attr, label) for attr, label in SIZE_CHART_COLUMNS if any(getattr(r, attr) for r in rows)]
        tables.append({
            "title": garment.localized_name if garment else "",
            "columns": [label for _attr, label in used],
            "rows": [(r.size, [getattr(r, attr) for attr, _label in used]) for r in rows],
        })
    return tables


def _gallery(product):
    """[{url, alt}] of the active language only: its featured image first, then its own gallery pictures."""
    return [{"url": file.url, "alt": alt} for file, alt in product.gallery_images()]


def _structured_data(request, product, image_urls, prices, currency, in_stock, summary=None, reviews=(),
                     category=None, colors=()):
    """schema.org/Product (JSON-LD) so search engines can show price, availability, brand and rating."""
    root = settings.SITE_URL.rstrip("/")
    absolute = lambda path: path if path.startswith("http") else root + path
    site_name = SiteSettings.cached().site_name or "Babak Raad"
    data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "@id": absolute(request.path) + "#product",
        "name": product.localized_name,
        "description": product.meta_description_or_excerpt,
        "url": absolute(request.path),
        "brand": {"@type": "Brand", "name": site_name},
    }
    if image_urls:
        data["image"] = [absolute(u) for u in image_urls]
    if product.sku:
        data["sku"] = product.sku
    if category:
        data["category"] = category.localized_name
    if colors:
        data["color"] = ", ".join(c.localized_name for c in colors)
    if product.localized_fabric:
        data["material"] = product.localized_fabric
    if product.package_weight_g:
        data["weight"] = {"@type": "QuantitativeValue", "value": product.package_weight_g, "unitCode": "GRM"}
    if prices:
        regular, final = prices
        price, code = final, currency
        if code == "IRT":                    # Toman is not an ISO 4217 code: schema.org wants Rial (1 Toman = 10 Rial)
            price, code = price * 10, "IRR"
        offer = {
            "@type": "Offer",
            "url": data["url"],
            "price": str(price),
            "priceCurrency": code,
            "availability": "https://schema.org/InStock" if in_stock else "https://schema.org/OutOfStock",
            "itemCondition": "https://schema.org/NewCondition",
            "seller": {"@type": "Organization", "@id": root + "/#organization", "name": site_name},
        }
        if final < regular and product.sale_ends_at:          # a running sale: tell Google until when the price holds
            offer["priceValidUntil"] = product.sale_ends_at.date().isoformat()
        data["offers"] = offer
    if summary and summary["count"]:
        data["aggregateRating"] = {
            "@type": "AggregateRating", "ratingValue": str(summary["average"]),
            "reviewCount": summary["count"], "bestRating": "5", "worstRating": "1",
        }
        data["review"] = [{
            "@type": "Review",
            "author": {"@type": "Person", "name": r.name},
            "datePublished": r.created_at.date().isoformat(),
            "reviewRating": {"@type": "Rating", "ratingValue": r.rating, "bestRating": "5", "worstRating": "1"},
            **({"name": r.title} if r.title else {}),
            "reviewBody": r.body,
        } for r in reviews[:5]]
    # "<" is escaped so the text can never close the <script> tag
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def _handle_review(request, product):
    """
    Review form of the product page. Returns (form_or_redirect, extra template context).
    Who may review is a site setting: logged-in customers only, or guests too. Every review waits for approval.
    """
    logged_in = request.user.is_authenticated
    login_required = SiteSettings.cached().reviews_login_required
    can_review = logged_in or not login_required
    if logged_in:
        already = product.reviews.filter(user=request.user).exists()
    else:
        already = product.pk in request.session.get("reviewed_products", [])
    here = product.get_absolute_url()
    state = {
        "can_review": can_review,
        "already_reviewed": already,
        "review_login_url": f"{reverse('accounts:login')}?next={quote(here)}%23reviews",
        "reviews_open": False,
    }

    if request.method == "POST":
        if not can_review:
            messages.error(request, _("Please log in to write a review."))
            return redirect(state["review_login_url"]), state
        if already:
            messages.info(request, _("You have already reviewed this product."))
            return redirect(f"{here}#reviews"), state
        form = ReviewForm(request.POST, guest=not logged_in)
        if form.is_valid():
            data = form.cleaned_data
            if not data["website"]:                      # honeypot filled in = a bot: pretend it worked
                user = request.user if logged_in else None
                Review.objects.create(
                    product=product, user=user,
                    name=data["name"] or (user.get_full_name() or user.get_username() if user else ""),
                    email=data["email"] or (user.email if user else ""),
                    rating=data["rating"], title=data["title"].strip(), body=data["body"],
                )
                if not logged_in:
                    request.session["reviewed_products"] = [*request.session.get("reviewed_products", []), product.pk]
            messages.success(request, _("Thank you! Your review will appear after it has been approved."))
            return redirect(f"{here}#reviews"), state
        state["reviews_open"] = True
        return form, state

    return (ReviewForm(guest=not logged_in) if can_review and not already else None), state


def _low_stock(product):
    """Colours that have only a few sizes left (limit from the deals page settings), for the notice under the options."""
    from deals.availability import low_stock_for
    from deals.models import DealsPageSettings
    return low_stock_for(product, DealsPageSettings.cached().low_stock_max_sizes)


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.filter(is_active=True).prefetch_related(
            "gallery", "variants", "sizes", "colors", "currency_prices", "categories",
            Prefetch("size_chart", queryset=SizeChartRow.objects.select_related("garment"))),
        slug=slug,
    )
    review_form, reviews_state = _handle_review(request, product)
    if isinstance(review_form, HttpResponseRedirect):
        return review_form
    currency = get_currency(request)
    language = (get_language() or "fa").split("-")[0]
    prices = product.price_in(currency)          # (regular, to pay) or None: no price in this currency
    has_translation = language == "fa" or bool(
        getattr(product, f"name_{language}", "").strip()
        and getattr(product, f"description_{language}", "").strip()
    )
    indexable_product = prices is not None and has_translation
    regular = final = saving = None
    percent = 0
    if prices:
        regular, final = prices
        saving = regular - final
        if saving > 0 and regular:
            percent = int((saving / regular * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    variants = [v for v in product.variants.all()]
    gallery = _gallery(product)
    sizes, colors = list(product.sizes.all()), list(product.colors.all())
    if variants:                                 # stock is tracked: never offer what cannot be bought
        buyable = [v for v in product.variants_data if v["stock"] > 0]
        sizes = [s for s in sizes if any(v["size"] == s.pk for v in buyable)]
        colors = [c for c in colors if any(v["color"] == c.pk for v in buyable)]
    in_stock = product.in_stock and prices is not None
    category = next(iter(product.categories.all()), None)
    reviews = list(product.reviews.filter(status=Review.Status.APPROVED)[:30])
    summary = rating_summary(product)

    return render(request, "product-details.html", {
        "product": product,
        "category": category,
        "gallery": gallery,
        "regular": regular, "final": final, "saving": saving, "percent": percent,
        "on_sale": prices is not None and saving > 0,
        "has_price": prices is not None,
        "indexable_product": indexable_product,
        "in_stock": in_stock,
        "sizes": sizes,
        "colors": [(c, c.hex_code) for c in colors],
        "stock_data": {          # for the page script: which size/colour combinations can be bought
            "tracked": bool(variants),
            "variants": product.variants_data,
        },
        "max_quantity": MAX_QUANTITY_PER_LINE,
        "size_charts": _size_chart(product),
        "low_stock": _low_stock(product),
        "related": related_cards(product, currency),
        "jsonld": _structured_data(request, product, [g["url"] for g in gallery], prices, currency, in_stock,
                                   summary, reviews, category=category, colors=colors),
        "reviews": reviews,
        "rating": summary,
        "review_form": review_form,
        **reviews_state,
    })
