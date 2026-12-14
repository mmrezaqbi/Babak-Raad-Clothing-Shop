"""The payment flow: start a payment for an order, and settle it when the customer comes back from the bank."""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from orders.models import Order
from shop.currency import BASE_CURRENCY, quantize

from .models import PaymentSettings, PaymentTransaction
from .providers import GatewayError, PaymentRequest

log = logging.getLogger(__name__)

Status = PaymentTransaction.Status
UNKNOWN_BLOCKS_FOR = timedelta(minutes=30)
STALE_VERIFYING = timedelta(minutes=2)


class PaymentError(Exception):
    """The payment could not be started (message is safe to show the customer)."""


def payable_gateways(order):
    """Gateways the customer may use to pay this order now (empty = it cannot be paid online)."""
    if (order.payment_method != Order.PaymentMethod.ONLINE
            or order.payment_status in (Order.PaymentStatus.PAID, Order.PaymentStatus.REFUNDED)
            or order.status in Order.EXCLUDED_FROM_REVENUE
            or order.currency != BASE_CURRENCY or order.total <= 0):
        return []
    return PaymentSettings.load().options(order.currency)[1]


def _callback_url(request, tx):
    path = reverse("payments:callback", args=[tx.key])
    base = PaymentSettings.load().callback_base_url.rstrip("/")
    return base + path if base else request.build_absolute_uri(path)


def _payment_request(tx, callback_url=""):
    return PaymentRequest(
        amount=tx.amount, callback_url=callback_url, order_number=f"{tx.order.number}-{tx.numeric_id}",
        numeric_id=tx.numeric_id, description=f"Order {tx.order.number}", mobile=_mobile(tx.order.phone),
    )


def _mobile(phone):
    """09xxxxxxxxx, or '' when the number is not an Iranian mobile (gateways reject other formats)."""
    digits = "".join(str(int(c)) for c in phone if c.isdecimal())   # also turns Persian digits into 0-9
    for prefix in ("0098", "98"):
        if digits.startswith(prefix):
            digits = "0" + digits[len(prefix):]
    return digits if len(digits) == 11 and digits.startswith("09") else ""


def start_payment(request, order, gateway_id=None):
    """Returns the response that sends the customer to the bank. Raises PaymentError."""
    gateways = payable_gateways(order)
    if not gateways:
        raise PaymentError(_("This order cannot be paid online."))
    gateway = next((g for g in gateways if str(g.pk) == str(gateway_id)), None) if gateway_id else gateways[0]
    if gateway is None:
        raise PaymentError(_("The selected payment gateway is not available."))

    # Never charge twice: first settle attempts whose outcome we do not know yet.
    for old in order.transactions.filter(status__in=(Status.UNKNOWN, Status.VERIFYING)):
        old = process_callback(old)
        if old.status == Status.PAID:
            raise PaymentError(_("This order has already been paid."))
        if old.status in (Status.UNKNOWN, Status.VERIFYING) and old.created_at > timezone.now() - UNKNOWN_BLOCKS_FOR:
            raise PaymentError(_("Your previous payment is still being checked. Please try again in a few minutes."))

    tx = PaymentTransaction.objects.create(
        order=order, gateway=gateway, provider=gateway.provider, sandbox=gateway.sandbox,
        amount=int(quantize(order.total, BASE_CURRENCY)), language=(get_language() or "fa")[:2],
    )
    try:
        started = gateway.build().start(_payment_request(tx, _callback_url(request, tx)))
    except Exception as exc:
        log.warning("payment start failed for order %s: %s", order.number, exc,
                    exc_info=not isinstance(exc, GatewayError))
        tx.status, tx.message = Status.FAILED, str(exc)
        tx.save(update_fields=["status", "message", "updated_at"])
        raise PaymentError(_("Could not connect to the payment gateway. Please try again.")) from exc
    tx.authority, tx.status = started.authority, Status.REDIRECTED
    tx.save(update_fields=["authority", "status", "updated_at"])
    return _redirect_response(request, started.redirect)


