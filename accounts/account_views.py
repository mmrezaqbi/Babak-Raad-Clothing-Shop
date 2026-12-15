"""
The customer account page (templates/account.html) and the actions behind its tabs:
orders, wishlist, reviews, addresses and settings. Everything is read from and saved to the database,
and every query is limited to request.user.
"""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from blog.homepage import catalog_cards
from orders.forms import PAYMENT_METHOD_LABELS, STATUS_LABELS
from orders.models import Order, OrderItem
from shop.currency import get_currency
from shop.models import Review
from wishlist.service import wishlist_ids

from .account_forms import (
    COUNTRY_NAMES, AccountPasswordChangeForm, AccountReviewForm, AddressForm, DeleteAccountForm,
    EmailPreferencesForm, ProfileForm,
)
from .models import Address, Profile
from .services import (
    ORDER_STATUS_CSS, PAYMENT_STATUS_LABELS, REVIEW_STATUS_CSS, REVIEW_STATUS_LABELS, add_cards_to_cart,
    order_timeline, rating_map, reorder_into_cart,
)

TABS = ("orders", "wishlist", "reviews", "addresses", "settings")
ORDERS_PER_PAGE = 5
NEW_ADDRESS_ID = "id_addr_new_%s"


def _address_id(pk):
    return f"id_addr{pk}_%s"


def _tab_url(tab, **params):
    return f"{reverse('accounts:account')}?{urlencode({'tab': tab, **params})}"


def _redirect_tab(tab):
    return redirect(_tab_url(tab))


def _form_errors(form):
    """All the messages of a form as one sentence, for the flash message of actions without a form on screen."""
    return " ".join(str(error) for errors in form.errors.values() for error in errors)


# ---------------------------------------------------------------------------
# Building the page
# ---------------------------------------------------------------------------

def _decorate_order(order):
    """Labels and helpers the order card needs (the items are already prefetched)."""
    items = list(order.items.all())
    order.status_label = STATUS_LABELS.get(order.status, order.get_status_display())
    order.status_css = ORDER_STATUS_CSS.get(order.status, "processing")
    order.payment_method_label = PAYMENT_METHOD_LABELS.get(order.payment_method, order.get_payment_method_display())
    order.payment_status_label = PAYMENT_STATUS_LABELS.get(order.payment_status, order.get_payment_status_display())
    order.country_name = COUNTRY_NAMES.get(order.country, order.country)
    order.timeline = order_timeline(order)
    order.in_progress = order.status in (Order.Status.PENDING, Order.Status.PROCESSING, Order.Status.SHIPPED)
    order.items_count = sum(item.quantity for item in items)
    order.preview_items = items[:4]
    order.more_items = max(0, len(items) - 4)
    return order


def _orders_context(request):
    """The filtered, paginated order list. Filters come from ?status= and ?q=, the page from ?page=."""
    user_orders = Order.objects.filter(user=request.user)
    orders = user_orders.prefetch_related(Prefetch(
        "items",
        queryset=OrderItem.objects.select_related("product", "variant__size", "variant__color")
        .prefetch_related("product__gallery"),
    ))

    status = request.GET.get("status", "")
    if status in Order.Status.values:
        orders = orders.filter(status=status)
    else:
        status = ""
    query = request.GET.get("q", "").strip()[:60]
    if query:
        orders = orders.filter(Q(number__icontains=query) | Q(items__product_name__icontains=query)).distinct()

    paginator = Paginator(orders, ORDERS_PER_PAGE)
    page = paginator.get_page(request.GET.get("page"))

    def page_url(number):
        params = {"page": number}
        if status:
            params["status"] = status
        if query:
            params["q"] = query
        return _tab_url("orders", **params)

    pages = [
        {"number": number, "url": page_url(number), "current": number == page.number} if isinstance(number, int)
        else None  # None = the "..." between page numbers
        for number in paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
    ]

    def filter_url(value):
        params = {}
        if value:
            params["status"] = value
        if query:
            params["q"] = query
        return _tab_url("orders", **params)

    filters = [{"value": "", "label": _("All Orders"), "url": filter_url(""), "active": status == ""}] + [
        {"value": value, "label": STATUS_LABELS[value], "url": filter_url(value), "active": status == value}
        for value in Order.Status.values
    ]
    return {
        "orders": [_decorate_order(order) for order in page.object_list],
        "orders_total": user_orders.count(),
        "order_page": page,
        "order_pages": pages if paginator.num_pages > 1 else [],
        "order_prev_url": page_url(page.previous_page_number()) if page.has_previous() else "",
        "order_next_url": page_url(page.next_page_number()) if page.has_next() else "",
        "order_status": status,
        "order_query": query,
        "order_filters": filters,
        "order_filter_label": next((f["label"] for f in filters if f["active"]), _("Filter")),
    }


