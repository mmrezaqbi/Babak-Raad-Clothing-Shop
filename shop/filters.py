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
Prices are worked out per card (sale window, currency prices), so the price filter and the price sort run on the
cards, not in SQL.
"""
from collections import OrderedDict
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.utils.translation import get_language, gettext_lazy as _

from blog.homepage import _cards, _catalog
from blog.search import _page_links, _product_items

from .models import SEASON_CHOICES, Category, Color, Product, Size, choice_label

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
# Per-product facts, matching and live counts (all in memory: the catalogue is already loaded for the cards)
# ---------------------------------------------------------------------------

class Facts:
    """What the filters need to know about one product."""
    __slots__ = ("pk", "cats", "season", "fabric", "tracked", "stock", "sizes", "colors", "price")

    def __init__(self, card):
        p = card.product
        self.pk = p.pk
        self.cats = {c.pk for c in p.categories.all()}
        self.season = p.season
        self.fabric = _fabric_key(p.fabric)
        variants = list(p.variants.all())
        self.tracked = bool(variants)
        self.stock = [(v.size_id, v.color_id) for v in variants if v.is_active and v.stock > 0]
        self.sizes = {s.pk for s in p.sizes.all()}
        self.colors = {c.pk for c in p.colors.all()}
        self.price = card.final


def _norm(wanted):
    """The parsed query string as the sets the matcher works with."""
    return {
        "category": list(wanted["category"]), "size": set(wanted["size"]), "color": set(wanted["color"]),
        "fabric": {_fabric_key(f) for f in wanted["fabric"]}, "season": set(wanted["season"]),
        "price_min": wanted["price_min"], "price_max": wanted["price_max"],
    }


def _matches(f, w, descendants):
    if w["category"] and not any(descendants.get(slug, set()) & f.cats for slug in w["category"]):
        return False
    sizes, colors = w["size"], w["color"]
    if sizes or colors:
        if f.tracked:      # the same in-stock variant must have the size and the colour
            if not any((not sizes or s in sizes) and (not colors or c in colors) for s, c in f.stock):
                return False
        elif (sizes and not (f.sizes & sizes)) or (colors and not (f.colors & colors)):
            return False
    if w["fabric"] and f.fabric not in w["fabric"]:
        return False
    if w["season"]:
        allowed = w["season"] | {"all"} if w["season"] - {"all"} else w["season"]   # all-season suits every season
        if f.season not in allowed:
            return False
    if w["price_min"] is not None and f.price < w["price_min"]:
        return False
    if w["price_max"] is not None and f.price > w["price_max"]:
        return False
    return True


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
    for pk in Category.objects.filter(is_active=True, products__is_active=True).values_list("pk", flat=True).distinct():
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


def _fabric_options():
    """[(text to filter by, label in the active language)]: every distinct fabric of the active products."""
    lang = _lang()
    seen = OrderedDict()
    rows = Product.objects.filter(is_active=True).exclude(fabric="").order_by("fabric").values(
        "fabric", "fabric_en", "fabric_ar")
    for row in rows:
        key = _fabric_key(row["fabric"])
        label = (row.get(f"fabric_{lang}") if lang in ("en", "ar") else "") or row["fabric"]
        if key not in seen:
            seen[key] = (" ".join(row["fabric"].split()), " ".join(label.split()))
        elif lang in ("en", "ar") and row.get(f"fabric_{lang}") and seen[key][1] == seen[key][0]:
            seen[key] = (seen[key][0], " ".join(row[f"fabric_{lang}"].split()))   # a translated row wins
    return sorted(seen.values(), key=lambda x: x[1].casefold())


def _season_options():
    in_use = set(Product.objects.filter(is_active=True).exclude(season="").values_list("season", flat=True))
    shown = [key for key, _label in SEASON_CHOICES if key in in_use or (key != "all" and "all" in in_use)]
    return [(key, choice_label(key, SEASON_CHOICES)) for key in shown]


def _price_bounds(cards):
    """(floor, ceiling, step) for the slider: whole numbers, with a step that keeps the slider usable."""
    finals = [c.final for c in cards]
    if not finals:
        return 0, 0, 1
    low = int(min(finals).to_integral_value(rounding=ROUND_FLOOR))
    high = int(max(finals).to_integral_value(rounding=ROUND_CEILING))
    step = next((s for s in STEPS if (high - low) / s <= 200), STEPS[-1])
    low = low // step * step
    high = -(-high // step) * step
    return low, high, step


def _sorted(cards, sort):
    if sort == "price_asc":
        return sorted(cards, key=lambda c: (c.final, -c.product.pk))
    if sort == "price_desc":
        return sorted(cards, key=lambda c: (-c.final, -c.product.pk))
    if sort == "discount":
        return sorted(cards, key=lambda c: (-c.percent, -c.product.pk))
    return sorted(cards, key=lambda c: (c.product.created_at, c.product.pk), reverse=True)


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
    w = _norm(wanted)

    all_cards = _cards(_catalog(currency), currency)          # every product offered in this currency
    low, high, step = _price_bounds(all_cards)
    facts = [Facts(c) for c in all_cards]
    category_flat, covers = _category_tree()

    def count(**override):
        w2 = {**w, **override}
        return sum(1 for f in facts if _matches(f, w2, covers))

    cards = [c for c, f in zip(all_cards, facts) if _matches(f, w, covers)]
    cards = _sorted(cards, wanted["sort"])
    page = Paginator(cards, PER_PAGE).get_page(querydict.get("page"))

    lo, hi = wanted["price_min"], wanted["price_max"]
    sel_fabric = w["fabric"]

    def option(value, label, n, checked, **extra):
        return {"value": value, "label": label, "n": n, "checked": checked, "empty": n == 0 and not checked, **extra}

    category_options = [
        option(c.slug, c.localized_name, count(category=[c.slug]), c.slug in wanted["category"], depth=depth)
        for c, depth in category_flat]
    size_options = [
        option(s.pk, s.localized_name, count(size={s.pk}), s.pk in w["size"])
        for s in Size.objects.filter(products__is_active=True).distinct()]
    color_options = [
        option(c.pk, c.localized_name, count(color={c.pk}), c.pk in w["color"], hex=c.hex_code)
        for c in Color.objects.filter(products__is_active=True).distinct()]
    fabric_options = [
        option(value, label, count(fabric={_fabric_key(value)}), _fabric_key(value) in sel_fabric)
        for value, label in _fabric_options()]
    season_options = [
        option(key, label, count(season={key}), key in w["season"])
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
        "total": len(cards),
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
