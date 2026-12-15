import base64
import io
import json
import os
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.contrib.auth.models import Permission, User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from shop.models import Product

from . import client as gsc
from . import reports, sync
from .addresses import sitemap_urls
from .models import DailyTotal, IndexStatus, PageDaily, QueryDaily, SitemapStatus, SyncRun

SITE = "https://example.com"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TODAY = date(2026, 12, 14)


class FakeGoogle:
    """Stands in for urlopen: answers like the three Google endpoints and remembers what was asked."""

    def __init__(self):
        self.requests, self.rows, self.fail = [], {}, {}

    def __call__(self, request, timeout):
        self.requests.append(request)
        url = request.full_url
        for part, status in self.fail.items():
            if part in url:
                if status is None:
                    raise URLError("timed out")
                raise HTTPError(url, status, "x", {}, io.BytesIO(b'{"error": {"message": "nope"}}'))
        if url == gsc.TOKEN_URI:
            answer = {"access_token": "tok", "expires_in": 3600}
        elif url.endswith("searchAnalytics/query"):
            body = json.loads(request.data)
            rows = self.rows.get(tuple(body["dimensions"]), [])
            answer = {"rows": rows[body["startRow"]:body["startRow"] + body["rowLimit"]]}
        elif url.endswith("/sitemaps"):
            answer = {"sitemap": [{"path": f"{SITE}/sitemap.xml", "errors": "0", "warnings": "2",
                                   "lastSubmitted": "2026-12-01T10:00:00.000Z",
                                   "contents": [{"type": "web", "submitted": "12"}]}]}
        else:
            answer = {"inspectionResult": {"indexStatusResult": {
                "verdict": "NEUTRAL", "coverageState": "Crawled - currently not indexed",
                "userCanonical": f"{SITE}/a/", "googleCanonical": f"{SITE}/b/",
                "lastCrawlTime": "2026-12-10T08:00:00Z"}}}
        return io.BytesIO(json.dumps(answer).encode())


def row(keys, clicks, impressions, position):
    return {"keys": keys, "clicks": clicks, "impressions": impressions, "position": position}


class Base(TestCase):
    def setUp(self):
        # The file is closed before anything reopens it: Windows refuses to open a file twice.
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as key_file:
            json.dump({"client_email": "bot@x.iam.gserviceaccount.com", "private_key": KEY.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption()).decode()}, key_file)
        self.addCleanup(os.unlink, key_file.name)
        self.key_path = key_file.name
        override = override_settings(SITE_URL=SITE, GSC_SITE_URL="sc-domain:example.com",
                                     GSC_CREDENTIALS_FILE=key_file.name)
        override.enable()
        self.addCleanup(override.disable)
        self.google = FakeGoogle()
        patcher = mock.patch.object(gsc, "urlopen", self.google)
        patcher.start()
        self.addCleanup(patcher.stop)


