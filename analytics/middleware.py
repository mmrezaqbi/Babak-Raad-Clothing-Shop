import logging

from orders.middleware import AttributionMiddleware

from .tracking import record_pageview

log = logging.getLogger(__name__)


class PageViewMiddleware:
    """Counts human page views (same filters as the attribution middleware: GET + HTML, no bots,
    no static/admin/payment URLs). Must sit after SessionMiddleware and AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code == 200 and AttributionMiddleware._should_track(request):
            try:
                record_pageview(request)
            except Exception:     # statistics must never break a page
                log.exception("page view tracking failed")
        return response
