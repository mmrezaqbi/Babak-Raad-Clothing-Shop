from django.shortcuts import render
from django.utils import translation

from .models import SiteSettings
from .panel_i18n import LANGUAGE_COOKIE, PANEL_LANGUAGES

SKIP = ("/panel/", "/admin/", "/static/", "/media/", "/payments/callback/", "/api/fibonacci/")


class PanelLanguageMiddleware:
    """/panel/ has its own language (Persian unless the admin picks another). Place after LocaleMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/panel/"):
            lang = request.COOKIES.get(LANGUAGE_COOKIE)
            lang = lang if lang in PANEL_LANGUAGES else "fa"
            translation.activate(lang)
            request.LANGUAGE_CODE = lang
        return self.get_response(request)


class MaintenanceMiddleware:
    """Show a 503 page to visitors while SiteSettings.maintenance_mode is on (staff still see the site)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if not request.path.startswith(SKIP) and not (user and user.is_authenticated and user.is_staff):
            if SiteSettings.cached().maintenance_mode:
                return render(request, "dashboard/maintenance.html", status=503)
        return self.get_response(request)