def _wishlist_context(request):
    cards = catalog_cards(wishlist_ids(request), get_currency(request))
    ratings = rating_map(card.product.pk for card in cards)
    return {"wishlist_entries": [{"card": card, "rating": ratings.get(card.product.pk)} for card in cards]}


def _context(request, active_tab=None, **overrides):
    user = request.user
    tab = active_tab or request.GET.get("tab", "")
    if tab not in TABS:
        tab = "orders"

    reviews = list(Review.objects.filter(user=user).select_related("product").prefetch_related("product__gallery"))
    for review in reviews:
        review.status_label = REVIEW_STATUS_LABELS.get(review.status, review.get_status_display())
        review.status_css = REVIEW_STATUS_CSS.get(review.status, "pending")

    edit_pk = overrides.pop("address_edit_pk", None)
    bound_edit_form = overrides.pop("address_edit_form", None)
    addresses = list(Address.objects.filter(user=user))
    for address in addresses:
        address.country_name = COUNTRY_NAMES.get(address.country, address.country)
    address_forms = [
        (address, bound_edit_form if bound_edit_form is not None and address.pk == edit_pk
         else AddressForm(instance=address, auto_id=_address_id(address.pk)))
        for address in addresses
    ]

    initials = ((user.first_name[:1] + user.last_name[:1]) or user.get_username()[:1]).upper()
    context = {
        "active_tab": tab,
        "initials": initials,
        "tab_urls": {name: _tab_url(name) for name in TABS},
        "reviews": reviews,
        "addresses": addresses,
        "address_forms": address_forms,
        "address_edit_pk": edit_pk,
        "address_add_form": AddressForm(auto_id=NEW_ADDRESS_ID),
        "open_panel": "",
        "profile_form": ProfileForm(user),
        "preferences_form": EmailPreferencesForm(instance=Profile.for_user(user)),
        "password_form": AccountPasswordChangeForm(user),
        "delete_form": DeleteAccountForm(user),
        "can_delete_account": not (user.is_staff or user.is_superuser),
        **_orders_context(request),
        **_wishlist_context(request),
    }
    context.update(overrides)
    context["wishlist_total"] = len(context["wishlist_entries"])
    return context


def _render(request, tab, **overrides):
    return render(request, "account.html", _context(request, tab, **overrides))


@login_required
def account_page(request):
    return render(request, "account.html", _context(request))


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@login_required
@require_POST
@sensitive_post_parameters("current_password")
def profile_update(request):
    form = ProfileForm(request.user, request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, _("Your changes have been saved."))
        return _redirect_tab("settings")
    return _render(request, "settings", profile_form=form)


@login_required
@require_POST
def preferences_update(request):
    form = EmailPreferencesForm(request.POST, instance=Profile.for_user(request.user))
    form.save()
    messages.success(request, _("Your email preferences have been saved."))
    return _redirect_tab("settings")


@sensitive_post_parameters("old_password", "new_password1", "new_password2")
@login_required
@require_POST
def password_change(request):
    form = AccountPasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)  # keep this session signed in
        messages.success(request, _("Your password has been updated successfully."))
        return _redirect_tab("settings")
    return _render(request, "settings", password_form=form)


