"""
Filters, sorting and paging of the shop page (/shop/).

Filters (all optional, all in the query string, several values of one filter = OR, different filters = AND):
    category=<slug>   (repeatable; a parent category includes its subcategories)
    color=<id>        size=<id>      fabric=<text>      season=<key>
    price_min / price_max             (in the visitor's currency)
    sort=newest|price_asc|price_desc|discount           page=<n>

Size / colour match the stock: when a product tracks stock per variant, a product is offered for "size M" only if
an active M variant is in stock (and for "size M + black", if the *same* variant is both). Products that do not
track stock are matched by their size / colour lists.
Filtering, sorting, the live counts, the price slider and the paging all run in the database (see
shop/price_query.py for the price rules); only the products of the requested page are loaded as cards, so the
page stays fast and light however large the catalogue grows.
"""
from collections import OrderedDict
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Count, Exists, Max, Min, OuterRef, Q
from django.utils.translation import get_language, gettext_lazy as _

from blog.homepage import catalog_cards
from blog.search import _page_links, _product_items

from .facet_cache import cached
from .models import SEASON_CHOICES, Category, Color, Product, ProductVariant, Size, choice_label
from .price_query import price_ordering, priced_products, variants_of_product

PER_PAGE = 12

SORTS = OrderedDict([
    ("newest", _("Newest first")),
    ("price_asc", _("Price: low to high")),
    ("price_desc", _("Price: high to low")),
    ("discount", _("Biggest discount")),
])
DEFAULT_SORT = "newest"

PARAMS = ("category", "color", "size", "fabric", "season", "price_min", "price_max", "sort")
STEPS = (1, 5, 10, 50, 100, 500, 1000, 5000, 10000, 50000, 100000, 500000, 1000000)


def _ints(values):
    out = []
    for v in values:
        try:
            out.append(int(v))
        except (TypeError, ValueError):
            continue
    return out


def _number(value):
    try:
        number = Decimal(str(value).strip())
    except Exception:
        return None
    return number if number.is_finite() and 0 <= number <= 10 ** 12 else None   # bigger ones crash formatting


def _fabric_key(text):
    return " ".join((text or "").split()).casefold()


def _lang():
    return (get_language() or "fa")[:2]


# ---------------------------------------------------------------------------
# What the visitor asked for
# ---------------------------------------------------------------------------

def parse(querydict):
    """Clean the query string into {'category': [...], 'color': [ids], ...}. Unknown values are dropped later."""
    get = querydict.getlist
    sort = querydict.get("sort")
    return {
        "category": [v.strip() for v in get("category") if v.strip()],
        "color": _ints(get("color")),
        "size": _ints(get("size")),
        "fabric": [" ".join(v.split()) for v in get("fabric") if v.strip()],
        "season": [v for v in get("season") if v in dict(SEASON_CHOICES)],
        "price_min": _number(querydict.get("price_min")),
        "price_max": _number(querydict.get("price_max")),
        "sort": sort if sort in SORTS else DEFAULT_SORT,
    }


# ---------------------------------------------------------------------------
# The filters as database conditions
# ---------------------------------------------------------------------------

CategoryLink = Product.categories.through
SizeLink = Product.sizes.through
ColorLink = Product.colors.through


def _link_exists(link, **filters):
    return Exists(link.objects.filter(product_id=OuterRef("pk"), **filters))


def _stock_q(sizes, colors):
    """
    Size / colour: a product with variants needs one active, stocked variant that has both; a product without
    variants is matched by its size / colour lists.
    """
    variant = {"is_active": True, "stock__gt": 0}
    lists = []
    if sizes:
        variant["size_id__in"] = sizes
        lists.append(Q(_link_exists(SizeLink, size_id__in=sizes)))
    if colors:
        variant["color_id__in"] = colors
        lists.append(Q(_link_exists(ColorLink, color_id__in=colors)))
    tracked = Q(variants_of_product())
    return (tracked & Q(variants_of_product(**variant))) | Q(~tracked, *lists)


