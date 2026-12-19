"""
Virtual try-on endpoints of the product page (both answer JSON for static/js/tryon.js):
  POST /<lang>/tryon/product/<slug>/start/   photo + garment type -> request_id
  GET  /<lang>/tryon/status/<request_id>/    state: processing | done (result_url) | error

The customer's photo is checked and re-encoded in memory and sent straight to tryonlive.ir; nothing is saved here.
Only the request ids started in the visitor's own session can be asked for, so nobody can look at another
customer's result by counting ids.
"""
import logging
import uuid
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from accounts.throttle import client_ip
from shop.models import Product

from . import client, images

log = logging.getLogger(__name__)

SESSION_KEY = "tryon_requests"
KEEP_IN_SESSION = 10
GARMENT_TYPES = ("upper", "lower", "full")
LOW_CREDIT = 20
# API errors that the shop owner has to fix (token, account, credit): logged as errors
OWNER_PROBLEMS = {"missing_token", "invalid_token", "token_expired", "shop_inactive", "account_unverified",
                  "insufficient_credit"}


def _json(payload, status=200):
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _fail(message, status=400):
    return _json({"ok": False, "error": message}, status)


def _within_limit(key, limit, seconds):
    if limit <= 0:                                   # 0 = no limit
        return True
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key) <= limit
    except ValueError:                               # the key expired between add() and incr()
        cache.set(key, 1, seconds)
        return True


def _allowed(request):
    """Per visitor (account, or address for guests) per hour, and a daily cap for the whole shop: every try-on costs credit."""
    who = f"u{request.user.pk}" if request.user.is_authenticated else f"ip{client_ip(request) or 'unknown'}"
    day = timezone.now().strftime("%Y%m%d")
    return (_within_limit(f"tryon:hour:{who}", settings.TRYON_LIMIT_PER_HOUR, 3600)
            and _within_limit(f"tryon:day:{day}", settings.TRYON_DAILY_CAP, 86400))


IMAGE_MESSAGES = {
    "unreadable": lambda: _("This file is not a usable photo. Please upload a JPG, PNG or WebP image."),
    "format": lambda: _("This file is not a usable photo. Please upload a JPG, PNG or WebP image."),
    "too_big": lambda: _("This photo is too big. Please choose one under 15 MB."),
    "too_small": lambda: _("This photo is too small. Please use a larger photo (at least 300 pixels on each side)."),
}


@require_POST
def start(request, slug):
    if not client.configured():
        return _fail(_("Virtual try-on is temporarily unavailable. Please try again later."), 503)
    if settings.TRYON_LOGIN_REQUIRED and not request.user.is_authenticated:
        return _fail(_("Please log in to use the virtual try-on."), 401)

    product = get_object_or_404(Product.objects.filter(is_active=True).prefetch_related("gallery"), slug=slug)

    uploaded = request.FILES.get("photo")
    if not uploaded:
        return _fail(_("Please choose a photo."))
    if not request.POST.get("consent"):
        return _fail(_("Please confirm that you agree to send your photo."))
    garment_type = request.POST.get("garment_type", "")
    if garment_type not in GARMENT_TYPES:
        return _fail(_("Please choose what you are trying on."))

    try:
        person = images.person_photo(uploaded)
    except images.ImageProblem as problem:
        return _fail(IMAGE_MESSAGES[problem.code]())
    garments = images.garment_photos(product)
    if not garments:
        return _fail(_("This product cannot be tried on."))

    if not _allowed(request):
        return _fail(_("Too many try-on requests. Please try again later."), 429)

    try:
        result = client.create_request(
            person, garments, garment_type=garment_type, description=product.localized_fabric or "",
            product_id=product.pk, product_name=product.localized_name,
            external_id=f"{product.pk}-{uuid.uuid4().hex[:12]}",
        )
    except client.TryOnError as error:
        log.log(logging.ERROR if error.code in OWNER_PROBLEMS else logging.WARNING,
                "tryon: API error %s (HTTP %s): %s", error.code, error.status, error.message)
        if error.code == "validation_error":
            return _fail(_("The service could not use this photo. Please try a clearer photo of one person."), 422)
        return _fail(_("Virtual try-on is temporarily unavailable. Please try again later."), 503)
    try:
        request_id = int(result["request_id"])
    except (KeyError, TypeError, ValueError):
        log.error("tryon: unexpected answer of the API: %r", result)
        return _fail(_("Virtual try-on is temporarily unavailable. Please try again later."), 503)

    remaining = result.get("credit_remaining")
    if isinstance(remaining, int) and remaining < LOW_CREDIT:
        log.warning("tryon: only %s credits left at tryonlive.ir - top up soon", remaining)

    request.session[SESSION_KEY] = (request.session.get(SESSION_KEY, []) + [request_id])[-KEEP_IN_SESSION:]
    return _json({"ok": True, "request_id": request_id})


def _public_state(raw):
    status = str(raw.get("status", "")).lower()
    if status == "done":
        url = raw.get("result_url") or ""
        if urlsplit(url).scheme in ("http", "https"):
            return {"ok": True, "state": "done", "result_url": url}
        return {"ok": True, "state": "error", "error": _("The try-on could not be completed. Please try again with another photo.")}
    if status == "error":
        log.warning("tryon: request failed at the service: %s", raw.get("error"))
        return {"ok": True, "state": "error", "error": _("The try-on could not be completed. Please try again with another photo.")}
    return {"ok": True, "state": "processing"}


@require_GET
def status(request, request_id):
    if request_id not in request.session.get(SESSION_KEY, []):
        return _fail(_("The try-on could not be completed. Please try again with another photo."), 404)
    key = f"tryon:status:{request_id}"
    state = cache.get(key)                           # several tabs / quick polls share one call to the API
    if state is None:
        try:
            state = _public_state(client.get_request(request_id))
        except client.TryOnError as error:
            log.log(logging.WARNING if error.transient else logging.ERROR, "tryon: status %s failed: %s", request_id, error)
            if error.transient:
                return _json({"ok": True, "state": "processing"})       # the page keeps asking
            return _fail(_("Virtual try-on is temporarily unavailable. Please try again later."), 503)
        cache.set(key, state, 3)
    return _json(state)
