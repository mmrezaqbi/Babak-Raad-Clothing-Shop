"""The "send SMS" screen of the panel: connection state, manual sending and retrying failed messages."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from dashboard.panel_i18n import t
from dashboard.views import page, panel_required
from dashboard.views import panel_required, page
from . import services
from .client import SmsError
from .forms import SendForm
from .models import SmsMessage, SmsSettings

Status = SmsMessage.Status


@panel_required
def center(request):
    user = request.user
    if not user.has_perm("sms.view_smsmessage"):
        raise PermissionDenied
    can_send = user.has_perm("sms.add_smsmessage")
    cfg = SmsSettings.load()
    form = SendForm()
    if request.method == "POST":
        if not can_send:
            raise PermissionDenied
        action = request.POST.get("action")
        if action == "send":
            form = SendForm(request.POST)
            if not cfg.is_ready:
                messages.error(request, t("ابتدا اتصال به ملی‌پیامک را در «تنظیمات پنل پیامک» کامل و فعال کنید."))
            elif form.is_valid():
                sent = services.send_manual(form.cleaned_data["recipients"], form.cleaned_data["text"], user)
                messages.success(request, t("{n} پیامک در صف ارسال قرار گرفت.").format(n=len(sent)))
                return redirect("dashboard:sms")
            else:
                messages.error(request, t("فرم خطا دارد؛ موارد قرمز را اصلاح کنید."))
        else:
            if action == "credit":
                try:
                    messages.info(request, t("اعتبار پنل: {n}").format(n=cfg.client().get_credit()))
                except SmsError as exc:
                    messages.error(request, str(exc))
            elif action == "retry":
                messages.success(request, t("{n} پیامک دوباره به صف رفت.").format(
                    n=services.retry([request.POST.get("id")] if request.POST.get("id", "").isdigit() else [])))
            elif action == "retry_all":
                messages.success(request, t("{n} پیامک دوباره به صف رفت.").format(n=services.retry_recent_failures()))
            return redirect("dashboard:sms")
    state = "ready" if cfg.is_ready else ("off" if cfg.is_configured else "incomplete")
    return page(request, "sms/center.html", form=form, can_send=can_send, cfg=cfg, state=state,
                can_settings=user.is_superuser, settings_url=reverse("dashboard:list", args=["sms-settings"]),
                failed=SmsMessage.objects.filter(status=Status.FAILED)[:20],
                latest=SmsMessage.objects.all()[:10])

@panel_required
def panel(request):
    if not request.user.has_perm("sms.view_smsmessage"):
        raise PermissionDenied
    ...
    return page(request, "dashboard/sms.html", ...)  