class ClientTests(Base):
    def test_signs_a_valid_read_only_jwt_and_reuses_the_token(self):
        client = gsc.Client()
        client.sitemaps()
        client.sitemaps()
        token_calls = [r for r in self.google.requests if r.full_url == gsc.TOKEN_URI]
        self.assertEqual(len(token_calls), 1)
        assertion = parse_qs(token_calls[0].data.decode())["assertion"][0]
        header, claims, signature = assertion.split(".")
        decode = lambda text: base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
        KEY.public_key().verify(decode(signature), f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
        claims = json.loads(decode(claims))
        self.assertEqual(claims["scope"], "https://www.googleapis.com/auth/webmasters.readonly")
        self.assertIn("/sites/sc-domain%3Aexample.com/sitemaps", self.google.requests[-1].full_url)
        self.assertEqual(self.google.requests[-1].get_header("Authorization"), "Bearer tok")

    def test_reads_every_page_of_rows(self):
        self.google.rows[("query",)] = [row([str(n)], 1, 1, 1) for n in range(5)]
        with mock.patch.object(gsc, "ROW_LIMIT", 2):
            self.assertEqual(len(list(gsc.Client().search_analytics(TODAY, TODAY, ["query"]))), 5)

    def test_errors_are_readable(self):
        self.google.fail = {"/sitemaps": 403}
        with self.assertRaisesMessage(gsc.SearchConsoleError, "HTTP 403: nope"):
            gsc.Client().sitemaps()

    def test_a_broken_key_file_never_shows_its_content(self):
        with open(self.key_path, "w") as handle:
            handle.write('{"client_email": "a", "private_key": "SECRET-TEXT"}')
        with self.assertRaises(gsc.SearchConsoleError) as caught:
            gsc.Client()
        self.assertNotIn("SECRET-TEXT", str(caught.exception))


class SyncTests(Base):
    def setUp(self):
        super().setUp()
        day = (TODAY - timedelta(days=3)).isoformat()
        self.google.rows = {
            ("date",): [row([day], 5, 100, 8.0)],
            ("date", "page"): [row([day, f"{SITE}/fa/shop/"], 5, 100, 8.0)],
            ("date", "query"): [row([day, "ست ورزشی"], 2, 40, 6.5)],
        }

    def test_running_twice_does_not_double_the_figures(self):
        for _ in range(2):
            self.assertEqual(sync.sync_performance(gsc.Client(), today=TODAY), 3)
        self.assertEqual((DailyTotal.objects.count(), PageDaily.objects.count(), QueryDaily.objects.count()), (1, 1, 1))

    def test_a_failure_keeps_the_stored_figures(self):
        sync.sync_performance(gsc.Client(), today=TODAY)
        self.google.fail = {"searchAnalytics": 500}
        record = sync.run(gsc.Client(), inspect=0)
        self.assertFalse(record.ok)
        self.assertIn("HTTP 500", record.message)
        self.assertEqual(DailyTotal.objects.count(), 1)
        self.assertEqual(SitemapStatus.objects.get().warnings, 2)       # the other part still ran

    def test_index_inspection_covers_the_sitemap_over_several_runs(self):
        for n in range(3):
            Product.objects.create(name=f"کت {n}", slug=f"کت-{n}", price=Decimal("1000"), is_active=True)
        total = len(sitemap_urls())
        IndexStatus.objects.create(url=f"{SITE}/fa/gone/", checked_at=timezone.now())
        self.assertEqual(sync.sync_index(gsc.Client(), 5), 5)
        self.assertEqual(sync.sync_index(gsc.Client(), total - 5), total - 5)
        self.assertEqual(IndexStatus.objects.count(), total)
        status = IndexStatus.objects.first()
        self.assertTrue(status.canonical_mismatch)
        self.assertEqual(status.coverage, "Crawled - currently not indexed")

    def test_quota_stops_the_inspection_at_once(self):
        self.google.fail = {"index:inspect": 429}
        with self.assertRaises(gsc.SearchConsoleError):
            sync.sync_index(gsc.Client(), 50)
        self.assertEqual(sum("index:inspect" in r.full_url for r in self.google.requests), 1)

    def test_command(self):
        out = io.StringIO()
        call_command("sync_search_console", "--check", stdout=out)
        self.assertIn("Connected", out.getvalue())
        self.assertFalse(SyncRun.objects.exists())
        call_command("sync_search_console", "--inspect", "0", stdout=out)
        self.assertTrue(SyncRun.objects.get().ok)
        self.google.fail = {gsc.TOKEN_URI: None}
        with self.assertRaisesMessage(CommandError, "unreachable"):
            call_command("sync_search_console", "--check")


@override_settings(SITE_URL=SITE)
class ReportTests(TestCase):
    def setUp(self):
        self.end = TODAY
        DailyTotal.objects.create(date=TODAY, clicks=10, impressions=100, position=5)
        DailyTotal.objects.create(date=TODAY - timedelta(days=1), clicks=0, impressions=300, position=9)
        DailyTotal.objects.create(date=TODAY - timedelta(days=7), clicks=5, impressions=50, position=3)

    def page(self, address, days_ago, impressions, position, clicks=1):
        PageDaily.objects.create(date=TODAY - timedelta(days=days_ago), page=address, clicks=clicks,
                                 impressions=impressions, position=position)

    def test_position_is_weighted_by_impressions(self):
        start, end, previous_start, previous_end = reports.period(7)
        self.assertEqual(reports.totals(start, end), {"clicks": 10, "impressions": 400, "ctr": 2.5, "position": 8.0})
        self.assertEqual(reports.totals(previous_start, previous_end)["clicks"], 5)

    def test_drops(self):
        self.page(f"{SITE}/fell/", 8, 50, 4)
        self.page(f"{SITE}/fell/", 1, 50, 9)
        self.page(f"{SITE}/rose/", 8, 50, 9)
        self.page(f"{SITE}/rose/", 1, 50, 4)
        self.page(f"{SITE}/rare/", 8, 2, 1)
        self.page(f"{SITE}/rare/", 1, 2, 40)
        self.assertEqual([(r["name"], r["change"]) for r in reports.drops(*reports.period(7))], [(f"{SITE}/fell/", 5.0)])

    def test_pages_without_impressions_match_encoded_persian_addresses(self):
        Product.objects.create(name="کت", slug="کت-زمستانی", price=Decimal("1000"), is_active=True)
        self.page(f"{SITE}/fa/product/{quote('کت-زمستانی')}/", 1, 3, 4)
        unseen, size = reports.without_impressions(TODAY - timedelta(days=6), TODAY)
        self.assertEqual(len(unseen), size - 1)
        self.assertNotIn(f"{SITE}/fa/product/{quote('کت-زمستانی')}/", unseen)


@override_settings(SITE_URL=SITE, GSC_SITE_URL="", GSC_CREDENTIALS_FILE="")
class PanelTests(TestCase):
    TABS = ("overview", "pages", "queries", "drops", "unseen", "index", "sitemaps")

    def setUp(self):
        self.admin = User.objects.create_superuser("boss", "b@example.com", "pw-123456789")

    def get_every_tab(self):
        for lang in ("fa", "en", "ar"):
            self.client.cookies["bk_panel_lang"] = lang
            for tab in self.TABS:
                for days in (7, 90):
                    response = self.client.get(f"/panel/seo-report/?tab={tab}&days={days}&sort=position&page=9")
                    self.assertEqual(response.status_code, 200, (lang, tab))
        return response

    def test_empty_and_filled_screens(self):
        self.client.force_login(self.admin)
        self.get_every_tab()
        self.client.cookies["bk_panel_lang"] = "en"
        self.assertContains(self.client.get("/panel/seo-report/"), "is not set up yet")
        for n in range(20):
            day = TODAY - timedelta(days=n)
            DailyTotal.objects.create(date=day, clicks=n, impressions=100 + n, position=5)
            PageDaily.objects.create(date=day, page=f"{SITE}/fa/shop/", clicks=1, impressions=20,
                                     position=9 if n < 7 else 3)
            QueryDaily.objects.create(date=day, query="<script>x</script>", clicks=1, impressions=9, position=4)
        IndexStatus.objects.create(url=f"{SITE}/fa/", verdict="FAIL", coverage="Server error (5xx)",
                                   checked_at=timezone.now())
        SitemapStatus.objects.create(path=f"{SITE}/sitemap.xml", errors=1, checked_at=timezone.now())
        SyncRun.objects.create(finished_at=timezone.now(), ok=False, message="performance: HTTP 500")
        self.get_every_tab()
        self.client.cookies["bk_panel_lang"] = "en"
        self.assertContains(self.client.get("/panel/seo-report/?tab=index"), "Server error (5xx)")
        self.assertContains(self.client.get("/panel/seo-report/?tab=drops&days=7"), "/fa/shop/")
        queries = self.client.get("/panel/seo-report/?tab=queries")
        self.assertNotContains(queries, "<script>x")
        self.assertContains(queries, "&lt;script&gt;x")

    def test_access(self):
        self.assertEqual(self.client.get("/panel/seo-report/").status_code, 302)
        staff = User.objects.create_user("staff", password="pw-123456789", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/panel/seo-report/").status_code, 403)
        staff.user_permissions.add(Permission.objects.get(codename="view_dailytotal"))
        self.assertEqual(self.client.get("/panel/seo-report/").status_code, 200)
