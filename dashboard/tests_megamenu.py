from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from shop.models import Category, Product

from . import megamenu
from .langtabs import strip_language_note
from .links import link_groups
from .models import MegaMenu, MegaMenuColumn, MegaMenuLink, MegaMenuTab, MenuItem, resolve_link
from .panel_i18n import t
from .registry import REGISTRY

Kind, Source = MegaMenu.Kind, MegaMenuTab.Source


def make_products_menu(**kwargs):
    menu = MegaMenu.objects.create(name="products", kind=Kind.PRODUCTS, **kwargs)
    for order, source in enumerate((Source.FEATURED, Source.NEW, Source.SALE, Source.CATEGORIES)):
        MegaMenuTab.objects.create(menu=menu, source=source, order=order)
    return menu


def make_catalog_menu(links=(("لباس", "Clothing", ("شلوار", "Trousers", "shop:list")),)):
    menu = MegaMenu.objects.create(name="catalog", kind=Kind.CATALOG)
    tab = MegaMenuTab.objects.create(menu=menu, source=Source.LINKS, title_fa="زنانه", title_en="Women")
    for fa, en, (lfa, len_, url) in links:
        column = MegaMenuColumn.objects.create(tab=tab, title_fa=fa, title_en=en)
        MegaMenuLink.objects.create(column=column, title_fa=lfa, title_en=len_, url=url)
    return menu


def attach(menu, title="منو", **kwargs):
    return MenuItem.objects.create(place="header", title_fa=title, title_en=title, url="shop:list", mega_menu=menu, **kwargs)


class ShopData(TestCase):
    """Fixtures shared by the tests that need categories and products."""

    def setUp(self):
        cache.clear()
        self.addCleanup(translation.deactivate)
        self.women = Category.objects.create(name="زنانه", name_en="Women")
        self.trousers = Category.objects.create(name="شلوار", name_en="Trousers", parent=self.women)
        self.coat = Product.objects.create(name="پالتو زمستانی", name_en="Winter coat", price=Decimal("900000"))
        self.coat.categories.add(self.trousers)
        self.sale = Product.objects.create(name="مانتو حراجی", price=Decimal("500000"), discount_percent=20)
        self.sale.categories.add(self.trousers)


class ModelRulesTests(TestCase):
    def test_tab_source_must_fit_the_menu_type(self):
        products = MegaMenu.objects.create(name="a", kind=Kind.PRODUCTS)
        catalog = MegaMenu.objects.create(name="b", kind=Kind.CATALOG)
        with self.assertRaises(ValidationError) as ctx:
            MegaMenuTab(menu=catalog, source=Source.FEATURED).full_clean()
        self.assertIn("source", ctx.exception.message_dict)
        with self.assertRaises(ValidationError):
            MegaMenuTab(menu=products, source=Source.LINKS, title_fa="x").full_clean()
        MegaMenuTab(menu=products, source=Source.NEW).full_clean()                         # title is optional here
        MegaMenuTab(menu=catalog, source=Source.LINKS, title_fa="زنانه").full_clean()

    def test_link_tab_needs_a_title(self):
        catalog = MegaMenu.objects.create(name="b", kind=Kind.CATALOG)
        with self.assertRaises(ValidationError) as ctx:
            MegaMenuTab(menu=catalog, source=Source.LINKS).full_clean()
        self.assertIn("title_fa", ctx.exception.message_dict)

    def test_default_tab_titles_follow_the_language(self):
        tab = MegaMenuTab(source=Source.NEW)
        with translation.override("en"):
            self.assertEqual(tab.display_title, "New Arrivals")
        self.assertEqual(MegaMenuTab(source=Source.NEW, title_fa="جدیدها").display_title, "جدیدها")

    def test_mega_menu_only_on_main_header_items_without_submenus(self):
        menu = MegaMenu.objects.create(name="m")
        parent = MenuItem.objects.create(place="header", title_fa="والد", url="#")
        MenuItem(place="header", title_fa="ok", url="#", mega_menu=menu).full_clean()
        with self.assertRaises(ValidationError) as ctx:
            MenuItem(place="header", title_fa="زیر", url="#", parent=parent, mega_menu=menu).full_clean()
        self.assertIn("mega_menu", ctx.exception.message_dict)
        with self.assertRaises(ValidationError):
            MenuItem(place="legal", title_fa="x", url="#", mega_menu=menu).full_clean()
        MenuItem.objects.create(place="header", title_fa="فرزند", url="#", parent=parent)
        parent.mega_menu = menu
        with self.assertRaises(ValidationError):
            parent.full_clean()

    def test_deleting_a_menu_keeps_the_header_item(self):
        menu = MegaMenu.objects.create(name="m")
        item = attach(menu)
        menu.delete()
        item.refresh_from_db()
        self.assertIsNone(item.mega_menu_id)

    def test_category_token_resolves_to_the_shop_filter(self):
        with translation.override("fa"):
            self.assertEqual(resolve_link("category:women"), f"{reverse('shop:list')}?category=women")
            self.assertEqual(resolve_link("category:زنانه"), f"{reverse('shop:list')}?category=%D8%B2%D9%86%D8%A7%D9%86%D9%87")


