"""
Custom admin site: same registrations as django.contrib.admin, but with a dashboard
(stats, 14-day orders chart, latest orders) and translated chrome.
"""
from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from shop.currency import BASE_CURRENCY, CURRENCIES


class BabakAdminSite(admin.AdminSite):
    site_header = _("Babak Raad Admin")
    site_title = _("Babak Raad Admin")
    index_title = _("Dashboard")
    index_template = "admin/bk_dashboard.html"

    def _dashboard(self, can_orders):
        from orders.models import Order
        from shop.models import Product

        User = get_user_model()
        today = timezone.localdate()
        start = today - timedelta(days=13)

        live = Order.objects.exclude(status__in=Order.EXCLUDED_FROM_REVENUE)
        paid = live.filter(payment_status=Order.PaymentStatus.PAID)

        # Revenue is never summed across currencies: one tile per currency.
        revenue = [
            {"code": r["currency"], "total": r["t"], "fmt": f'{CURRENCIES.get(r["currency"], ("", 0))[1]}g'}
            for r in paid.values("currency").annotate(t=Sum("total")).order_by("currency")
        ]
        revenue.sort(key=lambda r: r["code"] != BASE_CURRENCY)

        per_day = {
            r["d"]: r["n"]
            for r in Order.objects.filter(created_at__date__gte=start)
            .annotate(d=TruncDate("created_at")).values("d").annotate(n=Count("id"))
        }
        series = [{"day": start + timedelta(days=i), "n": per_day.get(start + timedelta(days=i), 0)}
                  for i in range(14)]
        peak = max([s["n"] for s in series] + [1])
        for s in series:
            s["pct"] = round(s["n"] * 100 / peak)

        data = {
            "can_orders": can_orders,
            "stats": {
                "orders": Order.objects.count(),
                "pending": Order.objects.filter(status=Order.Status.PENDING).count(),
                "products": Product.objects.filter(is_active=True).count(),
                "customers": User.objects.filter(is_staff=False).count(),
            },
            "revenue": revenue,
            "series": series,
            "series_total": sum(s["n"] for s in series),
            "latest_orders": Order.objects.select_related("user").order_by("-created_at")[:6],
        }
        if not can_orders:      # revenue and customer names are not for every staff member
            data.update(revenue=[], series=[], series_total=0, latest_orders=[])
            data["stats"].update(orders=None, pending=None, customers=None)
        return data

    def index(self, request, extra_context=None):
        context = dict(extra_context or {})
        can_orders = request.user.has_perm("orders.view_order") or request.user.has_perm("orders.change_order")
        context.update(self._dashboard(can_orders))
        return super().index(request, context)
