import re
from datetime import timedelta
from urllib.parse import urlsplit

from django.db.models import F
from django.http import HttpResponsePermanentRedirect, HttpResponseRedirect
from django.utils import timezone

from .models import PRIVATE, NotFound, Redirect, rules_for
from .paths import LoopError, clean_query, follow, split_lang

# Robots probing for other software: not worth a line in the report.
NOISE = re.compile(r"\.(php\d?|aspx?|env|map|js|css|png|jpe?g|gif|webp|svg|ico|txt|xml|bak|sql|zip)$|/\.|wp-", re.I)
# Lists where an unknown ?category= still answers 200, so a renamed category must be caught here.
CATEGORY_LISTS = ("/shop/", "/articles/")
MAX_NOT_FOUND = 2000


class RedirectMiddleware:
    """
    Applies the rules of the panel to pages that do not exist (and to old ?category= addresses), and records the
    404s. Must be listed after LocaleMiddleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method not in ("GET", "HEAD"):
            return response
        lang, path = split_lang(request.path_info)
        if path.startswith(PRIVATE):
            return response
        query = clean_query(request.META.get("QUERY_STRING", ""))
        missing = response.status_code == 404
        old_category = (response.status_code == 200 and path in CATEGORY_LISTS and "category=" in query
                        and request.headers.get("x-requested-with") != "XMLHttpRequest")
        if not (missing or old_category):
            return response
        try:
            found = follow(lang, path, query, rules_for, with_bare_path=missing)
        except LoopError:
            found = None
        if found:
            target, status, pk = found
            Redirect.objects.filter(pk=pk).update(hits=F("hits") + 1)
            raw = request.META.get("QUERY_STRING", "")
            if raw and not query and "?" not in target:     # keep the ?utm_... of an advertisement
                target += "?" + raw
            cls = HttpResponsePermanentRedirect if status == 301 else HttpResponseRedirect
            return cls(target)
        if missing and lang and request.method == "GET" and not NOISE.search(path):
            self.record(request)
        return response

    @staticmethod
    def record(request):
        path = request.path_info
        if len(path) > 500:
            return
        ref = urlsplit(request.META.get("HTTP_REFERER", ""))
        referrer = f"{ref.netloc}{ref.path}"[:500]          # without its query string
        now = timezone.now()
        if NotFound.objects.filter(path=path).update(hits=F("hits") + 1, referrer=referrer, last_seen=now):
            return
        if NotFound.objects.count() >= MAX_NOT_FOUND:       # a robot must not fill the database
            NotFound.objects.filter(hits=1, last_seen__lt=now - timedelta(days=7)).delete()
            if NotFound.objects.count() >= MAX_NOT_FOUND:
                return
        NotFound.objects.get_or_create(path=path, defaults={"referrer": referrer})