class BuildTests(ShopData):
    def test_products_menu_has_four_tabs_with_cards_and_categories(self):
        data = megamenu.build(make_products_menu(), "IRT", "fa")
        self.assertEqual(data["variant"], 1)
        kinds = [(t_["kind"]) for t_ in data["tabs"]]
        self.assertEqual(kinds, ["products", "products", "products", "categories"])
        featured, new, sale, categories = data["tabs"]
        self.assertEqual({p["name"] for p in featured["products"]}, {"پالتو زمستانی", "مانتو حراجی"})
        self.assertEqual([p["name"] for p in sale["products"]], ["مانتو حراجی"])
        self.assertEqual(sale["products"][0]["percent"], 20)
        self.assertTrue(sale["products"][0]["old_price"])
        self.assertEqual(categories["categories"][0]["name"], "زنانه")
        self.assertEqual([c["name"] for c in categories["categories"][0]["children"]], ["شلوار"])

    def test_products_menu_without_tabs_shows_the_standard_tabs(self):
        menu = MegaMenu.objects.create(name="bare", kind=Kind.PRODUCTS)
        data = megamenu.build(menu, "IRT", "fa")
        self.assertEqual([t_["kind"] for t_ in data["tabs"]], ["products", "products", "products", "categories"])
        self.assertIsNone(megamenu.build(MegaMenu.objects.create(name="c", kind=Kind.CATALOG), "IRT", "fa"))

    def test_product_count_and_category_limits(self):
        for i in range(5):
            Product.objects.create(name=f"محصول {i}", price=Decimal("1000")).categories.add(self.trousers)
        menu = make_products_menu(products_per_tab=2, categories_limit=1)
        Category.objects.create(name="مردانه").products.add(self.coat)
        data = megamenu.build(menu, "IRT", "fa")
        self.assertEqual(len(data["tabs"][1]["products"]), 2)
        self.assertEqual(len(data["tabs"][3]["categories"]), 1)

    def test_tabs_without_content_are_left_out(self):
        self.sale.delete()
        data = megamenu.build(make_products_menu(), "IRT", "fa")
        self.assertEqual([t_["kind"] for t_ in data["tabs"]], ["products", "products", "categories"])
        Product.objects.all().delete()
        self.assertIsNone(megamenu.build(make_products_menu(), "IRT", "fa"))

    def test_inactive_tabs_and_wrong_type_tabs_are_ignored(self):
        menu = make_products_menu()
        menu.tabs.filter(source=Source.NEW).update(is_active=False)
        MegaMenuTab.objects.create(menu=menu, source=Source.LINKS, title_fa="x")      # not allowed in a type-1 menu
        self.assertEqual(len(megamenu.build(menu, "IRT", "fa")["tabs"]), 3)

    def test_link_rows_line_up_under_their_columns(self):
        menu = make_catalog_menu()
        tab = menu.tabs.get()
        second = MegaMenuColumn.objects.create(tab=tab, title_fa="کفش", order=1)
        MegaMenuLink.objects.create(column=second, title_fa="چکمه", url="#")
        extra = tab.columns.first()
        MegaMenuLink.objects.create(column=extra, title_fa="کت", url="#", order=5)
        data = megamenu.build(menu, "IRT", "fa")["tabs"][0]
        self.assertEqual(data["col_count"], 2)
        self.assertEqual([[l["title"] if l else None for l in row] for row in data["rows"]], [["شلوار", "چکمه"], ["کت", None]])

    def test_banner_needs_an_image(self):
        menu = make_catalog_menu()
        tab = menu.tabs.get()
        tab.banner_title_fa, tab.banner_url = "مجموعهٔ\nتازه", "shop:list"
        tab.save()
        self.assertIsNone(megamenu.build(menu, "IRT", "fa")["tabs"][0]["banner"])
        tab.image = "megamenu/x.png"
        tab.save()
        banner = megamenu.build(menu, "IRT", "fa")["tabs"][0]["banner"]
        self.assertEqual(banner["alt"], "مجموعهٔ تازه")
        self.assertTrue(banner["url"].endswith("/shop/"))

    def test_mobile_tree(self):
        data = megamenu.build(make_products_menu(), "IRT", "fa")
        titles = [n["title"] for n in data["mobile"]]
        self.assertEqual(titles[:3], [tab.display_title for tab in MegaMenuTab.objects.order_by("order")[:3]])
        self.assertEqual(data["mobile"][3]["children"][0]["title"], "شلوار")
        catalog = megamenu.build(make_catalog_menu(), "IRT", "fa")["mobile"]
        self.assertEqual([n["title"] for n in catalog], ["لباس"])            # one tab: its columns come first
        menu = make_catalog_menu()
        MegaMenuTab.objects.create(menu=menu, source=Source.LINKS, title_fa="مردانه")
        MegaMenuColumn.objects.create(tab=menu.tabs.last(), title_fa="کفش")
        MegaMenuLink.objects.create(column=menu.tabs.last().columns.get(), title_fa="چکمه", url="#")
        nodes = megamenu.build(menu, "IRT", "fa")["mobile"]
        self.assertEqual([n["title"] for n in nodes], ["زنانه", "مردانه"])     # several tabs: one folder per tab
        self.assertEqual(nodes[0]["children"][0]["children"][0]["title"], "شلوار")


