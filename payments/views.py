from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import translation
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import PaymentTransaction
from .services import process_callback

MAX_PARAMS, MAX_VALUE = 40, 4000


@csrf_exempt            # the bank posts here from its own domain; the result is verified server to server
@never_cache
@require_http_methods(["GET", "POST"])
def callback(request, key):
    """
    Return address of every gateway. It does not rely on the session (cross-site POSTs arrive without
    the cookie): the unguessable key identifies the transaction.
    """
    tx = get_object_or_404(PaymentTransaction, key=key)
    source = request.POST if request.method == "POST" else request.GET
    params = {k[:60]: v[:MAX_VALUE] for k, v in list({**request.GET.dict(), **source.dict()}.items())[:MAX_PARAMS]}
    tx = process_callback(tx, params)
    with translation.override(tx.language):
        return redirect(reverse("orders:confirmation", args=[tx.order.token]))
