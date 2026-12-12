from django.core.management.base import BaseCommand
from django.db.models import Max

from dashboard.models import MegaMenu, MegaMenuColumn, MegaMenuLink, MegaMenuTab, MenuItem
from shop.models import Category

PRODUCTS_MENU = "مگامنوی محصولات"
CATALOG_MENU = "مگامنوی دسته‌بندی‌ها"
TABS_PER_MENU = 4          # the template draws up to four columns of links per tab
LINKS_PER_COLUMN = 8


def _names(category):
    return {"title_fa": category.name, "title_en": category.name_en, "title_ar": category.name_ar}


def _category_menu(menu):
    """One tab per top-level category that has subcategories; one column per subcategory; its children as links.
    Single-level categories get one tab with a column per category."""
    active = Category.objects.filter(is_active=True)
    made = 0
    for order, root in enumerate(active.filter(parent__isnull=True, children__is_active=True).distinct()):
        tab = MegaMenuTab.objects.create(menu=menu, source=MegaMenuTab.Source.LINKS, order=order, **_names(root))
        for col_order, child in enumerate(active.filter(parent=root)[:TABS_PER_MENU]):
            column = MegaMenuColumn.objects.create(tab=tab, order=col_order, **_names(child))
            leaves = list(active.filter(parent=child)[:LINKS_PER_COLUMN]) or [child]
            for link_order, leaf in enumerate(leaves):
                MegaMenuLink.objects.create(column=column, url=f"category:{leaf.slug}", order=link_order, **_names(leaf))
        made += 1
    if not made:
        # a shop with single-level categories: one tab, one column per category (each column links to its category)
        roots = list(active.filter(parent__isnull=True)[:TABS_PER_MENU])
        if roots:
            tab = MegaMenuTab.objects.create(menu=menu, source=MegaMenuTab.Source.LINKS,
                                             title_fa="دسته‌بندی‌ها", title_en="Categories", title_ar="الفئات")
            for order, root in enumerate(roots):
                column = MegaMenuColumn.objects.create(tab=tab, order=order, **_names(root))
                MegaMenuLink.objects.create(column=column, url=f"category:{root.slug}", **_names(root))
            made = 1
    return made


class Command(BaseCommand):
    help = ("Create the two header mega menus (safe to run again): menu 1 shows best sellers, new arrivals, sales and "
            "categories from the shop; menu 2 is built from the category tree. --attach also adds them to the header menu.")

    def add_arguments(self, parser):
        parser.add_argument("--attach", action="store_true", help="add a header menu item for each menu that has content")

    def handle(self, *args, **opts):
        products, _ = MegaMenu.objects.get_or_create(name=PRODUCTS_MENU, defaults={"kind": MegaMenu.Kind.PRODUCTS})
        if not products.tabs.exists():
            for order, source in enumerate((MegaMenuTab.Source.FEATURED, MegaMenuTab.Source.NEW,
                                            MegaMenuTab.Source.SALE, MegaMenuTab.Source.CATEGORIES)):
                MegaMenuTab.objects.create(menu=products, source=source, order=order)
        catalog, _ = MegaMenu.objects.get_or_create(name=CATALOG_MENU, defaults={"kind": MegaMenu.Kind.CATALOG})
        if not catalog.tabs.exists():
            made = _category_menu(catalog)
            if not made:
                self.stdout.write("منوی دوم خالی ماند: دسته‌بندی فعالی پیدا نشد. تب‌ها و لینک‌ها را از پنل وارد کنید.")
        self.stdout.write(f"{PRODUCTS_MENU}: {products.tabs.count()} تب | {CATALOG_MENU}: {catalog.tabs.count()} تب")

        if opts["attach"]:
            order = (MenuItem.objects.filter(place=MenuItem.Place.HEADER).aggregate(m=Max("order"))["m"] or 0) + 1
            for menu, fa, en, ar in ((products, "محصولات", "Products", "المنتجات"),
                                     (catalog, "کالکشن‌ها", "Collections", "المجموعات")):
                if not menu.tabs.exists() or MenuItem.objects.filter(mega_menu=menu).exists():
                    continue
                MenuItem.objects.create(place=MenuItem.Place.HEADER, title_fa=fa, title_en=en, title_ar=ar,
                                        url="shop:list", mega_menu=menu, order=order)
                order += 1
                self.stdout.write(f"به منوی هدر اضافه شد: {fa}")