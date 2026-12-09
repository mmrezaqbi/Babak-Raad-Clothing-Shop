from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from .models import PageView
from .reports import build_report
from .tracking import detect_browser, detect_device

CHROME_PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1 Version/17.0 Mobile/15E148 Safari/604.1"


class TrackingTests(TestCase):
    def get(self, url, ua=CHROME_PC, **extra):
        return self.client.get(url, HTTP_USER_AGENT=ua, HTTP_ACCEPT="text/html", **extra)

    def home(self):
        with translation.override("fa"):
            return reverse("home")

    def test_device_and_browser_detection(self):
        self.assertEqual(detect_device(IPHONE), "mobile")
        self.assertEqual(detect_device(CHROME_PC), "desktop")
        self.assertEqual(detect_browser(CHROME_PC), "Chrome")
        self.assertEqual(detect_browser(IPHONE), "Safari")

    def test_page_view_is_recorded_without_personal_data(self):
        self.get(self.home(), HTTP_REFERER="https://www.google.com/search?q=x")
        view = PageView.objects.get()
        self.assertEqual(view.referrer_host, "www.google.com")
        self.assertEqual(len(view.visitor), 16)
        self.assertEqual(view.language, "fa")

    def test_same_visitor_across_pages(self):
        self.get(self.home())
        self.get(self.home())
        self.assertEqual(PageView.objects.count(), 2)
        self.assertEqual(PageView.objects.values("visitor").distinct().count(), 1)

    def test_bots_ajax_and_panel_are_ignored(self):
        self.get(self.home(), ua="Googlebot/2.1")
        self.client.get(self.home(), HTTP_USER_AGENT=CHROME_PC, HTTP_ACCEPT="application/json")
        self.get("/panel/login/")
        self.assertEqual(PageView.objects.count(), 0)

    def test_staff_traffic_is_ignored(self):
        staff = get_user_model().objects.create_user("boss", "b@x.com", "pw12345678", is_staff=True)
        self.client.force_login(staff)
        self.get(self.home())
        self.assertEqual(PageView.objects.count(), 0)


class ReportAndPanelTests(TestCase):
    def setUp(self):
        for i, path in enumerate(["/fa/", "/fa/", "/fa/cart/"]):
            PageView.objects.create(path=path, visitor=f"v{i % 2}", language="fa", device="mobile", browser="Chrome",
                                    utm_source="instagram" if i == 0 else "")

    def test_report_numbers(self):
        r = build_report(7)
        self.assertEqual(r["totals"], {"views": 3, "visitors": 2})
        self.assertEqual(r["summary"]["today"]["views"], 3)
        self.assertEqual(r["pages"][0]["name"], "/fa/")
        self.assertEqual(r["pages"][0]["n"], 2)
        self.assertEqual({s["name"] for s in r["sources"]}, {"instagram", "مستقیم / نامشخص"})
        self.assertEqual(len(r["series"]), 7)

    def test_old_views_are_outside_the_range(self):
        old = PageView.objects.create(path="/fa/old/", visitor="z")
        PageView.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=40))
        self.assertEqual(build_report(30)["totals"]["views"], 3)
        self.assertEqual(build_report(90)["totals"]["views"], 4)

    def test_panel_page_needs_permission_and_shows_jalali(self):
        url = reverse("dashboard:stats")
        self.assertEqual(self.client.get(url).status_code, 302)                         # not logged in
        staff = get_user_model().objects.create_user("st", "s@x.com", "pw12345678", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 403)                         # no permission
        admin = get_user_model().objects.create_superuser("root", "r@x.com", "pw12345678")
        self.client.force_login(admin)
        resp = self.client.get(url + "?days=30")
        self.assertContains(resp, "آمار بازدید")
        self.assertContains(resp, "تاریخ‌ها شمسی است")
        self.assertEqual(self.client.get(url + "?days=abc").status_code, 200)
