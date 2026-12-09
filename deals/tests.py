from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cart.models import Cart
from orders.services import create_order
from shop.models import Color, Product, ProductVariant, Size

from .models import DealsPageSettings, SingleSizeOffer
from .pricing import apply_offer
from .single_sizes import rows


class DealsPageTests(TestCase):
    def test_page_renders_and_has_seo(self):
        resp = self.client.get(reverse("deals:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'rel="canonical"')
        self.assertContains(resp, "index, follow")

    def test_unpublished_is_404_for_visitors(self):
        cfg = DealsPageSettings.load()
        cfg.is_enabled = False
        cfg.save()
        self.assertEqual(self.client.get(reverse("deals:list")).status_code, 404)

    def test_filtered_copy_is_noindex(self):
        resp = self.client.get(reverse("deals:list") + "?sort=price_asc")
        self.assertContains(resp, "noindex, follow")

    def test_sitemap_lists_page(self):
        resp = self.client.get("/sitemap.xml")
        self.assertContains(resp, "/deals/")


class SingleSizeTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name="هودی تست", price=Decimal("1000"))
        self.color = Color.objects.create(name="مشکی")
        self.s, self.m, self.l = (Size.objects.create(name=n, order=i) for i, n in enumerate("SML"))
        self.variants = {size: ProductVariant.objects.create(product=self.product, color=self.color, size=size,
                                                             stock=1 if size == self.m else 0)
                         for size in (self.s, self.m, self.l)}
        self.url = reverse("dashboard:single_size_form", args=[self.product.pk, self.color.pk])
        self.client.force_login(get_user_model().objects.create_superuser("boss", "boss@example.com", "x"))

    def restock(self, size, units):
        ProductVariant.objects.filter(pk=self.variants[size].pk).update(stock=units)

    def save_price(self, price="700"):
        return self.client.post(self.url, {"action": "save", "price_IRT": price})

    def line(self, size):
        cart = Cart.objects.create()
        return cart, cart.add(self.product, size, self.color)

    def test_filters_by_number_of_sizes_left(self):
        self.assertEqual([len(rows()[1]), len(rows()[2])], [1, 0])
        self.restock(self.l, 2)
        self.assertEqual([len(rows()[1]), len(rows()[2])], [0, 1])
        self.restock(self.s, 2)                      # every size available: in neither list
        self.assertEqual([len(rows()[1]), len(rows()[2])], [0, 0])

    def test_panel_screen_and_ajax_form(self):
        self.assertContains(self.client.get(reverse("dashboard:single_sizes")), self.url)
        self.assertIn("price_IRT", self.client.get(self.url).json()["html"])

    def test_price_must_be_lower(self):
        self.assertEqual(self.save_price("1000").status_code, 400)
        self.assertFalse(SingleSizeOffer.objects.exists())

    def test_saved_price_shows_on_deals_page_and_applies_in_cart(self):
        self.assertNotContains(self.client.get(reverse("deals:list")), 'id="deals-onesize"')
        self.assertEqual(self.save_price("۷۰۰").status_code, 200)
        self.assertContains(self.client.get(reverse("deals:list")), 'id="deals-onesize"')
        self.assertEqual(self.line(self.m)[1].unit_price, Decimal("700"))

    def test_restock_pauses_the_price(self):
        self.save_price()
        self.restock(self.l, 5)
        self.assertEqual(self.line(self.m)[1].unit_price, Decimal("1000"))
        self.assertNotContains(self.client.get(reverse("deals:list")), 'id="deals-onesize"')

    def test_buying_the_last_unit_keeps_the_price(self):
        self.save_price()
        cart, _line = self.line(self.m)
        order = create_order(cart, {"first_name": "a", "last_name": "b", "phone": "09120000000",
                                    "city": "x", "address": "y"})
        self.assertEqual(order.items.get().unit_price, Decimal("700"))

    def test_remove(self):
        self.save_price()
        self.client.post(self.url, {"action": "remove"})
        self.assertFalse(SingleSizeOffer.objects.exists())


class PricingTests(TestCase):
    def test_offer_never_raises_price(self):
        offer = SingleSizeOffer(price=Decimal("500"))
        self.assertEqual(apply_offer((Decimal("1000"), Decimal("900")), offer, "IRT"), (Decimal("1000"), Decimal("500")))
        self.assertEqual(apply_offer((Decimal("1000"), Decimal("400")), offer, "IRT"), (Decimal("1000"), Decimal("400")))
        self.assertIsNone(apply_offer(None, offer, "IRT"))
