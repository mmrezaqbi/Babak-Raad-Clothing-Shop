import logging
from urllib.parse import urlsplit

from django.http import HttpResponse, HttpResponseNotAllowed

from .tracking import record_pageview

log = logging.getLogger(__name__)

HIT_PATH = "/analytics/hit/"       # also written in static/js/visit.js


class PageViewMiddleware:
    """
    Counts page views reported by static/js/visit.js. Counting in the browser (not when the page is served) leaves
    out crawlers, scripts, uptime monitors and link previews, which do not run JavaScript or keep cookies.
    Must sit after SessionMiddleware and AuthenticationMiddleware. It answers HIT_PATH itself.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != HIT_PATH:
            return self.get_response(request)
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.get_host():     # other sites cannot add views
            return HttpResponse(status=403)
        try:
            record_pageview(request)
        except Exception:     # statistics must never cause an error
            log.exception("page view tracking failed")
        return HttpResponse(status=204)
