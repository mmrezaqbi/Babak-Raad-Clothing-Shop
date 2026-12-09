import logging

from .attribution import BOT_MARKERS, record_visit

log = logging.getLogger(__name__)

SKIP_PREFIXES = ("/admin/", "/payments/", "/static/", "/media/", "/favicon", "/robots.txt", "/sitemap")


class AttributionMiddleware:
    """Remembers where each visitor came from (must sit after SessionMiddleware)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._should_track(request):
            try:
                record_visit(request)
            except Exception:  # tracking must never break a page
                log.exception("attribution tracking failed")
        return self.get_response(request)

    @staticmethod
    def _should_track(request):
        if request.method != "GET" or request.path.startswith(SKIP_PREFIXES):
            return False
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return False
        if "text/html" not in request.headers.get("Accept", ""):
            return False
        if request.path.endswith("/confirmation/"):     # customers returning from the bank are not new referrals
            return False
        ua = request.headers.get("User-Agent", "").lower()
        return not any(marker in ua for marker in BOT_MARKERS)