def _conditions(wanted, covers, fabric_values):
    """{filter name: Q} of the filters in force."""
    q = {}
    if wanted["category"]:
        ids = set().union(*(covers.get(slug, set()) for slug in wanted["category"]))
        q["category"] = Q(_link_exists(CategoryLink, category_id__in=sorted(ids)))
    if wanted["size"] or wanted["color"]:
        q["stock"] = _stock_q(sorted(set(wanted["size"])), sorted(set(wanted["color"])))
    if wanted["fabric"]:
        texts = [t for f in wanted["fabric"] for t in fabric_values.get(_fabric_key(f), ())]
        q["fabric"] = Q(fabric__in=texts)
    if wanted["season"]:
        seasons = set(wanted["season"])
        if seasons - {"all"}:
            seasons.add("all")          # all-season suits every season
        q["season"] = Q(season__in=sorted(seasons))
    price = Q()
    if wanted["price_min"] is not None:
        price &= Q(db_final__gte=wanted["price_min"])
    if wanted["price_max"] is not None:
        price &= Q(db_final__lte=wanted["price_max"])
    if price:
        q["price"] = price
    return q


def _filtered(base, conditions, skip=None):
    """`base` narrowed by every filter in force except `skip`."""
    return base.filter(*[q for name, q in conditions.items() if name != skip])


# ---------------------------------------------------------------------------
# Live counts: for every option, the result count if it were the only value chosen for its filter
# ---------------------------------------------------------------------------

def _category_counts(products, category_flat, covers):
    aggregates = {
        f"c{c.pk}": Count("product_id", distinct=True, filter=Q(category_id__in=sorted(covers[c.slug])))
        for c, _depth in category_flat if c.slug in covers
    }
    if not aggregates:
        return {}
    row = CategoryLink.objects.filter(product_id__in=products.values("pk")).aggregate(**aggregates)
    return {int(key[1:]): n for key, n in row.items()}


def _size_color_counts(products, facet, other, other_ids):
    """
    {size id (or colour id): count}. `facet` is "size" or "color", `other` the second one, whose chosen
    values (`other_ids`) still apply - on the same variant for products that track stock.
    """
    stock = ProductVariant.objects.filter(
        is_active=True, stock__gt=0, product_id__in=products.values("pk"), **{f"{facet}_id__isnull": False})
    untracked = products.filter(~Q(variants_of_product()))
    if other_ids:
        stock = stock.filter(**{f"{other}_id__in": other_ids})
        link = ColorLink if other == "color" else SizeLink
        untracked = untracked.filter(_link_exists(link, **{f"{other}_id__in": other_ids}))
    lists = (SizeLink if facet == "size" else ColorLink).objects.filter(product_id__in=untracked.values("pk"))

    counts = {}
    for rows in (stock, lists):
        for row in rows.order_by().values(f"{facet}_id").annotate(n=Count("product_id", distinct=True)):
            counts[row[f"{facet}_id"]] = counts.get(row[f"{facet}_id"], 0) + row["n"]
    return counts


def _value_counts(products, field):
    """{value of `field`: number of products} with one GROUP BY."""
    return {row[field]: row["n"] for row in products.order_by().values(field).annotate(n=Count("pk"))}


def _sidebar_numbers(base, conditions, category_flat, covers, sizes, colors):
    """Price slider ends and the live counts of every filter, as plain (cacheable) values."""
    by_fabric = {}
    for text, n in _value_counts(_filtered(base, conditions, "fabric"), "fabric").items():
        by_fabric[_fabric_key(text)] = by_fabric.get(_fabric_key(text), 0) + n
    not_stock = _filtered(base, conditions, "stock")
    return {
        "bounds": _price_bounds(base),
        "category": _category_counts(_filtered(base, conditions, "category"), category_flat, covers),
        "size": _size_color_counts(not_stock, "size", "color", sorted(colors)),
        "color": _size_color_counts(not_stock, "color", "size", sorted(sizes)),
        "fabric": by_fabric,
        "season": _value_counts(_filtered(base, conditions, "season"), "season"),
    }


# ---------------------------------------------------------------------------
# What the sidebar offers
# ---------------------------------------------------------------------------

