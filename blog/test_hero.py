from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import translation

from dashboard.models import HomeHeroSettings
from shop.models import Product


class HeroTests(TestCase):
    def setUp(self):
        self.addCleanup(translation.deactivate)
        self.products = [Product.objects.create(name=f"p{i}", price=Decimal("100")) for i in range(6)]

    def hero_ids(self):
        ctx = self.client.get("/fa/").context
        return [c.product.pk for c in [ctx["hero_featured"], *ctx["hero_minis"]] if c]

    def choose(self, first=None, second=None, third=None):
        hero = HomeHeroSettings.load()
        hero.featured_product, hero.second_product, hero.third_product = first, second, third
        hero.save()

    def test_automatic_when_nothing_is_chosen(self):
        ids = self.hero_ids()
        self.assertEqual(len(set(ids)), 3)

    def test_chosen_products_are_shown_in_their_order(self):
        p = self.products
        self.choose(p[2], p[0], p[1])
        self.assertEqual(self.hero_ids(), [p[2].pk, p[0].pk, p[1].pk])

    def test_inactive_choice_is_replaced_without_duplicates(self):
        p = self.products
        self.choose(p[2], p[0], p[1])
        Product.objects.filter(pk=p[0].pk).update(is_active=False)
        ids = self.hero_ids()
        self.assertEqual([ids[0], ids[2]], [p[2].pk, p[1].pk])
        self.assertEqual(len(set(ids)), 3)
        self.assertNotIn(p[0].pk, ids)

    def test_single_product_shop_still_shows_it(self):
        only = self.products[0]
        Product.objects.exclude(pk=only.pk).delete()
        self.choose(second=only)
        self.assertEqual(self.hero_ids(), [only.pk])

    def test_texts_buttons_and_visibility(self):
        hero = HomeHeroSettings.load()
        hero.title_fa, hero.primary_text_fa, hero.primary_url = "عنوان تازه", "برو", "shop:list"
        hero.save()
        response = self.client.get("/fa/")
        self.assertContains(response, "عنوان تازه")
        self.assertContains(response, 'href="/fa/shop/" class="btn-primary">برو</a>')
        hero.is_enabled = False
        hero.save()
        self.assertNotContains(self.client.get("/fa/"), 'id="hero"')

    def test_panel_saves_the_choice_and_rejects_duplicates(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@example.com", "x-12345-x"))
        p = self.products
        HomeHeroSettings.load()
        data = {"is_enabled": "on", "show_features": "on", "feature1_icon": "bi-truck", "feature2_icon": "bi-award",
                "feature3_icon": "bi-headset", "featured_product": p[3].pk, "second_product": p[4].pk,
                "third_product": p[5].pk}
        self.assertEqual(self.client.get("/panel/r/home-hero/1/").status_code, 200)
        self.assertEqual(self.client.post("/panel/r/home-hero/1/", data).status_code, 302)
        self.assertEqual(HomeHeroSettings.load().product_ids, [p[3].pk, p[4].pk, p[5].pk])
        response = self.client.post("/panel/r/home-hero/1/", {**data, "third_product": p[3].pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(HomeHeroSettings.load().third_product_id, p[5].pk)
