"""Copies Search Console into the local tables. Each part is independent: one failing does not stop the others."""
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .addresses import sitemap_urls
from .client import SearchConsoleError
from .models import DailyTotal, IndexStatus, PageDaily, QueryDaily, SitemapStatus, SyncRun

FIRST_DAYS = 180          # enough to compare two periods of 90 days
REFRESH_DAYS = 10         # Google finishes the figures of a day a few days later
KEEP_DAYS = 490           # Search Console itself keeps 16 months

REPORTS = ((DailyTotal, ("date",)), (PageDaily, ("date", "page")), (QueryDaily, ("date", "query")))


def sync_performance(client, days=None, today=None):
    today = today or date.today()
    if days is None:
        latest = DailyTotal.objects.aggregate(d=Max("date"))["d"]
        days = FIRST_DAYS if latest is None else max(REFRESH_DAYS, (today - latest).days + REFRESH_DAYS)
    start = today - timedelta(days=min(days, KEEP_DAYS))
    total = 0
    # download everything first: a failure half way must not leave a hole in the stored figures
    fetched = []
    for model, dimensions in REPORTS:
        objects = []
        for row in client.search_analytics(start, today, dimensions):
            values = dict(zip(dimensions, row["keys"]))
            values["date"] = date.fromisoformat(values["date"])
            objects.append(model(clicks=int(row.get("clicks", 0)), impressions=int(row.get("impressions", 0)),
                                 position=float(row.get("position", 0)), **values))
        fetched.append((model, objects))
    with transaction.atomic():
        for model, objects in fetched:
            model.objects.filter(date__gte=start).delete()
            model.objects.filter(date__lt=today - timedelta(days=KEEP_DAYS)).delete()
            model.objects.bulk_create(objects, batch_size=2000)
            total += len(objects)
    return total


def sync_sitemaps(client):
    now = timezone.now()
    rows = []
    for item in client.sitemaps():
        rows.append(SitemapStatus(
            path=item["path"], checked_at=now,
            last_submitted=parse_datetime(item.get("lastSubmitted") or ""),
            last_downloaded=parse_datetime(item.get("lastDownloaded") or ""),
            is_pending=bool(item.get("isPending")),
            errors=int(item.get("errors") or 0), warnings=int(item.get("warnings") or 0),
            urls=sum(int(c.get("submitted") or 0) for c in item.get("contents", [])),
        ))
    with transaction.atomic():
        SitemapStatus.objects.all().delete()
        SitemapStatus.objects.bulk_create(rows)
    return len(rows)


def sync_index(client, limit):
    """
    Inspects up to `limit` sitemap addresses: never checked ones first, then the oldest answers (Google allows
    2000 a day per property, so a big catalogue is covered over several runs).
    """
    urls = sitemap_urls()
    IndexStatus.objects.exclude(url__in=urls).delete()       # no longer in the sitemap
    checked = dict(IndexStatus.objects.values_list("url", "checked_at"))
    queue = sorted(urls, key=lambda u: (u in checked, checked.get(u) or timezone.now()))[:limit]
    done, failed, last_error = 0, 0, None
    for url in queue:
        try:
            result = client.inspect(url)
        except SearchConsoleError as exc:
            last_error, failed = exc, failed + 1
            # quota used up, no access, or nothing answers: the next addresses would fail the same way
            if exc.status in (401, 403, 429, None) or failed >= 5:
                break
            continue
        IndexStatus.objects.update_or_create(url=url, defaults={
            "verdict": result.get("verdict", ""), "coverage": result.get("coverageState", "")[:250],
            "robots_state": result.get("robotsTxtState", ""), "indexing_state": result.get("indexingState", ""),
            "fetch_state": result.get("pageFetchState", ""),
            "google_canonical": result.get("googleCanonical", ""), "user_canonical": result.get("userCanonical", ""),
            "last_crawl": parse_datetime(result.get("lastCrawlTime") or ""), "checked_at": timezone.now(),
        })
        done += 1
    if last_error:
        raise SearchConsoleError(f"{done} addresses inspected, then: {last_error}", last_error.status)
    return done


def run(client, days=None, inspect=200):
    record = SyncRun.objects.create()
    parts = [("performance", lambda: sync_performance(client, days)), ("sitemaps", lambda: sync_sitemaps(client))]
    if inspect:
        parts.append(("index", lambda: sync_index(client, inspect)))
    lines, ok = [], True
    for name, job in parts:
        try:
            lines.append(f"{name}: {job()}")
        except SearchConsoleError as exc:
            ok = False
            lines.append(f"{name}: {exc}")
    record.ok, record.message, record.finished_at = ok, "\n".join(lines), timezone.now()
    record.save()
    SyncRun.objects.exclude(pk__in=list(SyncRun.objects.values_list("pk", flat=True)[:50])).delete()
    return record
