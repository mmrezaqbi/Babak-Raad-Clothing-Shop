"""Queue, send and retry SMS. Sending never runs inside a customer's request: it starts after the commit, in a thread."""
import logging
import threading
from datetime import timedelta
from functools import partial

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from orders.models import Order
from shop.currency import format_money

from .client import SmsError
from .models import SmsMessage, SmsSettings, SmsTemplate
from .phone import normalize_mobile

log = logging.getLogger(__name__)
Status = SmsMessage.Status
Event = SmsTemplate.Event

MAX_MANUAL_RECIPIENTS = 50
RETRY_WINDOW = timedelta(hours=24)


def _background():
    # SMS_SEND_IN_BACKGROUND=False sends inside the call (tests, cron); the default is a daemon thread.
    return getattr(settings, "SMS_SEND_IN_BACKGROUND", True)


def deliver(pk):
    """Send one queued message. Safe to call twice: only the caller that claims it sends it."""
    if not SmsMessage.objects.filter(pk=pk, status=Status.QUEUED).update(status=Status.SENDING):
        return None
    message = SmsMessage.objects.get(pk=pk)
    cfg = SmsSettings.load()
    try:
        if not cfg.is_ready:
            raise SmsError("ارسال پیامک خاموش است یا اطلاعات اتصال کامل نیست.")
        client = cfg.client()
        if message.body_id:
            provider_id = client.send_by_base_number(message.variables, message.to, message.body_id)
        else:
            provider_id = client.send(message.to, message.text)
    except SmsError as exc:
        message.status, message.error = Status.FAILED, str(exc)[:300]
    except Exception as exc:       # a bug must not leave the row in "sending"
        log.exception("sms %s crashed", pk)
        message.status, message.error = Status.FAILED, f"خطای برنامه: {type(exc).__name__}"
    else:
        message.status, message.provider_id, message.sent_at, message.error = (
            Status.SENT, provider_id[:40], timezone.now(), "")
    message.save(update_fields=["status", "provider_id", "sent_at", "error"])
    return message


def _run(pk):
    try:
        deliver(pk)
    except Exception:
        log.exception("sms thread failed for %s", pk)
    finally:
        connection.close()


def dispatch(pk):
    if _background():
        threading.Thread(target=_run, args=(pk,), daemon=True, name="sms-send").start()
    else:
        deliver(pk)


def queue_message(to, text, *, kind, event="", order=None, user=None, body_id="", variables=""):
    """Record a message and send it once the surrounding transaction has committed."""
    mobile = normalize_mobile(to)
    message = SmsMessage(to=mobile or str(to)[:20], text=text, kind=kind, event=event, order=order,
                         sent_by=user, body_id=body_id, variables=variables)
    if not mobile:
        message.status, message.error = Status.SKIPPED, "شمارهٔ موبایل ایرانی معتبر نیست."
    message.save()
    if message.status == Status.QUEUED:
        transaction.on_commit(partial(dispatch, message.pk))
    return message


def order_values(order):
    return {
        "name": order.first_name[:80], "full_name": order.full_name[:160], "number": order.number,
        "total": format_money(order.total, order.currency, "fa"), "tracking": order.tracking_number,
        "tracking_url": order.tracking_url, "phone": order.phone, "city": order.city[:80],
        "site": _site_name(),
    }


def _site_name():
    from dashboard.models import SiteSettings
    return SiteSettings.cached().site_name or "Babak Raad"


def notify_order(order_id, event):
    """Send the SMS of one order event. Never raises: a broken SMS service must not break an order."""
    try:
        cfg = SmsSettings.load()
        if not cfg.is_ready:
            return None
        template = SmsTemplate.objects.filter(event=event, is_active=True).first()
        order = Order.objects.filter(pk=order_id).first()
        if template is None or order is None:
            return None
        to = cfg.admin_phone if event == Event.ADMIN_NEW_ORDER else order.phone
        if not to:
            return None
        already = SmsMessage.objects.filter(order=order, event=event).exclude(
            status__in=(Status.FAILED, Status.SKIPPED))
        if already.exists():
            return None
        text, variables = template.render(order_values(order))
        return queue_message(to, text, kind=SmsMessage.Kind.EVENT, event=event, order=order,
                             body_id=template.body_id.strip(), variables=variables)
    except Exception:
        log.exception("sms for order %s (%s) failed", order_id, event)
        return None


def send_manual(numbers, text, user):
    return [queue_message(n, text, kind=SmsMessage.Kind.MANUAL, user=user) for n in numbers]


def retry(pks):
    """Put failed messages back in the queue and send them."""
    ids = list(SmsMessage.objects.filter(pk__in=pks, status=Status.FAILED).values_list("pk", flat=True))
    for pk in ids:
        if SmsMessage.objects.filter(pk=pk, status=Status.FAILED).update(status=Status.QUEUED, error=""):
            transaction.on_commit(partial(dispatch, pk))
    return len(ids)


def retry_recent_failures():
    since = timezone.now() - RETRY_WINDOW
    return retry(SmsMessage.objects.filter(status=Status.FAILED, created_at__gte=since).values_list("pk", flat=True))
