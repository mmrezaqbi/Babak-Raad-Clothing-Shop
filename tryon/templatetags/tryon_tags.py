from django import template
from django.conf import settings
from django.urls import reverse
from django.utils.http import urlencode

from .. import client

register = template.Library()


@register.inclusion_tag("tryon/button.html", takes_context=True)
def tryon_button(context, product):
    """
    "Virtual try-on" button + its window for the product page. Renders nothing unless TRYON_API_TOKEN is set
    and the product has a picture to try on.
    """
    request = context.get("request")
    enabled = client.configured() and request is not None and bool(product.gallery_images())
    data = {"enabled": enabled, "csrf_token": context.get("csrf_token")}
    if enabled:
        login_required = settings.TRYON_LOGIN_REQUIRED and not request.user.is_authenticated
        data.update({
            "login_required": login_required,
            "login_url": f"{reverse('accounts:login')}?{urlencode({'next': product.get_absolute_url()})}",
            "start_url": reverse("tryon:start", args=[product.slug]),
            "status_url": reverse("tryon:status", args=[0]),
        })
    return data