def _category_tree():
    """([(category, depth)] depth-first without categories that have no active product, {slug: {ids it covers}})."""
    categories = list(Category.objects.filter(is_active=True))
    by_parent = {}
    for c in categories:
        by_parent.setdefault(c.parent_id, []).append(c)
    parents = {c.pk: c.parent_id for c in categories}

    covers = {}

    def collect(c):
        ids = {c.pk}
        for child in by_parent.get(c.pk, []):
            ids |= collect(child)
        covers[c.slug] = ids
        return ids

    for root in by_parent.get(None, []):
        collect(root)

    used = set()
    links = CategoryLink.objects.filter(category_id=OuterRef("pk"), product__is_active=True)
    for pk in Category.objects.filter(Exists(links), is_active=True).values_list("pk", flat=True):
        while pk is not None and pk not in used:      # the category and all its ancestors
            used.add(pk)
            pk = parents.get(pk)

    flat = []

    def walk(parent_id, depth):
        for c in by_parent.get(parent_id, []):
            if c.pk in used:
                flat.append((c, depth))
                walk(c.pk, depth + 1)

    walk(None, 0)
    return flat, covers


def _fabrics():
    """
    (options, values): options = [(text to filter by, label in the active language)] for every distinct fabric of
    the active products; values = {normalised key: [the texts stored in the database]}.
    """
    lang = _lang()
    seen = OrderedDict()
    values = {}
    rows = (Product.objects.filter(is_active=True).exclude(fabric="")
            .order_by("fabric", "fabric_en", "fabric_ar").values("fabric", "fabric_en", "fabric_ar").distinct())
    for row in rows:
        key = _fabric_key(row["fabric"])
        values.setdefault(key, set()).add(row["fabric"])
        label = (row.get(f"fabric_{lang}") if lang in ("en", "ar") else "") or row["fabric"]
        if key not in seen:
            seen[key] = (" ".join(row["fabric"].split()), " ".join(label.split()))
        elif lang in ("en", "ar") and row.get(f"fabric_{lang}") and seen[key][1] == seen[key][0]:
            seen[key] = (seen[key][0], " ".join(row[f"fabric_{lang}"].split()))   # a translated row wins
    return sorted(seen.values(), key=lambda x: x[1].casefold()), values


def _season_options():
    in_use = set(Product.objects.filter(is_active=True).exclude(season="")
                 .order_by().values_list("season", flat=True).distinct())
    shown = [key for key, _label in SEASON_CHOICES if key in in_use or (key != "all" and "all" in in_use)]
    return [(key, choice_label(key, SEASON_CHOICES)) for key in shown]


