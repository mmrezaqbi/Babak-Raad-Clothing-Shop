from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import AboutFeature, AboutPage, AboutStat, AboutTestimonial, MenuItem

User = get_user_model()


class AboutPageTests(TestCase):
    url = "/fa/about/"

    def setUp(self):
        self.about = AboutPage.load()

    def test_page_renders_with_site_layout_and_default_content(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, "about.html")
        self.assertTemplateUsed(r, "base.html")
        self.assertContains(r, self.about.title_fa)
        self.assertNotContains(r, "Nemo enim ipsam")      # no demo lorem ipsum is left

    def test_texts_come_from_the_database_in_each_language(self):
        self.about.title_fa, self.about.title_en = "داستان ما", "Our story"
        # AboutPage.load() fills the Arabic title by default, so empty it here to test the fallback
        self.about.title_ar = ""
        self.about.text_fa = "پاراگراف اول\n\nپاراگراف دوم"
        self.about.save()
        r = self.client.get(self.url)
        self.assertContains(r, "داستان ما")
        self.assertContains(r, 'class="about-text"', count=2)
        self.assertContains(self.client.get("/en/about/"), "Our story")
        # Arabic is empty: the page falls back to another language instead of showing a blank title
        self.assertContains(self.client.get("/ar/about/"), "داستان ما")

    def test_features_stats_and_testimonials(self):
        AboutFeature.objects.create(page=self.about, icon="bi-truck", title_fa="ارسال سریع", text_fa="در سراسر کشور",
                                    url="cart:detail", order=1)
        AboutFeature.objects.create(page=self.about, title_fa="پنهان", is_active=False)
        AboutStat.objects.create(page=self.about, icon="bi-people", number=250, label_fa="مشتری راضی")
        AboutTestimonial.objects.create(page=self.about, name="سارا", position_fa="مشتری", text_fa="عالی بود",
                                        highlight=True)
        r = self.client.get(self.url)
        self.assertContains(r, "ارسال سریع")
        self.assertContains(r, 'href="/fa/cart/"')            # a URL name typed in the panel is resolved
        self.assertNotContains(r, "پنهان")                      # inactive items are not shown
        self.assertContains(r, 'data-purecounter-end="250"')
        self.assertContains(r, "مشتری راضی")
        self.assertContains(r, "عالی بود")
        self.assertContains(r, "testimonial-item highlight")

    def test_sections_can_be_switched_off_and_are_hidden_when_empty(self):
        self.assertNotContains(self.client.get(self.url), 'id="stats"')            # nothing to show yet
        self.assertNotContains(self.client.get(self.url), 'id="testimonials"')
        AboutStat.objects.create(page=self.about, number=5, label_fa="تعداد")
        AboutTestimonial.objects.create(page=self.about, name="علی", text_fa="خوب")
        self.assertContains(self.client.get(self.url), 'id="stats"')
        self.about.show_stats = self.about.show_testimonials = False
        self.about.save()
        r = self.client.get(self.url)
        self.assertNotContains(r, 'id="stats"')
        self.assertNotContains(r, 'id="testimonials"')

    def test_menu_item_and_sitemap_reach_the_page(self):
        self.assertEqual(MenuItem(url="about").resolved_url, reverse("about"))
        self.assertContains(self.client.get("/sitemap.xml"), "/fa/about/")

    def test_about_page_is_a_singleton(self):
        AboutPage(title_fa="دوم").save()
        self.assertEqual(AboutPage.objects.count(), 1)


class AboutPanelTests(TestCase):
    """The page is edited in the panel (/panel/r/about/), including the three lists below the form."""

    def setUp(self):
        self.admin = User.objects.create_superuser("boss", "boss@example.com", "Xr9!pLq2#vB")
        AboutPage.load()
        self.edit_url = reverse("dashboard:edit", kwargs={"key": "about", "pk": 1})

    def management(self, **totals):
        data = {}
        for prefix in ("inl0", "inl1", "inl2"):
            data.update({f"{prefix}-TOTAL_FORMS": totals.get(prefix, 0), f"{prefix}-INITIAL_FORMS": 0,
                         f"{prefix}-MIN_NUM_FORMS": 0, f"{prefix}-MAX_NUM_FORMS": 1000})
        return data

    def test_panel_requires_staff(self):
        r = self.client.get(reverse("dashboard:list", kwargs={"key": "about"}))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("dashboard:login"), r["Location"])

    def test_staff_without_permission_is_refused(self):
        staff = User.objects.create_user("editor", "e@example.com", "Xr9!pLq2#vB", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.edit_url).status_code, 403)

    def test_list_opens_the_single_page_and_form_renders(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("dashboard:list", kwargs={"key": "about"}))
        self.assertRedirects(r, self.edit_url, fetch_redirect_response=False)
        self.assertContains(self.client.get(self.edit_url), "title_fa")

    def test_saving_updates_the_public_page_and_adds_a_feature(self):
        self.client.force_login(self.admin)
        data = {"title_fa": "عنوان تازه", "text_fa": "متن تازه", "show_video": "on", "show_features": "on",
                "show_stats": "on", "show_testimonials": "on", **self.management(inl0=1),
                "inl0-0-id": "", "inl0-0-page": "1", "inl0-0-icon": "bi-truck", "inl0-0-title_fa": "ارسال سریع",
                "inl0-0-order": "0", "inl0-0-is_active": "on"}
        r = self.client.post(self.edit_url, data)
        self.assertRedirects(r, self.edit_url, fetch_redirect_response=False)
        self.assertEqual(AboutPage.objects.get().title_fa, "عنوان تازه")
        self.assertEqual(AboutFeature.objects.get().title_fa, "ارسال سریع")
        r = self.client.get("/fa/about/")
        self.assertContains(r, "عنوان تازه")
        self.assertContains(r, "ارسال سریع")

    def test_invalid_icon_is_rejected(self):
        self.client.force_login(self.admin)
        data = {**self.management(inl0=1), "inl0-0-id": "", "inl0-0-page": "1", "inl0-0-icon": "star; x",
                "inl0-0-title_fa": "x", "inl0-0-order": "0", "inl0-0-is_active": "on"}
        r = self.client.post(self.edit_url, data)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(AboutFeature.objects.exists())