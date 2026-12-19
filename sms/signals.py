"""Order events -> customer / manager SMS. Works for orders changed in the panel, the admin and the payment flow."""
from functools import partial

from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from orders.models import Order

from .models import SmsTemplate
from .services import notify_order

Event = SmsTemplate.Event
STATUS_EVENTS = {
    Order.Status.PROCESSING: Event.ORDER_PROCESSING, Order.Status.SHIPPED: Event.ORDER_SHIPPED,
    Order.Status.DELIVERED: Event.ORDER_DELIVERED, Order.Status.CANCELLED: Event.ORDER_CANCELLED,
}


@receiver(pre_save, sender=Order, dispatch_uid="sms_order_before")
def remember_state(sender, instance, raw=False, **kwargs):
    instance._sms_before = None
    if not raw and instance.pk:
        instance._sms_before = Order.objects.filter(pk=instance.pk).values("status", "payment_status").first()


@receiver(post_save, sender=Order, dispatch_uid="sms_order_after")
def order_saved(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    events = []
    if created:
        if instance.created_via == Order.CreatedVia.WEBSITE:     # a hand-made order has no items or total yet
            events = [Event.ORDER_PLACED, Event.ADMIN_NEW_ORDER]
    else:
        before = getattr(instance, "_sms_before", None)
        if before is None:
            return
        if before["payment_status"] != Order.PaymentStatus.PAID and instance.payment_status == Order.PaymentStatus.PAID:
            events.append(Event.ORDER_PAID)
        if before["status"] != instance.status:
            event = STATUS_EVENTS.get(instance.status)
            # paying moves "pending" to "processing" in the same save: one SMS is enough
            if event and not (event == Event.ORDER_PROCESSING and Event.ORDER_PAID in events):
                events.append(event)
    for event in events:
        transaction.on_commit(partial(notify_order, instance.pk, event))
