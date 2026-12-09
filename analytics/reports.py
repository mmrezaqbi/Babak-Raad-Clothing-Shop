"""Ready-made queries for the "آمار بازدید" screen of the panel."""
from collections import Counter
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone

from .models import PageView

RANGES = ((1, "امروز"), (7, "۷ روز"), (30, "۳۰ روز"), (90, "۹۰ روز"), (365, "یک سال"))
LANGUAGE_NAMES = {"fa": "فارسی", "en": "English", "ar": "العربية"}
DIRECT = "مستقیم / نامشخص"


def _totals(qs):
    return {"views": qs.count(), "visitors": qs.values("visitor").distinct().count()}


def _top(qs, field, limit=10, label=None):
    rows = qs.exclude(**{field: ""}).values(field).annotate(n=Count("id")).order_by("-n")[:limit]
    return [{"name": (label or {}).get(r[field], r[field]), "n": r["n"]} for r in rows]


def _share(rows, total):
    for r in rows:
        r["pct"] = round(r["n"] * 100 / total) if total else 0
    return rows


def build_report(days=30, today=None):
    """Statistics of the last `days` days (today included)."""
    today = today or timezone.localdate()
    start = today - timedelta(days=days - 1)
    qs = PageView.objects.filter(created_at__date__gte=start, created_at__date__lte=today)

    summary = {}
    for key, first in (("today", today), ("yesterday", today - timedelta(days=1)),
                       ("week", today - timedelta(days=6)), ("month", today - timedelta(days=29))):
        scope = PageView.objects.filter(created_at__date__gte=first)
        if key == "yesterday":
            scope = scope.filter(created_at__date__lte=first)
        summary[key] = _totals(scope)

    per_day = {r["d"]: r for r in qs.annotate(d=TruncDate("created_at")).values("d")
               .annotate(views=Count("id"), visitors=Count("visitor", distinct=True))}
    series = []
    for i in range(days):
        day = start + timedelta(days=i)
        row = per_day.get(day, {})
        series.append({"day": day, "views": row.get("views", 0), "visitors": row.get("visitors", 0)})
    peak = max([s["views"] for s in series] + [1])
    for s in series:
        s["h"] = round(s["views"] * 100 / peak)
        s["hv"] = round(s["visitors"] * 100 / peak)

    totals = _totals(qs)
    sources = Counter()
    for r in qs.values("utm_source", "referrer_host").annotate(n=Count("id")):
        sources[r["utm_source"] or r["referrer_host"] or DIRECT] += r["n"]
    sources = [{"name": k, "n": n} for k, n in sources.most_common(10)]

    hours = {r["h"]: r["n"] for r in qs.annotate(h=ExtractHour("created_at")).values("h").annotate(n=Count("id"))}
    hour_peak = max(list(hours.values()) + [1])
    by_hour = [{"hour": h, "n": hours.get(h, 0), "h": round(hours.get(h, 0) * 100 / hour_peak)} for h in range(24)]

    device_names = dict(PageView.Device.choices)
    return {
        "days": days, "start": start, "end": today, "summary": summary, "totals": totals,
        "per_visitor": round(totals["views"] / totals["visitors"], 1) if totals["visitors"] else 0,
        "series": series, "by_hour": by_hour,
        "pages": _share(_top(qs, "path", 10), totals["views"]),
        "sources": _share(sources, totals["views"]),
        "devices": _share(_top(qs, "device", 5, device_names), totals["views"]),
        "browsers": _share(_top(qs, "browser", 6), totals["views"]),
        "languages": _share(_top(qs, "language", 5, LANGUAGE_NAMES), totals["views"]),
    }
