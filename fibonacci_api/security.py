"""احراز هویت درخواست‌های انبار با امضای HMAC-SHA256.

امضا روی «متد، مسیر، زمان، nonce و هش بدنه» ساخته می‌شود؛ کلید مشترک هرگز روی شبکه ارسال نمی‌شود.
همین تابع sign باید دقیقاً با application/shop_client.py در پروژه‌ی Fibonacci یکی باشد.
"""
import hashlib
import hmac
import logging
import re
import time
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .models import SyncNonce

log = logging.getLogger(__name__)

MIN_SECRET_LENGTH = 32
MAX_CLOCK_SKEW = 300              # ثانیه
MAX_BODY = 1024 * 1024            # ۱ مگابایت
MAX_REQUESTS_PER_MINUTE = 300
_NONCE_RE = re.compile(r"[0-9a-f]{32}")
_TIMESTAMP_RE = re.compile(r"[0-9]{1,12}")


def sign(secret, method, path, timestamp, nonce, body):
    message = "\n".join([method.upper(), path, str(timestamp), nonce, hashlib.sha256(body).hexdigest()])
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def error(status, code, message):
    response = JsonResponse({"ok": False, "error": code, "message": message}, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _check(request):
    """None یعنی درخواست معتبر است؛ وگرنه پاسخ خطا."""
    secret = getattr(settings, "FIBONACCI_API_SECRET", "")
    if len(secret) < MIN_SECRET_LENGTH:
        return error(404, "disabled", "اتصال انبار روی سایت فعال نیست (FIBONACCI_API_SECRET تنظیم نشده یا کوتاه است).")
    if not settings.DEBUG and not request.is_secure():
        return error(403, "https_required", "فقط درخواست HTTPS پذیرفته می‌شود.")
    allowed = getattr(settings, "FIBONACCI_API_ALLOWED_IPS", [])
    if allowed and request.META.get("REMOTE_ADDR") not in allowed:
        return error(403, "ip_not_allowed", "این IP مجاز نیست.")

    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return error(400, "bad_request", "Content-Length نامعتبر است.")
    if length > MAX_BODY:
        return error(413, "too_large", "حجم درخواست بیش از حد مجاز است.")

    timestamp = request.headers.get("X-Fib-Timestamp", "")
    nonce = request.headers.get("X-Fib-Nonce", "")
    signature = request.headers.get("X-Fib-Signature", "")
    if not (_TIMESTAMP_RE.fullmatch(timestamp) and _NONCE_RE.fullmatch(nonce) and signature):
        return error(401, "unauthorized", "درخواست امضا ندارد.")
    if abs(time.time() - int(timestamp)) > MAX_CLOCK_SKEW:
        return error(401, "stale_timestamp", "زمان درخواست معتبر نیست؛ ساعت دو سرور را بررسی کنید.")

    expected = sign(secret, request.method, request.path, timestamp, nonce, request.body)
    if not hmac.compare_digest(expected.encode(), signature.encode("utf-8", "replace")):
        log.warning("fibonacci api: bad signature from %s", request.META.get("REMOTE_ADDR"))
        return error(401, "bad_signature", "امضا نادرست است؛ کلید API دو طرف باید یکسان باشد.")

    # از اینجا به بعد فرستنده کلید را دارد
    now = timezone.now()
    SyncNonce.objects.filter(created_at__lt=now - timedelta(seconds=MAX_CLOCK_SKEW * 3)).delete()
    if SyncNonce.objects.filter(created_at__gte=now - timedelta(minutes=1)).count() >= MAX_REQUESTS_PER_MINUTE:
        return error(429, "rate_limited", "تعداد درخواست‌ها زیاد است؛ کمی بعد دوباره تلاش کنید.")
    try:
        with transaction.atomic():
            SyncNonce.objects.create(nonce=nonce)
    except IntegrityError:
        return error(409, "replay", "این درخواست قبلاً دریافت شده است.")
    return None


def signed_api(method):
    def decorator(view):
        @csrf_exempt          # احراز هویت با امضاست، نه کوکی
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method != method:
                return error(405, "method_not_allowed", "متد مجاز نیست.")
            failure = _check(request)
            if failure is not None:
                return failure
            response = view(request, *args, **kwargs)
            response["Cache-Control"] = "no-store"
            return response
        return wrapper
    return decorator