def _price_bounds(products):
    """(floor, ceiling, step) for the slider: whole numbers, with a step that keeps the slider usable."""
    ends = products.aggregate(low=Min("db_final"), high=Max("db_final"))
    if ends["low"] is None:
        return 0, 0, 1
    low = int(ends["low"].to_integral_value(rounding=ROUND_FLOOR))
    high = int(ends["high"].to_integral_value(rounding=ROUND_CEILING))
    step = next((s for s in STEPS if (high - low) / s <= 200), STEPS[-1])
    low = low // step * step
    high = -(-high // step) * step
    return low, high, step


# ---------------------------------------------------------------------------
# Query-string helpers (links that add / remove one filter value)
# ---------------------------------------------------------------------------

def _qs(pairs):
    return urlencode([(k, v) for k, v in pairs if v not in (None, "")])


def _pairs(wanted, drop=None, keep_sort=True):
    """The current filters as (name, value) pairs, leaving out `drop` = (name, value) and the page."""
    pairs = []
    for name in ("category", "color", "size", "fabric", "season"):
        for value in wanted[name]:
            if drop != (name, value):
                pairs.append((name, value))
    if wanted["price_min"] is not None and drop != ("price", None):
        pairs.append(("price_min", f"{wanted['price_min']:f}"))
    if wanted["price_max"] is not None and drop != ("price", None):
        pairs.append(("price_max", f"{wanted['price_max']:f}"))
    if keep_sort and wanted["sort"] != DEFAULT_SORT:
        pairs.append(("sort", wanted["sort"]))
    return pairs


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

def shop_context(querydict, currency, money_label):
    """
    Everything templates/shop.html needs. `money_label(amount)` formats a price in the visitor's currency
    (used for the "price" chip).

    Every option of every filter carries `n`, the number of products you would get by adding that option to
    the other filters now in force (options of the same filter are OR-ed), so the sidebar can show live counts
    and grey out options that would give nothing.
    """
    wanted = parse(querydict)

    base = priced_products(currency)                     # every product offered in this currency
    category_flat, covers = _category_tree()
    fabrics, fabric_values = _fabrics()
    conditions = _conditions(wanted, covers, fabric_values)

    ids = (_filtered(base, conditions)
           .order_by(*price_ordering(wanted["sort"])).values_list("pk", flat=True))
    page = Paginator(ids, PER_PAGE).get_page(querydict.get("page"))
    page.object_list = catalog_cards(list(page.object_list), currency)     # only this page is loaded

    lo, hi = wanted["price_min"], wanted["price_max"]
    sel_fabric = {_fabric_key(f) for f in wanted["fabric"]}
    sel_size, sel_color, sel_season = set(wanted["size"]), set(wanted["color"]), set(wanted["season"])

    # the numbers do not depend on the sort order, the page or the language
    numbers = cached(
        (currency, _qs(_pairs(wanted, keep_sort=False))),
        lambda: _sidebar_numbers(base, conditions, category_flat, covers, sel_size, sel_color))
    low, high, step = numbers["bounds"]
    by_category, by_size, by_color = numbers["category"], numbers["size"], numbers["color"]
    by_fabric, by_season = numbers["fabric"], numbers["season"]

    def option(value, label, n, checked, **extra):
        return {"value": value, "label": label, "n": n, "checked": checked, "empty": n == 0 and not checked, **extra}

    category_options = [
        option(c.slug, c.localized_name, by_category.get(c.pk, 0), c.slug in wanted["category"], depth=depth)
        for c, depth in category_flat]
    size_options = [
        option(s.pk, s.localized_name, by_size.get(s.pk, 0), s.pk in sel_size)
        for s in Size.objects.filter(Exists(SizeLink.objects.filter(size_id=OuterRef("pk"), product__is_active=True)))]
    color_options = [
        option(c.pk, c.localized_name, by_color.get(c.pk, 0), c.pk in sel_color, hex=c.hex_code)
        for c in Color.objects.filter(Exists(ColorLink.objects.filter(color_id=OuterRef("pk"), product__is_active=True)))]
    fabric_options = [
        option(value, label, by_fabric.get(_fabric_key(value), 0), _fabric_key(value) in sel_fabric)
        for value, label in fabrics]
    season_options = [
        option(key, label, by_season.get(key, 0) + (by_season.get("all", 0) if key != "all" else 0),
               key in sel_season)
        for key, label in _season_options()]

    facets = {"category": category_options, "size": size_options, "color": color_options,
              "fabric": fabric_options, "season": season_options}

    # chips of the active filters, each with the link that removes it
    chips = []
    for name in ("category", "color", "size", "fabric", "season"):
        for value in wanted[name]:
            for o in facets[name]:
                same = (_fabric_key(o["value"]) == _fabric_key(value)) if name == "fabric" else str(o["value"]) == str(value)
                if same:
                    chips.append({"label": o["label"], "url": "?" + _qs(_pairs(wanted, drop=(name, value)))})
                    break
    if lo is not None or hi is not None:
        text = (f"{money_label(lo)} – {money_label(hi)}" if lo is not None and hi is not None
                else (f"≥ {money_label(lo)}" if lo is not None else f"≤ {money_label(hi)}"))
        chips.append({"label": text, "url": "?" + _qs(_pairs(wanted, drop=("price", None)))})

    return {
        "items": _product_items(list(page.object_list)),      # [{'card', 'hover', 'rating', 'reviews'}, ...]
        "page_obj": page,
        "pages": _page_links(page) if page.paginator.num_pages > 1 else [],
        "total": page.paginator.count,
        "base_qs": _qs(_pairs(wanted)),
        "clear_url": "?" if chips else "",
        "chips": chips,
        # sidebar
        "category_options": category_options,
        "size_options": size_options,
        "color_options": color_options,
        "fabric_options": fabric_options,
        "season_options": season_options,
        "counts": {name: {str(o["value"]): o["n"] for o in options} for name, options in facets.items()},
        "price": {
            "low": low, "high": high, "step": step,
            "min": int(lo) if lo is not None else low,
            "max": int(hi) if hi is not None else high,
            "active": lo is not None or hi is not None,
            "usable": high > low,
        },
        "sort": wanted["sort"],
        "sorts": list(SORTS.items()),
    }
