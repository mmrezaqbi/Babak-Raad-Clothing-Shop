import hashlib
import re
from urllib.parse import urlparse

from django.conf import settings
from django.utils import translation

from .models import PageView

TABLET_RE = re.compile(r"ipad|tablet|playbook|silk|(android(?!.*mobile))", re.I)
MOBILE_RE = re.compile(r"mobi|iphone|ipod|android|blackberry|opera mini|iemobile", re.I)
BROWSERS = (("Edge", r"edg(e|a|ios)?/"), ("Opera", r"opr/|opera"), ("Samsung", r"samsungbrowser"),
            ("Firefox", r"firefox|fxios"), ("Chrome", r"chrome|crios"), ("Safari", r"safari"))
SKIP_PREFIXES = ("/panel/",)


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


def visitor_hash(session_key):
    return hashlib.sha256(f"{settings.SECRET_KEY}:{session_key}".encode()).hexdigest()[:16]


def record_pageview(request):
    """Store one page view (call after the response was produced with status 200)."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_staff:     # the shop's own team is not traffic
        return None
    if request.path.startswith(SKIP_PREFIXES):
        return None
    session = request.session
    if not session.session_key:
        session.create()
    ua = request.headers.get("User-Agent", "")
    ref_host = (urlparse(request.META.get("HTTP_REFERER", "")).hostname or "").lower()
    own = request.get_host().split(":")[0].lower()
    if ref_host == own or ref_host.endswith("." + own):
        ref_host = ""
    return PageView.objects.create(
        path=request.path[:300], language=(translation.get_language() or "")[:5],
        visitor=visitor_hash(session.session_key), device=detect_device(ua), browser=detect_browser(ua),
        referrer_host=ref_host[:150], utm_source=request.GET.get("utm_source", "").strip()[:100],
    )