class HeaderRenderTests(ShopData):
    def get(self, name="home"):
        return self.client.get(reverse(name)).content.decode()

    def test_products_menu_in_the_header(self):
        attach(make_products_menu(), "محصولات")
        html = self.get()
        self.assertIn('class="products-megamenu-1"', html)
        self.assertIn('class="mobile-megamenu"', html)
        self.assertIn('class="desktop-megamenu"', html)
        self.assertIn("پالتو زمستانی", html)
        self.assertIn('class="badge-sale"', html)
        self.assertIn(f"{reverse('shop:list')}?category=", html)
        self.assertEqual(html.count('data-bs-toggle="tab"'), 4)
        self.assertEqual(html.count("tab-pane fade"), 4)

    def test_catalog_menu_in_the_header_in_each_language(self):
        attach(make_catalog_menu(), "کالکشن")
        for lang, word in (("fa", "شلوار"), ("en", "Trousers")):
            with self.subTest(lang):
                html = self.client.get(f"/{lang}/").content.decode()
                self.assertIn('class="products-megamenu-2"', html)
                self.assertIn(f">{word}</a>", html)
                self.assertIn("link-row", html)

    def test_two_menus_side_by_side_have_unique_ids(self):
        attach(make_products_menu(), "یک", order=1)
        attach(make_catalog_menu(), "دو", order=2)
        html = self.get()
        self.assertIn("products-megamenu-1", html)
        self.assertIn("products-megamenu-2", html)
        ids = [part.split('"')[0] for part in html.split('data-bs-target="#')[1:]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_inactive_or_empty_menus_fall_back_to_a_plain_link(self):
        menu = make_products_menu()
        attach(menu, "محصولات")
        menu.is_active = False
        menu.save()
        html = self.get()
        self.assertNotIn("megamenu", html.split('id="navmenu"')[1].split("</nav>")[0])
        self.assertIn(">محصولات</a>", html)
        menu.is_active = True
        menu.save()
        Product.objects.all().delete()
        Category.objects.filter(parent__isnull=False).delete()
        Category.objects.all().delete()
        html = self.get()
        self.assertNotIn("products-megamenu", html)
        self.assertIn(">محصولات</a>", html)

    def test_panel_changes_show_up_at_once(self):
        menu = make_catalog_menu()
        attach(menu)
        self.assertIn(">شلوار</a>", self.get())
        link = MegaMenuLink.objects.get()
        link.title_fa = "جین"
        link.save()
        html = self.get()
        self.assertIn(">جین</a>", html)
        self.assertNotIn(">شلوار</a>", html)

    def test_item_with_a_plain_dropdown_still_works(self):
        parent = MenuItem.objects.create(place="header", title_fa="والد", url="#")
        MenuItem.objects.create(place="header", title_fa="فرزند", url="#", parent=parent)
        html = self.get()
        self.assertIn('<li class="dropdown">', html)
        self.assertNotIn("products-megamenu", html)


class PanelTests(ShopData):
    def setUp(self):
        super().setUp()
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-12345-x"))

    def test_screens_are_in_the_menu_and_render(self):
        nav = self.client.get("/panel/").content.decode()
        for key in ("megamenus", "megamenu-tabs", "megamenu-links"):
            self.assertIn(f"/panel/r/{key}/", nav)
        menu = make_catalog_menu()
        for url in ("/panel/r/megamenus/", "/panel/r/megamenu-tabs/", "/panel/r/megamenu-links/", "/panel/r/header-menu/",
                    f"/panel/r/megamenus/{menu.pk}/", f"/panel/r/megamenu-tabs/{menu.tabs.get().pk}/",
                    f"/panel/r/megamenu-links/{MegaMenuLink.objects.get().pk}/",
                    "/panel/r/megamenus/new/", "/panel/r/megamenu-tabs/new/", "/panel/r/megamenu-links/new/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_header_item_form_lists_the_menus_and_saves_the_choice(self):
        menu = make_products_menu()
        form = self.client.get("/panel/r/header-menu/new/").content.decode()
        self.assertIn('name="mega_menu"', form)
        self.assertIn(">products</option>", form)
        response = self.client.post("/panel/r/header-menu/new/", {
            "parent": "", "title_fa": "محصولات", "title_en": "Products", "title_ar": "", "url": "shop:list",
            "mega_menu": menu.pk, "order": 3, "is_active": "on"})
        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and response.context["form"].errors)
        self.assertEqual(MenuItem.objects.get(title_fa="محصولات").mega_menu, menu)

    def test_tab_form_saves_columns_inline_and_rejects_a_wrong_source(self):
        catalog = MegaMenu.objects.create(name="c", kind=Kind.CATALOG)
        base = {"menu": catalog.pk, "title_fa": "مردانه", "title_en": "", "title_ar": "", "banner_title_fa": "",
                "banner_title_en": "", "banner_title_ar": "", "banner_button_fa": "", "banner_button_en": "",
                "banner_button_ar": "", "banner_url": "", "order": 0, "is_active": "on",
                "inl0-TOTAL_FORMS": 1, "inl0-INITIAL_FORMS": 0, "inl0-MIN_NUM_FORMS": 0, "inl0-MAX_NUM_FORMS": 1000,
                "inl0-0-title_fa": "کفش", "inl0-0-title_en": "", "inl0-0-title_ar": "", "inl0-0-order": 0,
                "inl0-0-is_active": "on"}
        bad = self.client.post("/panel/r/megamenu-tabs/new/", {**base, "source": Source.FEATURED})
        self.assertEqual(bad.status_code, 200)
        self.assertFalse(MegaMenuTab.objects.exists())
        ok = self.client.post("/panel/r/megamenu-tabs/new/", {**base, "source": Source.LINKS})
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(MegaMenuColumn.objects.get().tab.title_fa, "مردانه")

    def test_link_picker_lists_shop_categories(self):
        groups = dict((title, items) for title, items in link_groups())
        values = [v for v, _label, _path in groups["دسته‌بندی‌های فروشگاه"]]
        self.assertIn(f"category:{self.women.slug}", values)
        form = self.client.get("/panel/r/megamenu-links/new/").content.decode()
        self.assertIn("link-picker", form)
        self.assertIn(f"category:{self.trousers.slug}", form)


class PanelTextsTests(TestCase):
    def test_every_text_of_the_new_screens_is_translated(self):
        missing = []
        for res in (REGISTRY["megamenus"], REGISTRY["megamenu-tabs"], REGISTRY["megamenu-links"]):
            texts = {res.title, *(title for title, _ in res.fieldsets), *(inl.title for inl in res.inlines)}
            for model in {res.model, *(inl.model for inl in res.inlines), MenuItem}:
                for field in model._meta.concrete_fields:
                    if field.name == "id" or (model is MenuItem and field.name != "mega_menu"):
                        continue
                    texts.add(strip_language_note(str(field.verbose_name)))
                    if field.help_text:
                        texts.add(str(field.help_text))
                    texts.update(str(label) for _value, label in (field.choices or ()))
            missing += [(res.key, text) for text in texts if text == t(text, "en") or text == t(text, "ar")]
        self.assertEqual(missing, [])


class SeedCommandTests(ShopData):
    def run_command(self, *args):
        out = StringIO()
        call_command("seed_megamenus", *args, stdout=out)
        return out.getvalue()

    def test_creates_both_menus_from_the_shop_and_is_repeatable(self):
        leaf = Category.objects.create(name="جین", name_en="Jeans", parent=self.trousers)
        self.run_command("--attach")
        products, catalog = MegaMenu.objects.get(kind=Kind.PRODUCTS), MegaMenu.objects.get(kind=Kind.CATALOG)
        self.assertEqual(products.tabs.count(), 4)
        tab = catalog.tabs.get()
        self.assertEqual(tab.title_fa, "زنانه")
        self.assertEqual(tab.columns.get().title_en, "Trousers")
        self.assertEqual(tab.columns.get().links.get().url, f"category:{leaf.slug}")
        self.assertEqual(MenuItem.objects.filter(mega_menu__isnull=False).count(), 2)
        self.run_command("--attach")
        self.assertEqual(MegaMenu.objects.count(), 2)
        self.assertEqual(MegaMenuTab.objects.count(), 5)
        self.assertEqual(MenuItem.objects.filter(mega_menu__isnull=False).count(), 2)

    def test_second_menu_is_not_attached_while_it_is_empty(self):
        Category.objects.filter(parent__isnull=False).delete()
        Category.objects.all().delete()
        self.run_command("--attach")
        self.assertEqual(list(MenuItem.objects.values_list("mega_menu__kind", flat=True)), [Kind.PRODUCTS])
