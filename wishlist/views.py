from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from blog.homepage import catalog_cards
from shop.currency import get_currency
from shop.models import Product

from . import service


def _wants_json(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")


def _counts(request):
    return {"wishlist_count": len(service.wishlist_ids(request)), "compare_count": len(service.compare_ids(request))}


def _back(request, fallback):
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return redirect(target)
    return redirect(fallback)


# --- Wishlist ------------------------------------------------------------

@require_POST
def wishlist_toggle(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    added = service.toggle_wishlist(request, product)
    message = _("Added to your wishlist.") if added else _("Removed from your wishlist.")
    if _wants_json(request):
        return JsonResponse({"ok": True, "active": added, "message": message, **_counts(request)})
    messages.success(request, message)
    return _back(request, "wishlist:list")


def wishlist_page(request):
    currency = get_currency(request)
    cards = catalog_cards(service.wishlist_ids(request), currency)
    return render(request, "wishlist.html", {"cards": cards})


# --- Compare -------------------------------------------------------------

@require_POST
def compare_toggle(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    active, ok = service.toggle_compare(request, product)
    if not ok:
        message = _("You can compare up to %(max)s products. Remove one first.") % {"max": service.COMPARE_MAX}
    else:
        message = _("Added to compare.") if active else _("Removed from compare.")
    if _wants_json(request):
        return JsonResponse({"ok": ok, "active": active, "message": message, **_counts(request)},
                            status=200 if ok else 409)
    (messages.success if ok else messages.error)(request, message)
    return _back(request, "wishlist:compare")


@require_POST
def compare_clear(request):
    service.clear_compare(request)
    return redirect("wishlist:compare")


def compare_page(request):
    currency = get_currency(request)
    cards = catalog_cards(service.compare_ids(request), currency)
    return render(request, "compare.html", {"cards": cards, "compare_max": service.COMPARE_MAX})
