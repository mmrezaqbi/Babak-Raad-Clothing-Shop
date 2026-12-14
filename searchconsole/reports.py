"""The figures of the panel's SEO report, computed from the local tables."""
from datetime import timedelta

from django.db.models import F, FloatField, Max, Sum

from .addresses import key, sitemap_urls
from .models import DailyTotal, PageDaily, QueryDaily

PERIODS = (7, 28, 90)
DROP_POSITIONS = 2.0        # a page "dropped" when its average position got this much worse...
DROP_MIN_IMPRESSIONS = 10   # ...and it was seen often enough in both periods for that to mean something


def period(days):
    """(start, end, previous start, previous end), ending on the newest day Google has given; None without data."""
    end = DailyTotal.objects.aggregate(d=Max("date"))["d"]
    if end is None:
        return None
    start = end - timedelta(days=days - 1)
    return start, end, start - timedelta(days=days), start - timedelta(days=1)


def _sums():
    return {"c": Sum("clicks"), "i": Sum("impressions"),
            "w": Sum(F("position") * F("impressions"), output_field=FloatField())}


def _figures(row):
    clicks, impressions = row["c"] or 0, row["i"] or 0
    return {"clicks": clicks, "impressions": impressions,
            "ctr": round(clicks * 100 / impressions, 1) if impressions else 0,
            # the average position is weighted by how often each day was seen
            "position": round((row["w"] or 0) / impressions, 1) if impressions else 0}


def totals(start, end):
    return _figures(DailyTotal.objects.filter(date__range=(start, end)).aggregate(**_sums()))


def series(start, end):
    found = {r.date: r for r in DailyTotal.objects.filter(date__range=(start, end))}
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    top = max((r.impressions for r in found.values()), default=0) or 1
    top_clicks = max((r.clicks for r in found.values()), default=0) or 1
    return [{"day": d,
             "clicks": found[d].clicks if d in found else 0,
             "impressions": found[d].impressions if d in found else 0,
             "h": round(found[d].impressions * 100 / top) if d in found else 0,
             "hc": round(found[d].clicks * 100 / top_clicks) if d in found else 0} for d in days]


def _grouped(model, field, start, end):
    rows = model.objects.filter(date__range=(start, end)).values(field).annotate(**_sums()).order_by()
    return {row[field]: _figures(row) for row in rows}


def table(kind, start, end, sort="impressions"):
    """Rows of the pages / queries table. Position sorts best (smallest) first, the others biggest first."""
    model, field = (PageDaily, "page") if kind == "pages" else (QueryDaily, "query")
    rows = [{"name": name, **figures} for name, figures in _grouped(model, field, start, end).items()]
    rows.sort(key=lambda r: (r[sort] if sort == "position" else -r[sort], -r["impressions"], r["name"]))
    return rows


def drops(start, end, previous_start, previous_end):
    now = _grouped(PageDaily, "page", start, end)
    before = _grouped(PageDaily, "page", previous_start, previous_end)
    rows = []
    for page, old in before.items():
        new = now.get(page)
        if not new or min(old["impressions"], new["impressions"]) < DROP_MIN_IMPRESSIONS:
            continue
        change = round(new["position"] - old["position"], 1)
        if change >= DROP_POSITIONS:
            rows.append({"name": page, "old": old["position"], "new": new["position"], "change": change,
                         "old_clicks": old["clicks"], "clicks": new["clicks"]})
    rows.sort(key=lambda r: (-r["old_clicks"], -r["change"], r["name"]))
    return rows


def without_impressions(start, end):
    """(addresses of the sitemap that were never shown in the period, size of the sitemap)."""
    seen = {key(page) for page in
            PageDaily.objects.filter(date__range=(start, end), impressions__gt=0).values_list("page", flat=True).distinct()}
    urls = sitemap_urls()
    return [url for url in urls if key(url) not in seen], len(urls)
