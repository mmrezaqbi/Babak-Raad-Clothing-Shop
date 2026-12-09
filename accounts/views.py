from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import redirect, render, resolve_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .forms import LoginForm, RegisterForm

BACKEND = "accounts.backends.EmailBackend"


def _next_url(request):
    """Where to go after login/register: a safe ?next= value, or the default page."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return target
    return resolve_url(settings.LOGIN_REDIRECT_URL)


@sensitive_post_parameters("password")
@csrf_protect
@never_cache
def login_view(request):
    if request.user.is_authenticated:
        return redirect(_next_url(request))

    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user, backend=BACKEND)  # fires user_logged_in -> guest cart is merged
        if not form.cleaned_data["remember"]:
            request.session.set_expiry(0)  # end the session when the browser closes
        messages.success(request, _("Welcome, %(name)s.") % {"name": user.first_name or user.email})
        return redirect(_next_url(request))

    return render(request, "login.html", {"form": form, "next": request.GET.get("next", request.POST.get("next", ""))})


@sensitive_post_parameters("password", "confirm_password")
@csrf_protect
@never_cache
def register_view(request):
    if request.user.is_authenticated:
        return redirect(_next_url(request))

    form = RegisterForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend=BACKEND)
        messages.success(request, _("Your account has been created successfully."))
        return redirect(_next_url(request))

    return render(request, "register.html", {"form": form, "next": request.GET.get("next", request.POST.get("next", ""))})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, _("You have been signed out."))
    return redirect(settings.LOGOUT_REDIRECT_URL)
