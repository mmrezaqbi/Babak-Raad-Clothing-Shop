import json
import logging

from django.db import OperationalError
from django.http import JsonResponse

from .models import SyncLog
from .security import error, signed_api
from .services import PayloadError, apply_stock, clean_items

log = logging.getLogger(__name__)


@signed_api("GET")
def ping(request):
    return JsonResponse({"ok": True, "service": "babak-raad", "version": 1})


@signed_api("POST")
def stock(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise PayloadError("بدنه‌ی درخواست باید شیء JSON باشد.")
        items = clean_items(payload.get("items"))
    except PayloadError as exc:
        return error(400, "invalid_payload", str(exc))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return error(400, "invalid_json", "JSON نامعتبر است.")

    dry_run = payload.get("dry_run") is True
    try:
        report = apply_stock(items, create_missing=payload.get("create_missing") is True, dry_run=dry_run)
    except OperationalError:
        log.warning("fibonacci api: database busy", exc_info=True)
        return error(503, "busy", "پایگاه داده مشغول بود؛ دوباره تلاش کنید.")

    SyncLog.objects.create(
        ip_address=request.META.get("REMOTE_ADDR") or None, dry_run=dry_run,
        received=report["received"], updated=report["updated"], created=report["created_variants"],
        unmatched=report["unmatched_count"],
        details={"unmatched": report["unmatched"], "shortfalls": report["shortfalls"]})
    old = list(SyncLog.objects.values_list("pk", flat=True)[500:])
    if old:
        SyncLog.objects.filter(pk__in=old).delete()
    return JsonResponse({"ok": True, "dry_run": dry_run, **report})
