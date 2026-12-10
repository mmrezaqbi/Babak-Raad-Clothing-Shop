import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import translation

from shop.models import Category, Product

from .langtabs import arrange, arrange_sections
from .panel_i18n import LANGUAGE_COOKIE
from .registry import RESOURCES

# a 1x1 transparent PNG
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82")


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


class ArrangeSectionsTests(SimpleTestCase):
    def test_translations_follow_their_persian_field_into_its_tab(self):
        sections = arrange_sections((("Main", ("name", "price")), ("Translation", ("name_en", "name_ar"))))
        self.assertEqual(sections, [{"title": "Main", "shared": ["price"], "lang_first": True,
                                     "langs": [("fa", ["name"]), ("ar", ["name_ar"]), ("en", ["name_en"])]}])

    def test_plain_fieldset_keeps_its_order_and_puts_shared_fields_first(self):
        sections = arrange_sections((("Specs", ("categories", "fabric")), ("Tr", ("fabric_en",))))
        self.assertEqual(sections[0]["shared"], ["categories"])
        self.assertFalse(sections[0]["lang_first"])

    def test_every_field_of_every_screen_lands_in_exactly_one_tab(self):
        for res in RESOURCES:
            shown = []
            for s in arrange_sections(res.fieldsets):
                shown += s["shared"] + [n for _, names in s["langs"] for n in names]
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

    def test_product_form_is_split_into_section_tabs(self):
        response = self.client.get("/panel/r/products/new/")
        self.assertContains(response, 'class="sec-tabs"')
        self.assertGreaterEqual(response.content.decode().count("data-sec="), 6)    # main info, specs, discount, media, SEO + inlines
        self.assertContains(response, 'class="rowcard"')

    def test_error_opens_the_persian_tab(self):
        response = self.client.post("/panel/r/sizes/new/", {"name": "", "order": "0", "name_en": "x"})
        self.assertContains(response, 'data-tab="fa"')
        self.assertContains(response, "has-error")

    def test_error_opens_the_section_that_has_it(self):
        response = self.client.post("/panel/r/products/new/", {"name": "x", "price": "not-a-number"})
        self.assertContains(response, 'class="has-error"')
        self.assertContains(response, 'class="cnt"')

    def test_arabic_panel_keeps_decimal_prices_editable(self):
        product = Product.objects.create(name="x", price=Decimal("12.50"))
        self.client.cookies[LANGUAGE_COOKIE] = "ar"
        self.assertContains(self.client.get(f"/panel/r/products/{product.pk}/"), 'value="12.50"')

    def test_list_cells_carry_their_column_title_for_phones(self):
        Product.objects.create(name="x", price=Decimal("5"))
        self.assertContains(self.client.get("/panel/r/products/"), "data-label=")

    def test_uploaded_image_is_previewed_not_just_linked(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, True)
        with override_settings(MEDIA_ROOT=media):
            category = Category.objects.create(name="x", image=SimpleUploadedFile("c.png", PNG, "image/png"))
            response = self.client.get(f"/panel/r/categories/{category.pk}/")
        self.assertContains(response, 'class="imgf-prev"')
        self.assertContains(response, f'<img src="{category.image.url}"')
        self.assertContains(response, f'name="image-clear"')

    def test_language_switch_sets_cookie_and_stays_on_site(self):
        response = self.client.post("/panel/language/", {"language": "en", "next": "https://evil.example/"})
        self.assertEqual(response.url, "/panel/")
        self.assertEqual(response.cookies[LANGUAGE_COOKIE].value, "en")