def _redirect_response(request, target):
    # Always an auto-submitting page rather than a 302: some banks need a POST form.
    response = render(request, "payments/redirect.html", {"target": target})
    # Banks check that the customer arrives from the registered domain (Django's default hides it).
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response["Cache-Control"] = "no-store"
    return response


def process_callback(tx, params=None):
    """
    Verify a payment with its gateway and update the order. Safe to call repeatedly and concurrently:
    only one caller at a time verifies, and a successful transaction is never touched again.
    """
    claimable = Q(status__in=(Status.PENDING, Status.REDIRECTED, Status.FAILED, Status.UNKNOWN)) | Q(
        status=Status.VERIFYING, updated_at__lt=timezone.now() - STALE_VERIFYING)
    claimed = PaymentTransaction.objects.filter(claimable, pk=tx.pk).update(
        status=Status.VERIFYING, updated_at=timezone.now())
    tx = PaymentTransaction.objects.select_related("order", "gateway").get(pk=tx.pk)
    if not claimed:
        return tx
    if params:
        tx.callback_data = params
        tx.save(update_fields=["callback_data", "updated_at"])
    if not tx.authority:
        return _fail(tx, Status.FAILED, "این تراکنش به درگاه ارسال نشده بود.")
    if tx.sandbox and not settings.PAYMENT_SANDBOX_ALLOWED:
        return _fail(tx, Status.FAILED, "تراکنش آزمایشی روی سایت واقعی پذیرفته نمی‌شود.")

    try:
        provider = tx.gateway.build(sandbox=tx.sandbox, provider=tx.provider)
        result = provider.verify(_payment_request(tx), tx.authority, tx.callback_data)
    except GatewayError as exc:
        return _fail(tx, Status.UNKNOWN if exc.retryable else Status.FAILED, str(exc))
    except Exception as exc:        # a bug or a surprising answer must not write off a real payment
        log.exception("payment verification crashed for transaction %s", tx.pk)
        return _fail(tx, Status.UNKNOWN, repr(exc))

    try:
        return _settle(tx, result)
    except IntegrityError:
        log.warning("reused bank reference %s on transaction %s", result.ref_id, tx.pk)
        return _fail(tx, Status.FAILED, f"شماره پیگیری {result.ref_id} قبلاً برای سفارش دیگری استفاده شده است.")


def _fail(tx, status, message):
    with transaction.atomic():
        tx.status, tx.message = status, message[:2000]
        tx.save(update_fields=["status", "message", "updated_at"])
        if status == Status.FAILED:
            Order.objects.filter(pk=tx.order_id, payment_status=Order.PaymentStatus.UNPAID).update(
                payment_status=Order.PaymentStatus.FAILED, updated_at=timezone.now())
    tx.order.refresh_from_db()
    return tx


@transaction.atomic
def _settle(tx, result):
    order = Order.objects.select_for_update().get(pk=tx.order_id)
    notes = []
    tx.status, tx.ref_id, tx.card_pan = Status.PAID, result.ref_id[:200], result.card_pan[:40]
    if order.payment_status == Order.PaymentStatus.PAID:
        notes.append("این سفارش قبلاً پرداخت شده بود؛ مبلغ این تراکنش باید برگشت داده شود.")
    elif tx.amount < int(quantize(order.total, BASE_CURRENCY)):
        notes.append("مبلغ سفارش پس از شروع پرداخت بیشتر شده است؛ دستی بررسی کنید.")
    else:
        order.payment_status = Order.PaymentStatus.PAID
        if order.status == Order.Status.PENDING:
            order.status = Order.Status.PROCESSING
        elif order.status in Order.EXCLUDED_FROM_REVENUE:
            notes.append("سفارش لغو/مرجوع شده ولی پرداخت انجام شد؛ وجه را برگردانید یا سفارش جدید ثبت کنید.")
        order.save(update_fields=["payment_status", "status", "paid_at", "updated_at"])
    tx.message = " ".join(notes)
    tx.save(update_fields=["status", "ref_id", "card_pan", "message", "updated_at"])
    tx.order = order
    return tx
