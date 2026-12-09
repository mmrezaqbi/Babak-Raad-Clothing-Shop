from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from shop.models import Color, Product, Size

from .models import Cart


class CartTests(TestCase):
    def setUp(self):
        self.s, self.m = Size.objects.create(name="S"), Size.objects.create(name="M")
        self.red = Color.objects.create(name="قرمز")
        self.p = Product.objects.create(name="ست", price=Decimal("1000"), discount_percent=20)
        self.p.sizes.add(self.s, self.m)
        self.p.colors.add(self.red)
        self.plain = Product.objects.create(name="شال", price=Decimal("500"))

    def add(self, product, **data):
        return self.client.post(
            reverse("cart:add", args=[product.pk]), data,
            headers={"X-Requested-With": "XMLHttpRequest"},
        )

    def test_size_and_color_required_when_product_has_them(self):
        r = self.add(self.p, quantity=1)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(r.json()["ok"])

    def test_add_same_variant_increments_and_prices_use_discount(self):
        self.add(self.p, size=self.s.pk, color=self.red.pk, quantity=1)
        r = self.add(self.p, size=self.s.pk, color=self.red.pk, quantity=2)
        d = r.json()
        self.assertTrue(d["ok"])
        self.assertEqual(d["count"], 3)
        self.assertEqual(Decimal(d["subtotal"]), Decimal("3000"))
        self.assertEqual(Decimal(d["total"]), Decimal("2400"))
        self.assertEqual(Decimal(d["discount"]), Decimal("600"))

    def test_different_size_is_a_separate_line(self):
        self.add(self.p, size=self.s.pk, color=self.red.pk)
        self.add(self.p, size=self.m.pk, color=self.red.pk)
        self.assertEqual(Cart.objects.get().items.count(), 2)

    def test_product_without_variants_rejects_size(self):
        self.assertEqual(self.add(self.plain, size=self.s.pk).status_code, 400)
        self.assertEqual(self.add(self.plain, quantity=1).status_code, 200)

    def test_quantity_limit_update_remove(self):
        self.add(self.plain, quantity=1)
        item = Cart.objects.get().items.get()
        url = reverse("cart:update", args=[item.pk])
        self.assertEqual(self.client.post(url, {"quantity": 99}, headers={"X-Requested-With": "XMLHttpRequest"}).status_code, 400)
        self.assertEqual(self.client.post(url, {"quantity": 4}).status_code, 302)
        item.refresh_from_db(); self.assertEqual(item.quantity, 4)
        self.client.post(reverse("cart:remove", args=[item.pk]))
        self.assertTrue(Cart.objects.get().is_empty)

    def test_inactive_product_excluded_from_totals(self):
        self.add(self.plain, quantity=2)
        self.plain.is_active = False; self.plain.save()
        cart = Cart.objects.get()
        self.assertEqual(cart.total, 0); self.assertEqual(cart.total_quantity, 0)

    def test_guest_cart_merges_on_login(self):
        User = get_user_model()
        u = User.objects.create_user("ali", password="pw12345!")
        Cart.objects.create(user=u).add(self.plain, quantity=2)
        self.add(self.plain, quantity=3)  # added as a guest
        self.assertEqual(Cart.objects.filter(user__isnull=True).count(), 1)
        self.client.login(username="ali", password="pw12345!")  # fires user_logged_in
        self.assertEqual(Cart.objects.filter(user__isnull=True).count(), 0)
        self.assertEqual(u.cart.items.get().quantity, 5)

    def test_other_users_item_cannot_be_modified(self):
        self.add(self.plain, quantity=1)
        item = Cart.objects.get().items.get()
        from django.test import Client
        other = Client()
        r = other.post(reverse("cart:remove", args=[item.pk]))
        self.assertTrue(Cart.objects.get().items.filter(pk=item.pk).exists())

    def test_cart_page_renders(self):
        self.assertEqual(self.client.get(reverse("cart:detail")).status_code, 200)

class CartStockTests(TestCase):
    """Per-variant stock: black/S and black/M are tracked separately."""

    def setUp(self):
        from shop.models import ProductVariant
        self.s, self.m = Size.objects.create(name="S"), Size.objects.create(name="M")
        self.black = Color.objects.create(name="مشکی")
        self.p = Product.objects.create(name="مانتو", price=Decimal("1000"))
        self.v_s = ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=3)
        self.v_m = ProductVariant.objects.create(product=self.p, color=self.black, size=self.m, stock=0)

    def add(self, size, qty=1, color=None):
        return self.client.post(
            reverse("cart:add", args=[self.p.pk]),
            {"size": size.pk, "color": (color or self.black).pk, "quantity": qty},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )

    def test_in_stock_size_can_be_added_out_of_stock_size_cannot(self):
        self.assertTrue(self.add(self.s, 2).json()["ok"])
        r = self.add(self.m, 1)
        self.assertEqual(r.status_code, 400)
        self.assertIn("ناموجود", r.json()["message"])

    def test_cannot_exceed_stock_even_across_several_adds(self):
        self.assertTrue(self.add(self.s, 2).json()["ok"])
        r = self.add(self.s, 2)  # 2 + 2 > 3
        self.assertEqual(r.status_code, 400)
        self.assertIn("3", r.json()["message"])
        self.assertEqual(Cart.objects.get().items.get().quantity, 2)

    def test_failed_add_leaves_no_empty_line(self):
        self.add(self.m, 1)                     # out of stock
        self.client.post(reverse("cart:add", args=[self.p.pk]), {"quantity": 1})  # size missing
        cart = Cart.objects.first()
        self.assertTrue(cart is None or cart.items.count() == 0)

    def test_combination_that_does_not_exist_is_rejected(self):
        white = Color.objects.create(name="سفید")
        self.assertEqual(self.add(self.s, 1, color=white).status_code, 400)

    def test_line_whose_stock_dropped_to_zero_leaves_the_totals(self):
        self.add(self.s, 2)
        self.v_s.stock = 0; self.v_s.save()
        cart = Cart.objects.get()
        self.assertEqual((cart.total, cart.total_quantity), (0, 0))
        item = cart.items.get()
        self.assertFalse(item.is_available)

    def test_update_quantity_respects_stock(self):
        self.add(self.s, 1)
        item = Cart.objects.get().items.get()
        r = self.client.post(reverse("cart:update", args=[item.pk]), {"quantity": 5},
                            headers={"X-Requested-With": "XMLHttpRequest"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(reverse("cart:update", args=[item.pk]), {"quantity": 3},
                             headers={"X-Requested-With": "XMLHttpRequest"})
        self.assertTrue(r.json()["ok"])

    def test_merge_is_capped_by_stock(self):
        User = get_user_model()
        u = User.objects.create_user("ali", password="pw12345!")
        Cart.objects.create(user=u).add(self.p, self.s, self.black, 2)
        self.add(self.s, 2)  # guest
        self.client.login(username="ali", password="pw12345!")
        self.assertEqual(u.cart.items.get().quantity, 3)  # 2 + 2 capped at stock 3