"""The "SEO report" screen of the panel. Read-only."""
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.utils.encoding import uri_to_iri

from dashboard.panel_i18n import t
from dashboard.views import page, panel_lang, panel_required
from localdates.calendars import format_date

from . import reports
from .client import is_configured
from .models import IndexStatus, SitemapStatus, SyncRun

TABS = (("overview", "نمای کلی"), ("pages", "صفحه‌ها"), ("queries", "کلمات کلیدی"), ("drops", "افت رتبه"),
        ("unseen", "بدون نمایش"), ("index", "خطاهای ایندکس"), ("sitemaps", "نقشهٔ سایت"))
SORTS = (("impressions", "نمایش"), ("clicks", "کلیک"), ("ctr", "نرخ کلیک"), ("position", "رتبه"))
PER_PAGE = 50


def _paged(request, rows):
    pg = Paginator(rows, PER_PAGE).get_page(request.GET.get("page"))
    return {"pg": pg, "rows": pg.object_list}


def _change(new, old):
    """Percent change against the previous period; None when there is nothing to compare with."""
    if not old:
        return None
    # the left-to-right mark keeps the sign in front of the number inside Persian / Arabic text
    return f"\u200e{round((new - old) * 100 / old):+d}"


@panel_required
def report(request):
    if not request.user.has_perm("searchconsole.view_dailytotal"):
        raise PermissionDenied
    tab = request.GET.get("tab")
    tab = tab if tab in dict(TABS) else "overview"
    try:
        days = int(request.GET.get("days", 28))
    except ValueError:
        days = 28
    days = days if days in reports.PERIODS else 28
    lang = panel_lang()
    span = reports.period(days)
    ctx = {
        "tab": tab, "days": days, "tabs": [(k, t(v)) for k, v in TABS], "periods": reports.PERIODS,
        "configured": is_configured(), "last_sync": SyncRun.objects.filter(finished_at__isnull=False).first(),
        "has_data": span is not None,
    }
    if span:
        start, end, previous_start, previous_end = span
        ctx["start_text"] = format_date(start, "j F Y", lang)
        ctx["end_text"] = format_date(end, "j F Y", lang)

    if tab == "index":
        rows = IndexStatus.objects.all()
        problems = rows.exclude(verdict="PASS").order_by("verdict", "coverage", "url")
        ctx.update(_paged(request, problems), checked=rows.count(),
                   indexed=rows.filter(verdict="PASS").count(),
                   mismatches=[r for r in rows if r.canonical_mismatch][:PER_PAGE])
    elif tab == "sitemaps":
        ctx["rows"] = SitemapStatus.objects.order_by("path")
        ctx["own_sitemap"] = f"{settings.SITE_URL}/sitemap.xml"
    elif span and tab == "overview":
        now, before = reports.totals(start, end), reports.totals(previous_start, previous_end)
        series = reports.series(start, end)
        for row in series:
            row["label"] = format_date(row["day"], "j F", lang)
            row["short"] = format_date(row["day"], "j", lang)
        ctx.update(totals=now, series=series, label_every={7: 1, 28: 4, 90: 10}[days],
                   clicks_change=_change(now["clicks"], before["clicks"]),
                   impressions_change=_change(now["impressions"], before["impressions"]),
                   previous=before)
    elif span and tab in ("pages", "queries"):
        sort = request.GET.get("sort")
        sort = sort if sort in dict(SORTS) else "impressions"
        ctx.update(_paged(request, reports.table(tab, start, end, sort)), sort=sort,
                   sorts=[(k, t(v)) for k, v in SORTS])
    elif span and tab == "drops":
        ctx.update(_paged(request, reports.drops(*span)), min_impressions=reports.DROP_MIN_IMPRESSIONS,
                   positions=int(reports.DROP_POSITIONS))
    elif span and tab == "unseen":
        unseen, size = reports.without_impressions(start, end)
        ctx.update(_paged(request, unseen), sitemap_size=size,
                   # nothing matches at all: SITE_URL and the Search Console property are probably not the same site
                   mismatch=bool(size) and len(unseen) == size)
    if ctx.get("pg"):
        readable = []
        for row in ctx["rows"]:
            if isinstance(row, str):
                readable.append({"url": row, "text": uri_to_iri(row)})
            else:
                if isinstance(row, dict):
                    row["text"] = uri_to_iri(row["name"])
                else:
                    row.text = uri_to_iri(row.url)
                readable.append(row)
        ctx["rows"] = readable
    return page(request, "searchconsole/report.html", **ctx)