@sensitive_post_parameters("password")
@login_required
@require_POST
def account_delete(request):
    """
    Deletes the account after the customer confirms with the password. Their cart, wishlist, addresses
    and reviews go with it; past orders stay (without the link to the account) for the shop's records.
    """
    user = request.user
    if user.is_staff or user.is_superuser:
        messages.error(request, _("Staff accounts can only be removed from the admin panel."))
        return _redirect_tab("settings")
    form = DeleteAccountForm(user, request.POST)
    if not form.is_valid():
        return _render(request, "settings", delete_form=form)
    Review.objects.filter(user=user).delete()
    logout(request)
    user.delete()
    messages.success(request, _("Your account has been deleted."))
    return redirect(settings.LOGOUT_REDIRECT_URL)


# ---------------------------------------------------------------------------
# Addresses
# ---------------------------------------------------------------------------

@login_required
@require_POST
def address_add(request):
    form = AddressForm(request.POST, auto_id=NEW_ADDRESS_ID)
    if form.is_valid():
        address = form.save(commit=False)
        address.user = request.user
        address.save()
        messages.success(request, _("The address has been added."))
        return _redirect_tab("addresses")
    return _render(request, "addresses", address_add_form=form, open_panel="addressAddPanel")


@login_required
@require_POST
def address_edit(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    was_default = address.is_default
    form = AddressForm(request.POST, instance=address, auto_id=_address_id(pk))
    if form.is_valid():
        address = form.save(commit=False)
        if was_default:
            address.is_default = True  # the default changes by choosing another address, never by un-ticking
        address.save()
        messages.success(request, _("The address has been updated."))
        return _redirect_tab("addresses")
    return _render(request, "addresses", address_edit_pk=pk, address_edit_form=form)


@login_required
@require_POST
def address_delete(request, pk):
    get_object_or_404(Address, pk=pk, user=request.user).delete()  # the next address becomes the default
    messages.success(request, _("The address has been removed."))
    return _redirect_tab("addresses")


@login_required
@require_POST
def address_default(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    address.is_default = True
    address.save()
    messages.success(request, _("Your default address has been changed."))
    return _redirect_tab("addresses")


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------

@login_required
@require_POST
def review_edit(request, pk):
    review = get_object_or_404(Review, pk=pk, user=request.user)
    form = AccountReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, _form_errors(form))
        return _redirect_tab("reviews")
    data = form.cleaned_data
    review.rating, review.title, review.body = data["rating"], data["title"].strip(), data["body"]
    review.status = Review.Status.PENDING  # an edited review has to be approved again
    review.save()
    messages.success(request, _("Your review has been updated and will appear again after it has been approved."))
    return _redirect_tab("reviews")


@login_required
@require_POST
def review_delete(request, pk):
    get_object_or_404(Review, pk=pk, user=request.user).delete()
    messages.success(request, _("Your review has been deleted."))
    return _redirect_tab("reviews")


# ---------------------------------------------------------------------------
# Orders and wishlist -> cart
# ---------------------------------------------------------------------------

def _report_cart_result(request, added, skipped, success_message):
    if added:
        messages.success(request, success_message)
    if skipped:
        messages.warning(request, _("%(n)s item(s) could not be added because they are unavailable or need a size or color.")
                         % {"n": skipped})
    if not added and not skipped:
        messages.info(request, _("There was nothing to add."))


@login_required
@require_POST
def order_reorder(request, pk):
    order = get_object_or_404(Order, pk=pk, user=request.user)
    added, skipped = reorder_into_cart(request, order)
    _report_cart_result(request, added, skipped,
                        _("The items of order %(number)s have been added to your cart.") % {"number": order.number})
    return redirect("cart:detail") if added else _redirect_tab("orders")


@login_required
@require_POST
def wishlist_add_all(request):
    cards = catalog_cards(wishlist_ids(request), get_currency(request))
    added, skipped = add_cards_to_cart(request, cards)
    _report_cart_result(request, added, skipped, _("Your wishlist items have been added to your cart."))
    return redirect("cart:detail") if added else _redirect_tab("wishlist")
