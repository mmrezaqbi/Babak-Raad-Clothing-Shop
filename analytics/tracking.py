import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import unquote, urlparse

from django.conf import settings
from django.urls import Resolver404, resolve
from django.utils import timezone, translation

from orders.attribution import BOT_MARKERS

from .models import PageView

TABLET_RE = re.compile(r"ipad|tablet|playbook|silk|(android(?!.*mobile))", re.I)
MOBILE_RE = re.compile(r"mobi|iphone|ipod|android|blackberry|opera mini|iemobile", re.I)
BROWSERS = (("Edge", r"edg(e|a|ios)?/"), ("Opera", r"opr/|opera"), ("Samsung", r"samsungbrowser"),
            ("Firefox", r"firefox|fxios"), ("Chrome", r"chrome|crios"), ("Safari", r"safari"))
SKIP_PREFIXES = ("/panel/", "/admin/", "/payments/")
# clients that are not people, on top of the list used for traffic sources
OTHER_BOTS = ("lighthouse", "pagespeed", "pingdom", "uptime", "monitor", "curl/", "wget/", "python", "scrapy",
              "phantomjs", "selenium", "puppeteer", "playwright")
# the same visitor opening the same page again within this time (reload, back button) is one view
REPEAT_WINDOW = timedelta(minutes=30)


def detect_device(ua):
    if TABLET_RE.search(ua):
        return PageView.Device.TABLET
    if MOBILE_RE.search(ua):
        return PageView.Device.MOBILE
    return PageView.Device.DESKTOP


def detect_browser(ua):
    for name, pattern in BROWSERS:
        if re.search(pattern, ua, re.I):
            return name
    return "سایر"


def visitor_hash(visitor_id):
    return hashlib.sha256(f"{settings.SECRET_KEY}:{visitor_id}".encode()).hexdigest()[:16]


def is_bot(ua):
    ua = ua.lower()
    return not ua.startswith(("mozilla/", "opera/")) or any(m in ua for m in BOT_MARKERS + OTHER_BOTS)


def record_pageview(request):
    """
    Store one page view sent by the browser (POST fields: path, referrer, utm_source).
    Returns None when it must not be counted.
    """
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_staff:     # the shop's own team is not traffic
        return None
    ua = request.headers.get("User-Agent", "")
    if is_bot(ua):
        return None
    path = unquote(request.POST.get("path", ""))       # the browser sends Persian addresses encoded
    if not path.startswith("/") or path.startswith(SKIP_PREFIXES):
        return None
    language = translation.get_language_from_path(path) or settings.LANGUAGE_CODE
    try:
        with translation.override(language):           # /en/... only resolves while English is active
            resolve(path)                              # only addresses of this site
    except Resolver404:
        return None
    session = request.session
    visitor_id = session.get("visitor_id")             # loading the session also checks the cookie is real
    if not session.session_key:                        # no cookie sent back: not a normal browser
        return None
    if not visitor_id:                                 # stays the same when logging in changes the session key
        visitor_id = session["visitor_id"] = secrets.token_hex(16)
    visitor = visitor_hash(visitor_id)
    path = path[:300]
    if PageView.objects.filter(visitor=visitor, path=path,
                               created_at__gte=timezone.now() - REPEAT_WINDOW).exists():
        return None
    ref_host = (urlparse(request.POST.get("referrer", "")).hostname or "").lower()
    own = request.get_host().split(":")[0].lower()
    if ref_host == own or ref_host.endswith("." + own):
        ref_host = ""
    return PageView.objects.create(
        path=path, language=language[:5], visitor=visitor, device=detect_device(ua), browser=detect_browser(ua),
        referrer_host=ref_host[:150], utm_source=request.POST.get("utm_source", "").strip()[:100],
    )
