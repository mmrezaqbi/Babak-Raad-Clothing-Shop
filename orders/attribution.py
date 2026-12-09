"""
Traffic-source attribution.

On every human page view we look at: utm_* parameters, ad click ids (gclid, fbclid...)
and the HTTP Referer. The first visit is remembered as the FIRST touch; every later visit
that carries a marketing signal replaces the LAST touch (plain "direct" visits never
overwrite it). When the order is placed, both touches are copied onto the order.
"""
import fnmatch
import logging
from datetime import datetime
from urllib.parse import urlparse

from django.utils import timezone

from .models import Channel, SourceRule, TrafficSource

log = logging.getLogger(__name__)

SESSION_FIRST = "attr_first"
SESSION_LAST = "attr_last"

UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")
CLICK_IDS = ("gclid", "wbraid", "gbraid", "msclkid", "ttclid", "yclid", "fbclid", "igshid")
PAID_CLICK_IDS = {"gclid", "wbraid", "gbraid", "msclkid", "ttclid", "yclid"}
PAID_MEDIUMS = {"cpc", "ppc", "paid", "paidsocial", "paid_social", "paid-social", "display", "cpm", "ads"}
BOT_MARKERS = ("bot", "crawl", "spider", "slurp", "preview", "facebookexternalhit", "headless")


def _clean(value, limit=150):
    return (value or "").strip()[:limit]


def build_touch(request):
    """Describe this request as a touch dict, or return a 'direct' touch if it has no signal."""
    params = request.GET
    utm = {k: _clean(params.get(k)) for k in UTM_KEYS}

    click_type, click_id = "", ""
    for name in CLICK_IDS:
        if params.get(name):
            click_type, click_id = name, _clean(params.get(name), 200)
            break

    referrer = request.META.get("HTTP_REFERER", "")
    ref_host = (urlparse(referrer).hostname or "").lower() if referrer else ""
    own_host = request.get_host().split(":")[0].lower()
    if ref_host and (ref_host == own_host or ref_host.endswith("." + own_host)):
        ref_host = ""  # navigation inside our own site is not a marketing signal

    has_signal = bool(utm["utm_source"] or utm["utm_medium"] or utm["utm_campaign"] or click_type or ref_host)
    touch = {
        "source": "direct", "channel": Channel.DIRECT.value, "source_raw": "",
        "medium": utm["utm_medium"], "campaign": utm["utm_campaign"],
        "term": utm["utm_term"], "content": utm["utm_content"],
        "referrer_host": ref_host[:150], "landing_page": request.get_full_path()[:300],
        "click_id_type": click_type, "click_id": click_id,
        "ts": timezone.now().isoformat(), "signal": has_signal,
    }
    if has_signal:
        key, channel, raw = resolve(utm["utm_source"], ref_host, click_type, utm["utm_medium"])
        touch.update(source=key, channel=channel, source_raw=raw)
    return touch


def resolve(utm_source, ref_host, click_type, medium=""):
    """Map raw signals to (source_key, channel, raw_value) using the admin-managed rules."""
    rules = list(SourceRule.objects.filter(source__is_active=True).select_related("source"))
    by_type = {t: [r for r in rules if r.match_type == t] for t in SourceRule.MatchType.values}

    found = None
    u, host = (utm_source or "").lower(), (ref_host or "").lower()
    if u:
        found = next((r.source for r in by_type["utm_source"] if r.pattern.lower() == u), None)
    if not found and host:
        found = next((r.source for r in by_type["referrer_host"]
                      if fnmatch.fnmatchcase(host, r.pattern.lower())), None)
    if not found and click_type:
        found = next((r.source for r in by_type["click_id"] if r.pattern.lower() == click_type), None)

    raw = utm_source or host or click_type
    if found:
        key, channel = found.key, found.channel
    else:
        key = "other"
        channel = (Channel.REFERRAL if host and not u else Channel.OTHER).value

    medium = (medium or "").lower()
    if click_type in PAID_CLICK_IDS or medium in PAID_MEDIUMS:
        channel = Channel.PAID.value
    elif medium in {"email", "e-mail", "newsletter"}:
        channel = Channel.EMAIL.value
    return key, channel, raw[:150]


# ---------------------------------------------------------------------------
# Session storage + order snapshot
# ---------------------------------------------------------------------------

def record_visit(request):
    touch = build_touch(request)
    session = request.session
    if SESSION_FIRST not in session:
        session[SESSION_FIRST] = touch
    if touch["signal"]:
        session[SESSION_LAST] = touch


def _direct_touch():
    return {"source": "direct", "channel": Channel.DIRECT.value, "source_raw": "", "medium": "", "campaign": "",
            "term": "", "content": "", "referrer_host": "", "landing_page": "", "click_id_type": "",
            "click_id": "", "ts": None, "signal": False}


def attribution_for_order(session):
    """Return the Order field values describing where this customer came from."""
    first = session.get(SESSION_FIRST) or _direct_touch()
    last = session.get(SESSION_LAST) or first

    sources = {s.key: s for s in TrafficSource.objects.filter(key__in={first["source"], last["source"], "other"})}

    def pick(key):
        return sources.get(key) or sources.get("other")

    first_ts = None
    if first.get("ts"):
        first_ts = datetime.fromisoformat(first["ts"])
    return {
        "source": pick(last["source"]), "channel": last["channel"], "source_raw": last["source_raw"],
        "medium": last["medium"], "campaign": last["campaign"], "term": last["term"],
        "content": last["content"], "referrer_host": last["referrer_host"],
        "landing_page": last["landing_page"], "click_id_type": last["click_id_type"],
        "click_id": last["click_id"],
        "first_source": pick(first["source"]), "first_channel": first["channel"],
        "first_campaign": first["campaign"], "first_landing_page": first["landing_page"],
        "first_touch_at": first_ts,
    }
