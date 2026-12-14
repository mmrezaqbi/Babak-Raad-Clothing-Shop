"""
Content of the header mega menus, as plain dicts that templates/partials/megamenu.html draws.

Two kinds (dashboard.models.MegaMenu.kind):
  * products - tabs filled from the shop: best sellers, new arrivals, discounted products, categories
  * catalog  - tabs with columns of links (and an optional banner) typed in the panel

The result depends on the page language and the visitor's currency (prices), so it is cached per
(menu, language, currency) for a short time; saving anything in the panel makes every entry stale at once
(dashboard.models.mega_cache_version).
"""
from urllib.parse import urlencode

from django.core.cache import cache
from django.db.models import Prefetch
from django.urls import reverse
from django.utils.translation import get_language, gettext

from blog.homepage import _best_sellers, _newest, _on_sale
from shop.currency import BASE_CURRENCY, format_money
from shop.filters import _category_tree
from shop.images import small_url

from .models import MegaMenu, MegaMenuColumn, MegaMenuLink, MegaMenuTab, mega_cache_version

CACHE_SECONDS = 120          # product cards follow the catalogue; menu structure changes clear the cache at once
CHILDREN_PER_CATEGORY = 6


def _shop_url(**params):
    url = reverse("shop:list")
    return f"{url}?{urlencode(params)}" if params else url


def _product(card, currency, lang):
    product = card.product
    return {
        "name": product.localized_name,
        "url": product.get_absolute_url(),
        "image": small_url(card.image) if card.image else "",
        "price": format_money(card.final, currency, lang),
        "old_price": format_money(card.regular, currency, lang) if card.on_sale else "",
        "percent": card.percent if card.on_sale else 0,
        "is_new": card.is_new,
    }


def _products_tab(tab, menu, currency, lang):
    limit = menu.products_per_tab
    if tab.source == MegaMenuTab.Source.FEATURED:
        cards, url = _best_sellers(currency, limit), _shop_url()
    elif tab.source == MegaMenuTab.Source.NEW:
        cards, url = _newest(currency, limit), _shop_url(sort="newest")
    else:
        cards, url = _on_sale(currency, limit), reverse("deals:list")
    return {"kind": "products", "url": url, "products": [_product(c, currency, lang) for c in cards]}


def _categories_tab(menu):
    """Top-level categories (with their subcategories) that have at least one active product."""
    flat, _covers = _category_tree()
    roots = []
    for category, depth in flat:
        node = {"name": category.localized_name, "url": _shop_url(category=category.slug), "children": []}
        if depth == 0:
            roots.append(node)
        elif depth == 1 and roots and len(roots[-1]["children"]) < CHILDREN_PER_CATEGORY:
            roots[-1]["children"].append(node)
    return {"kind": "categories", "url": _shop_url(), "categories": roots[:menu.categories_limit]}


def _links_tab(tab):
    columns = []
    for column in tab.columns.all():          # prefetched: active columns with their active links
        links = [{"title": link.title, "url": link.resolved_url, "new_tab": link.new_tab}
                 for link in column.links.all() if link.title]
        if column.title or links:
            columns.append({"title": column.title, "links": links})
    depth = max((len(c["links"]) for c in columns), default=0)
    # one row per link position, so the links of the columns line up under their headings
    rows = [[c["links"][i] if i < len(c["links"]) else None for c in columns] for i in range(depth)]

    banner = None
    if tab.image:
        text = tab.banner_title
        banner = {
            "image": tab.image.url,
            "title": text,
            "alt": " ".join(text.split()),
            "button": tab.banner_button or gettext("Shop Now"),
            "url": tab.banner_link,
        }
    return {"kind": "links", "url": "", "columns": columns, "rows": rows, "col_count": len(columns), "banner": banner}


def _has_content(data):
    if data["kind"] == "products":
        return bool(data["products"])
    if data["kind"] == "categories":
        return bool(data["categories"])
    return any(c["links"] for c in data["columns"])


def _mobile_nodes(tabs):
    """The phone version: a tree of {'title', 'url', 'new_tab', 'children'} drawn by partials/megamenu_mobile.html."""
    nodes = []
    link_tabs = [t for t in tabs if t["kind"] == "links"]
    for tab in tabs:
        if tab["kind"] == "products":
            nodes.append({"title": tab["title"], "url": tab["url"], "new_tab": False, "children": []})
        elif tab["kind"] == "categories":
            nodes += [{"title": c["name"], "url": c["url"], "new_tab": False,
                       "children": [{"title": ch["name"], "url": ch["url"], "new_tab": False, "children": []}
                                    for ch in c["children"]]} for c in tab["categories"]]
        else:
            columns = [{"title": c["title"], "url": "", "new_tab": False,
                        "children": [{"title": link["title"], "url": link["url"], "new_tab": link["new_tab"],
                                      "children": []} for link in c["links"]]}
                       for c in tab["columns"] if c["links"]]
            if len(link_tabs) > 1:       # several tabs (e.g. Women / Men / Kids): one folder per tab
                nodes.append({"title": tab["title"], "url": "", "new_tab": False, "children": columns})
            else:
                nodes += columns
    return nodes


def build(menu, currency, lang):
    """Everything the template needs for one menu, or None when there is nothing to show."""
    tabs = []
    queryset = menu.tabs.filter(is_active=True).prefetch_related(Prefetch(
        "columns", queryset=MegaMenuColumn.objects.filter(is_active=True).prefetch_related(
            Prefetch("links", queryset=MegaMenuLink.objects.filter(is_active=True)))))
    allowed = MegaMenuTab.SOURCES_BY_KIND[menu.kind]
    tab_list = list(queryset)
    if not tab_list and not menu.tabs.exists() and menu.kind == MegaMenu.Kind.PRODUCTS:
        # a type-1 menu without any tab of its own shows the four standard tabs, so it is never an empty box
        tab_list = [MegaMenuTab(menu=menu, source=source) for source in allowed]
    for index, tab in enumerate(tab_list):
        if tab.source not in allowed:        # e.g. the menu's type was changed after the tab was made
            continue
        if tab.source == MegaMenuTab.Source.CATEGORIES:
            data = _categories_tab(menu)
        elif tab.source == MegaMenuTab.Source.LINKS:
            data = _links_tab(tab)
        else:
            data = _products_tab(tab, menu, currency, lang)
        if not _has_content(data):
            continue
        tabs.append({"id": f"mm{menu.pk}-t{tab.pk or 'd%d' % index}", "title": tab.display_title, **data})
    if not tabs:
        return None
    return {"variant": menu.variant, "tabs": tabs, "mobile": _mobile_nodes(tabs)}


def get_menu_data(menu, currency=BASE_CURRENCY):
    """build() through the cache; None for an inactive menu."""
    if menu is None or not menu.is_active:
        return None
    lang = (get_language() or "fa")[:2]
    key = f"dash_mega:{mega_cache_version()}:{menu.pk}:{lang}:{currency}"
    data = cache.get(key, False)
    if data is False:
        data = build(menu, currency, lang)
        cache.set(key, data, CACHE_SECONDS)
    return data
