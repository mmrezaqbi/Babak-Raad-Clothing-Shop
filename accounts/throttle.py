"""
Brute force protection for every login form (site, /panel/, /admin/): the first authentication backend refuses
attempts while an account or address is locked, and every attempt is kept in LoginEvent.
"""
import ipaddress
import math
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver
from django.utils import timezone

from . import lockout
from .models import LoginEvent

KEEP_EVENTS = timedelta(days=90)


def client_ip(request):
    """The visitor's address, or None when it cannot be known (then only the per-account limits apply)."""
    if getattr(settings, "BEHIND_PROXY", False):
        # nginx appends the address it saw: only the last entry is not under the visitor's control.
        value = request.META.get("HTTP_X_FORWARDED_FOR", "").rsplit(",", 1)[-1]
    else:
        value = request.META.get("REMOTE_ADDR", "")
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _normalize(identifier):
    return str(identifier).strip().lower()[:254]


def seconds_locked(request, identifier, before=None):
    """How long this account / address must still wait (0 = may try). `before`: ignore events from this pk on."""
    identifier, ip, now = _normalize(identifier), client_ip(request), timezone.now()
    events = LoginEvent.objects.all()
    if before is not None:
        events = events.filter(pk__lt=before)

    mine = events.filter(identifier=identifier, ip=ip)
    last_success = mine.filter(success=True).order_by("-created_at").values_list("created_at", flat=True).first()
    failed = mine.filter(success=False, created_at__gt=max(filter(None, (last_success, now - timedelta(days=1)))))
    last_failure = failed.order_by("-created_at").values_list("created_at", flat=True).first()
    waits = [lockout.pair_wait(failed.count(), last_failure, now)]

    windows = [(events.filter(identifier=identifier), lockout.ACCOUNT_LIMIT, lockout.ACCOUNT_WINDOW)]
    if ip is not None:
        windows.append((events.filter(ip=ip), lockout.IP_LIMIT, lockout.IP_WINDOW))
    for queryset, limit, window in windows:
        times = list(queryset.filter(success=False, created_at__gt=now - window)
                     .order_by("-created_at").values_list("created_at", flat=True)[:limit])
        waits.append(lockout.window_wait(times, limit, window, now))
    return math.ceil(max(waits).total_seconds())


def _create(request, identifier, success):
    event = LoginEvent.objects.create(identifier=_normalize(identifier), ip=client_ip(request), success=success,
                                      path=request.path[:200])
    if event.pk % 100 == 0:
        LoginEvent.objects.filter(created_at__lt=timezone.now() - KEEP_EVENTS).delete()
    return event


class ThrottleBackend:
    """
    Never authenticates anyone; it only stops the chain (PermissionDenied) while locked. It deliberately has no
    get_user(), so Django never stores it as the backend of a session.
    """

    def authenticate(self, request, username=None, email=None, password=None, **kwargs):
        identifier = email or username
        if request is None or not identifier or password is None:
            return None
        if seconds_locked(request, identifier):
            raise PermissionDenied      # not recorded: waiting does not get longer by knocking
        # Count the attempt before the password is checked, so parallel requests see each other.
        event = _create(request, identifier, success=False)
        if seconds_locked(request, identifier, before=event.pk):
            event.delete()
            raise PermissionDenied
        request._login_event = event
        return None


@receiver(user_logged_in)
def record_success(sender, request, user, **kwargs):
    if request is None:
        return
    event = getattr(request, "_login_event", None)
    if event is None:                   # e.g. signed in right after registering
        _create(request, user.get_username(), success=True)
    else:
        event.success = True
        event.save(update_fields=["success"])


def wait_message_minutes(seconds):
    return max(1, math.ceil(seconds / 60))
