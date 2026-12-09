from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.utils import translation

from shop.models import Product

from .langtabs import arrange
from .panel_i18n import LANGUAGE_COOKIE
from .registry import RESOURCES


class ArrangeTests(SimpleTestCase):
    def test_both_naming_styles_are_split_into_tabs(self):
        panes, shared = arrange((("A", ("name", "price", "title_fa", "title_en", "title_ar")),
                                 ("T", ("name_en", "name_ar"))))
        self.assertEqual(panes, [("fa", [("A", ["name", "title_fa"])]),
                                 ("ar", [("A", ["name_ar", "title_ar"])]),
                                 ("en", [("A", ["name_en", "title_en"])])])
        self.assertEqual(shared, [("A", ["price"])])

    def test_no_field_of_any_screen_is_lost(self):
        for res in RESOURCES:
            panes, shared = arrange(res.fieldsets)
            shown = [n for _, groups in panes for _, names in groups for n in names]
            shown += [n for _, names in shared for n in names]
            self.assertCountEqual(shown, [n for _, names in res.fieldsets for n in names], res.key)


class PanelPageTests(TestCase):
    def setUp(self):
        self.addCleanup(translation.deactivate)     # a panel request leaves its language active
        self.client.force_login(get_user_model().objects.create_superuser("boss", "boss@example.com", "x-12345-x"))

    def test_every_add_page_renders_in_every_panel_language(self):
        for lang, direction in (("fa", "rtl"), ("ar", "rtl"), ("en", "ltr")):
            self.client.cookies[LANGUAGE_COOKIE] = lang
            for res in RESOURCES:
                if res.can_add:
                    response = self.client.get(f"/panel/r/{res.key}/new/")
                    self.assertContains(response, f'<html lang="{lang}" dir="{direction}">', msg_prefix=res.key)
            for url in ("/panel/", "/panel/stats/", "/panel/single-sizes/", "/panel/single-sizes/?sizes=2", "/panel/r/products/"):
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_product_form_has_three_tabs(self):
        response = self.client.get("/panel/r/products/new/")
        for code in ("fa", "ar", "en"):
            self.assertContains(response, f'data-go="{code}"')

    def test_error_opens_the_persian_tab(self):
        response = self.client.post("/panel/r/sizes/new/", {"name": "", "order": "0", "name_en": "x"})
        self.assertContains(response, 'data-tab="fa"')
        self.assertContains(response, "has-error")

    def test_arabic_panel_keeps_decimal_prices_editable(self):
        product = Product.objects.create(name="x", price=Decimal("12.50"))
        self.client.cookies[LANGUAGE_COOKIE] = "ar"
        self.assertContains(self.client.get(f"/panel/r/products/{product.pk}/"), 'value="12.50"')

    def test_language_switch_sets_cookie_and_stays_on_site(self):
        response = self.client.post("/panel/language/", {"language": "en", "next": "https://evil.example/"})
        self.assertEqual(response.url, "/panel/")
        self.assertEqual(response.cookies[LANGUAGE_COOKIE].value, "en")
