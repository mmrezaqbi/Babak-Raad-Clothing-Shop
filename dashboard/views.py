from datetime import timedelta
from decimal import Decimal
from functools import wraps
from urllib.parse import quote, urlsplit

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout, views as auth_views
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import FieldDoesNotExist, PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ProtectedError, Q, RestrictedError, Sum
from django.db.models.fields.files import FieldFile
from django.db.models.functions import TruncDate
from django.forms import inlineformset_factory, modelform_factory
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.encoding import uri_to_iri
from django.utils.timezone import localtime
from django.utils.translation import get_language
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.throttle import seconds_locked
from orders.labels import LABEL_TEMPLATE, MAX_LABELS, address_label_context
from orders.models import Channel, Order
from orders.reports import sales_by_channel
from payments.models import PaymentGateway
from shop.currency import format_money
from shop.models import Product, ProductVariant, Review, auto_variants
from blog.models import Article
from analytics.reports import RANGES, build_report
from localdates.calendars import format_date

from . import audit
from .langtabs import TAB_LABELS, TAB_LANGS, arrange_sections, split, strip_language_note
from .panel_i18n import LANGUAGE_COOKIE, PANEL_LANGUAGES, t
from .registry import GROUPS, LABELS, REGISTRY, Resource
from .ui import MediaInput, section_icon, short_title


# ---------------------------------------------------------------- access
def panel_required(view):
    @wraps(view)
    def wrapper(request, *a, **kw):
        u = request.user
        if not (u.is_authenticated and u.is_staff and u.is_active):
            return redirect(f"{reverse('dashboard:login')}?next={quote(request.get_full_path())}")
        return view(request, *a, **kw)
    return wrapper


def can(user, res, action):
    if res.superuser_only and not user.is_superuser:
        return False
    m = res.model._meta
    return user.has_perm(f"{m.app_label}.{action}_{m.model_name}")


def need(user, res, *actions):
    if not any(can(user, res, a) for a in actions):
        raise PermissionDenied


def page(request, template, **extra):
    nav = []
    for title, icon, keys in GROUPS:
        items = [REGISTRY[k] for k in keys if can(request.user, REGISTRY[k], "view") or can(request.user, REGISTRY[k], "change")]
        if items:
            nav.append({"title": title, "icon": icon, "items": items})
    sandbox = PaymentGateway.objects.filter(is_active=True, sandbox=True).exists()
    return render(request, template, {"nav": nav, "sandbox_active": sandbox,
                                       "sandbox_allowed": settings.PAYMENT_SANDBOX_ALLOWED, "can_stats": request.user.has_perm("analytics.view_pageview"),
                                       "can_seo_report": request.user.has_perm("searchconsole.view_dailytotal"),
                                       "can_single_sizes": request.user.has_perm("shop.view_product") or request.user.has_perm("shop.change_product"),
                                       "panel_languages": [(c, TAB_LABELS[c]) for c in PANEL_LANGUAGES],
                                       **extra})


def panel_lang():
    return (get_language() or "fa")[:2]


@require_POST
def set_panel_language(request):
    """The language switch at the top of the panel; remembered in its own cookie."""
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("dashboard:home")
    response = redirect(target)
    lang = request.POST.get("language")
    if lang in PANEL_LANGUAGES:
        response.set_cookie(LANGUAGE_COOKIE, lang, max_age=60 * 60 * 24 * 365, path="/panel/",
                            samesite="Lax", secure=request.is_secure(), httponly=True)
    return response


class StaffAuthForm(AuthenticationForm):
    def clean(self):
        username = self.cleaned_data.get("username")
        if username and self.request is not None and seconds_locked(self.request, username):
            raise ValidationError("تلاش‌های ناموفق زیاد بود؛ چند دقیقه بعد دوباره امتحان کنید.", code="locked")
        return super().clean()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError("این حساب به پنل مدیریت دسترسی ندارد.", code="no_staff")


class PanelLogin(auth_views.LoginView):
    template_name = "dashboard/login.html"
    authentication_form = StaffAuthForm
    extra_context = {"panel_languages": [(c, TAB_LABELS[c]) for c in PANEL_LANGUAGES]}

    @property
    def redirect_authenticated_user(self):
        # Only staff may be sent on: a signed-in customer would bounce between here and the panel forever.
        return self.request.user.is_staff

    def get_success_url(self):
        return self.get_redirect_url() or reverse("dashboard:home")


@require_POST
def panel_logout(request):
    logout(request)
    return redirect("dashboard:login")


# ---------------------------------------------------------------- display helpers
def cell(obj, name):
    """(kind, text, raw) for one table cell."""
    try:
        f = obj._meta.get_field(name)
    except FieldDoesNotExist:
        f = None
    if f is not None and getattr(f, "choices", None):
        raw = getattr(obj, name)
        return ("badge", t(getattr(obj, f"get_{name}_display")()), raw)
    v = getattr(obj, name, None)
    if callable(v):
        v = v()
    if isinstance(v, FieldFile):
        return ("img", v.url, "") if v else ("text", "—", "")
    if isinstance(v, bool):
        return ("bool", "", v)
    if v is None or v == "":
        return ("text", "—", "")
    if isinstance(v, Decimal):
        s = f"{v:,.0f}" if v == v.to_integral() else f"{v:,.3f}".rstrip("0").rstrip(".")
        return ("text", s, "")
    if hasattr(v, "tzinfo") and hasattr(v, "hour"):
        return ("text", format_date(localtime(v), "Y/m/d H:i", panel_lang()), "")
    return ("text", str(v), "")


def header_for(model, col):
    name, label = col if isinstance(col, tuple) else (col, None)
    if label is None:
        try:
            label = str(model._meta.get_field(name).verbose_name)
        except FieldDoesNotExist:
            label = LABELS.get(name, name)
    plain = strip_language_note(label)
    return name, t(plain) + (label[len(plain):] if label.startswith(plain) else "")


def get_res(key) -> Resource:
    try:
        return REGISTRY[key]
    except KeyError:
        raise Http404


# ---------------------------------------------------------------- forms
class DateTimeLocal(forms.DateTimeInput):
    input_type = "datetime-local"


def use_media_widget(field):
    """Every file / image field shows its current file and a live preview of the newly chosen one."""
    if isinstance(field, forms.FileField) and not isinstance(field.widget, MediaInput):
        field.widget = MediaInput(kind="image" if isinstance(field, forms.ImageField) else "file")
        field.widget.is_required = field.required


class PanelForm(forms.ModelForm):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for name, f in self.fields.items():
            use_media_widget(f)
            w = f.widget
            if isinstance(w, MediaInput):
                pass
            elif isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "p-check"
            elif isinstance(w, forms.SelectMultiple):
                w.attrs["class"] = "p-input p-multi"
            elif isinstance(w, forms.FileInput):
                w.attrs["class"] = "p-file"
            else:
                w.attrs["class"] = "p-input"
            if isinstance(f, forms.DateTimeField):
                f.widget = DateTimeLocal(attrs={"class": "p-input"}, format="%Y-%m-%dT%H:%M")
                f.input_formats = ["%Y-%m-%dT%H:%M", *f.input_formats]
            if isinstance(f.widget, forms.Textarea):
                f.widget.attrs.setdefault("rows", 4)
            if name in ("head_code", "body_end_code", "description", "description_en", "description_ar", "content", "content_en", "content_ar"):
                f.widget.attrs.update(rows=10, dir="ltr", spellcheck="false")
            if name in ("url", "slug", "sku", "email", "phone", "key", "hex_code", "canonical_url", "accent_color"):
                f.widget.attrs["dir"] = "ltr"


def _plain_number(value):
    """Number inputs only accept "12.5"; some locales (Arabic) would otherwise write "12,5" and lose the value."""
    return None if value in (None, "") else str(value)


def localize_fields(form):
    """Panel language for labels/help/choices, and the language tab each translatable field belongs to."""
    names = set(form.fields)
    for name, field in form.fields.items():
        lang, base = split(name, names)
        field.panel_lang = lang
        if lang:
            # every tab uses the Persian field's label; the tab itself says which language it is
            source = form.fields.get(base) or form.fields.get(f"{base}_fa") or field
            field.label = strip_language_note(str(source.label))
            field.widget.attrs.setdefault("dir", "ltr" if lang == "en" else "rtl")
            field.widget.attrs.setdefault("lang", lang)
        elif isinstance(field.widget, (forms.TextInput, forms.Textarea)):
            field.widget.attrs.setdefault("dir", "auto")
    for field in form.fields.values():
        if isinstance(field.widget, forms.NumberInput):
            field.widget.format_value = _plain_number
    for field in form.fields.values():     # translated after the loop above, which reads the Persian labels
        if field.label:
            field.label = t(field.label)
        if field.help_text:
            field.help_text = t(field.help_text)
        if isinstance(field, forms.ChoiceField) and not isinstance(field, forms.ModelChoiceField):
            field.choices = [(value, t(label)) for value, label in field.choices]


def build_form(res, obj, user):
    fields = [f for _, fs in res.fieldsets for f in fs]
    base = modelform_factory(res.model, form=PanelForm, fields=fields)
    locked = tuple(res.locked(obj)) if res.locked else ()
    if not user.is_superuser:
        locked += tuple(res.superuser_fields)       # disabled: posted values are ignored

    class Form(base):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            for n in locked:
                if n in self.fields:
                    self.fields[n].disabled = True
            if res.hook:
                res.hook(self)
            localize_fields(self)
    return Form


def build_formset(inl):
    kw = {"formset": inl.formset} if inl.formset else {}
    FS = inlineformset_factory(_parent(inl), inl.model, fields=inl.fields, extra=inl.extra, can_delete=True, **kw)

    class Styled(FS):
        def add_fields(self, form, index):
            super().add_fields(form, index)
            for f in form.fields.values():
                use_media_widget(f)
                w = f.widget
                if isinstance(w, MediaInput):
                    continue
                if isinstance(w, forms.CheckboxInput):
                    w.attrs["class"] = "p-check"
                elif isinstance(w, forms.FileInput):
                    w.attrs["class"] = "p-file"
                elif not isinstance(w, forms.HiddenInput):
                    w.attrs["class"] = "p-input"
            localize_fields(form)
    return Styled


def _parent(inl):
    """The model on the other side of the inline's single FK to the parent (resolved lazily by registry order)."""
    from .registry import RESOURCES
    for r in RESOURCES:
        if inl in r.inlines:
            return r.model
    raise LookupError(inl)


# ---------------------------------------------------------------- views
@panel_required
def home(request):
    orders_res = REGISTRY["orders"]
    can_orders = can(request.user, orders_res, "view") or can(request.user, orders_res, "change")
    now = timezone.now()
    since = now - timedelta(days=30)
    live = Order.objects.exclude(status__in=Order.EXCLUDED_FROM_REVENUE)
    revenue = [{"text": format_money(r["total"], r["currency"], panel_lang()), "n": r["n"]}
               for r in live.filter(payment_status="paid", created_at__gte=since)
               .values("currency").annotate(total=Sum("total"), n=Count("id")).order_by("currency")]
    today = timezone.localdate()
    counts = {r["d"]: r["n"] for r in live.filter(created_at__date__gte=today - timedelta(days=13))
              .annotate(d=TruncDate("created_at")).values("d").annotate(n=Count("id"))}
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    peak = max([counts.get(d, 0) for d in days] + [1])
    chart = [{"label": format_date(d, "m/d", panel_lang()), "n": counts.get(d, 0), "h": round(counts.get(d, 0) / peak * 100)} for d in days]
    names = dict(Channel.choices)
    channels = [{"name": t(names.get(r["channel"], r["channel"] or "نامشخص")), "orders": r["orders"],
                 "revenue": format_money(r["revenue"], r["currency"], panel_lang())}
                for r in sales_by_channel(start=since.date())]
    tiles = [
        ("bi-hourglass-split", t("سفارش در انتظار"), Order.objects.filter(status="pending").count(), "orders"),
        ("bi-bag-heart", t("محصول فعال"), Product.objects.filter(is_active=True).count(), "products"),
        ("bi-journal-richtext", t("مقالهٔ منتشرشده"), Article.objects.published().count(), "articles"),
        ("bi-exclamation-triangle", t("ترکیب کم‌موجودی"), ProductVariant.objects.filter(is_active=True, stock__lte=3).count(), "products"),
        ("bi-chat-square-heart", t("نظر در انتظار تایید"), Review.objects.filter(status=Review.Status.PENDING).count(), "reviews"),
    ]
    recent = Order.objects.select_related("source")[:8]
    if not can_orders:      # revenue and customer names are not for every staff member
        tiles = [tile for tile in tiles if tile[3] != "orders"]
        revenue, chart, channels, recent = [], [], [], []
    return page(request, "dashboard/home.html", can_orders=can_orders, tiles=tiles, revenue=revenue, chart=chart, channels=channels,
                low=ProductVariant.objects.filter(is_active=True, stock__lte=3).select_related("product", "size", "color")[:8],
                recent=recent)


@panel_required
def stats(request):
    """Site visit report (page views, visitors, pages, sources, devices) in the Jalali calendar."""
    if not request.user.has_perm("analytics.view_pageview"):
        raise PermissionDenied
    try:
        days = int(request.GET.get("days", 30))
    except ValueError:
        days = 30
    if days not in {d for d, _ in RANGES}:
        days = 30
    report = build_report(days)
    lang = panel_lang()
    for s in report["series"]:
        s["label"] = format_date(s["day"], "j F", lang)
        s["short"] = format_date(s["day"], "j", lang)
    report["start_text"] = format_date(report["start"], "j F Y", lang)
    report["end_text"] = format_date(report["end"], "j F Y", lang)
    for group in ("sources", "devices", "browsers"):
        for row in report[group]:
            row["name"] = t(row["name"])
    calendar_note = {"fa": "تاریخ‌ها شمسی است", "ar": "تاریخ‌ها قمری است"}.get(lang, "تاریخ‌ها میلادی است")
    return page(request, "dashboard/stats.html", report=report, days=days, calendar_note=t(calendar_note),
                ranges=[(d, t(label)) for d, label in RANGES],
                label_every=max(1, len(report["series"]) // 14))


# ---------------------------------------------------------------- single sizes
@panel_required
def single_sizes(request):
    """Colours of products with only one size left (?sizes=2: two sizes). Each row opens its price form by AJAX."""
    from deals.single_sizes import SIZE_COUNTS, rows

    need(request.user, REGISTRY["products"], "view", "change")
    sizes = 2 if request.GET.get("sizes") == "2" else 1
    found = rows()
    return page(request, "dashboard/single_sizes.html", items=found[sizes], sizes=sizes,
                counts=[(n, len(found[n])) for n in SIZE_COUNTS])


@panel_required
def single_size_form(request, product_id, color_id):
    """The price form of one product + colour (color_id 0 = no colour), as an HTML fragment inside JSON."""
    from deals.models import SingleSizeOffer
    from deals.single_sizes import SingleSizePriceForm, find_row

    products = REGISTRY["products"]
    need(request.user, products, "view", "change")
    can_change = can(request.user, products, "change")
    color_id = color_id or None
    row = find_row(product_id, color_id)
    if row is None:
        raise Http404

    status, message = 200, ""
    form = None
    if request.method == "POST":
        if not can_change:
            raise PermissionDenied
        if request.POST.get("action") == "remove":
            SingleSizeOffer.objects.filter(product_id=product_id, color_id=color_id).delete()
            message = t("قیمت تک‌سایز حذف شد.")
            row = find_row(product_id, color_id)
        else:
            form = SingleSizePriceForm(row, request.POST)
            if form.is_valid():
                form.save()
                message = t("قیمت تک‌سایز ذخیره شد.")
                row = find_row(product_id, color_id)
                form = None
            else:
                status = 400
    form = form or SingleSizePriceForm(row)
    localize_fields(form)
    if form.is_bound:
        for name, errors in form.errors.items():
            form.errors[name] = form.error_class([t(e) for e in errors])
    html = render_to_string("dashboard/_single_size_form.html",
                            {"row": row, "form": form, "can_change": can_change, "message": message}, request=request)
    offer = row["offer"]
    return JsonResponse({
        "html": html,
        "price": f"{offer.price:,.0f}" if offer else "",
        "paused": row["paused"],
    }, status=status)


def product_share_text(request):
    """نام و لینک فارسی همهٔ محصولات فعال، برای فرستادن در واتساپ / تلگرام."""
    root = settings.SITE_URL.rstrip("/")
    if urlsplit(root).hostname in (None, "127.0.0.1", "localhost"):     # SITE_URL تنظیم نشده: دامنهٔ همین درخواست
        root = request.build_absolute_uri("/").rstrip("/")
    with translation.override("fa"):
        # uri_to_iri: آدرس فارسی خوانا بماند، نه %D9%BE...
        items = [f"{p.name}\n{root}{uri_to_iri(p.get_absolute_url())}"
                 for p in Product.objects.filter(is_active=True).only("name", "slug").order_by("-created_at")]
    return "\n\n".join(items), len(items)


@panel_required
def resource_list(request, key):
    res = get_res(key)
    need(request.user, res, "view", "change")
    if res.singleton:
        return redirect("dashboard:edit", key=key, pk=res.model.load().pk)
    qs = res.queryset()
    q = request.GET.get("q", "").strip()
    if q and res.search:
        cond = Q()
        for f in res.search:
            cond |= Q(**{f"{f}__icontains": q})
        qs = qs.filter(cond)
    filters = []
    for name in res.filters:
        f = res.model._meta.get_field(name)
        val = request.GET.get(f"f_{name}", "")
        if f.choices:
            opts = [(str(k), t(v)) for k, v in f.choices]
        elif f.get_internal_type() == "BooleanField":
            opts = [("1", t("بله")), ("0", t("خیر"))]
        else:
            opts = [(str(o.pk), str(o)) for o in f.related_model.objects.all()[:200]]
        if val:
            try:
                qs = qs.filter(**{name: (val == "1") if f.get_internal_type() == "BooleanField" else val})
            except (ValueError, ValidationError):
                val = ""        # a hand-edited address
        filters.append({"name": f"f_{name}", "label": t(f.verbose_name), "val": val, "opts": opts})
    qs = qs.distinct()
    pg = Paginator(qs, 25).get_page(request.GET.get("page"))
    cols = [header_for(res.model, c) for c in res.columns]
    # (kind, text, raw, column title): the title is what a phone shows beside each value
    rows = [{"obj": o, "cells": [(*cell(o, n), label) for n, label in cols],
             "quick": [(f, v, t(label), icon) for f, v, label, icon in res.quick if getattr(o, f) != v]} for o in pg]
    keep = "&".join(f"{k}={quote(v)}" for k, v in request.GET.items() if k != "page" and v)
    share_text, share_count = product_share_text(request) if res.model is Product else ("", 0)
    print_ids = ",".join(str(o.pk) for o in pg) if res.model is Order else ""   # "print this page's addresses"
    return page(request, "dashboard/list.html", res=res, print_ids=print_ids, cols=cols, rows=rows, pg=pg, q=q, filters=filters, keep=keep,
                can_add=res.can_add and can(request.user, res, "add"), share_text=share_text, share_count=share_count)


@panel_required
def order_labels(request, pk=None):
    """Printable 6x4 inch address labels: one order (pk) or several (?ids=1,2,3)."""
    res = REGISTRY["orders"]
    need(request.user, res, "view", "change")
    orders = res.queryset().prefetch_related("items")
    if pk is not None:
        orders = orders.filter(pk=pk)
    else:
        ids = [int(i) for i in request.GET.get("ids", "").split(",")[:MAX_LABELS] if i.strip().isdigit()]
        orders = orders.filter(pk__in=ids).order_by("created_at")
    orders = list(orders)
    if not orders:
        raise Http404
    return render(request, LABEL_TEMPLATE, {"title": "چاپ آدرس", **address_label_context(orders)})


@panel_required
def resource_edit(request, key, pk=None):
    res = get_res(key)
    creating = pk is None
    need(request.user, res, "add" if creating else "change")
    if creating:
        if not res.can_add:
            raise Http404
        obj = res.model(**(res.fixed or {}))
    else:
        obj = get_object_or_404(res.queryset(), pk=pk)
    Form = build_form(res, obj, request.user)
    posting = request.method == "POST"
    initial = res.initial(request) if (creating and res.initial) else None
    form = Form(request.POST if posting else None, request.FILES if posting else None, instance=obj, initial=initial)
    sets = [{"title": inl.title, "fs": build_formset(inl)(request.POST if posting else None, request.FILES if posting else None,
                                                          instance=form.instance, prefix=f"inl{i}")}
            for i, inl in enumerate(res.inlines)]
    if posting:
        ok = form.is_valid()
        ok_sets = all([s["fs"].is_valid() for s in sets])
        if ok and ok_sets:
            combos = None
            changed = list(form.changed_data) + [
                str(s["title"]) for s in sets if s["fs"].has_changed()]
            previous = {name: form.initial.get(name) or "" for name in form.changed_data
                        if name in res.superuser_fields}
            try:
                with transaction.atomic():
                    saved = form.save()
                    for s in sets:
                        s["fs"].instance = saved
                        s["fs"].save()
                    if res.model is Product:
                        # ticked sizes x colours become stock combinations automatically (stock 0)
                        combos = auto_variants(saved, form.cleaned_data.get("sizes", []), form.cleaned_data.get("colors", []),
                                               form.initial.get("sizes", []), form.initial.get("colors", []))
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                if creating or changed:
                    audit.record(request.user, saved, audit.ADDITION if creating else audit.CHANGE,
                                 () if creating else changed, previous)
                messages.success(request, t("ذخیره شد."))
                if combos and combos["kept"]:
                    messages.warning(request, t("{n} ترکیب از سایز/رنگ حذف‌شده هنوز موجودی دارد و نگه داشته شد؛ موجودی‌شان را صفر کنید تا حذف شوند.").format(n=combos["kept"]))
                if combos and combos["created"]:
                    messages.info(request, t("{n} ترکیب جدید رنگ/سایز با موجودی ۰ ساخته شد؛ تعداد هر ترکیب را وارد کنید.").format(n=combos["created"]))
                    return redirect("dashboard:edit", key=key, pk=saved.pk)
                if res.singleton:
                    return redirect("dashboard:edit", key=key, pk=saved.pk)
                return redirect("dashboard:list", key=key)
        else:
            messages.error(request, t("فرم خطا دارد؛ موارد قرمز را اصلاح کنید."))

    # a language tab with an error is flagged, and the first such tab is opened
    bad = {getattr(form.fields.get(n), "panel_lang", None) for n in form.errors} if posting else set()
    if posting:
        for s in sets:
            for row in s["fs"].forms:
                bad |= {getattr(row.fields.get(n), "panel_lang", None) for n in row.errors}
    # one tab per fieldset (fields + their translations), then one tab per inline table
    sections = []
    for i, s in enumerate(arrange_sections(res.fieldsets)):
        names = list(s["shared"]) + [n for _, ns in s["langs"] for n in ns]
        title = t(s["title"])
        sections.append({
            "id": f"s{i}", "icon": section_icon(s["title"]), "title": title, "short": short_title(title),
            "errors": sum(len(form[n].errors) for n in names) if posting else 0,
            "lang_first": s["lang_first"],
            "shared": [form[n] for n in s["shared"]],
            "langs": [{"code": c, "label": TAB_LABELS[c], "fields": [form[n] for n in ns]} for c, ns in s["langs"]],
        })
    for i, s in enumerate(sets):
        raw = s["title"]
        s["title"] = t(raw)
        s["id"] = f"i{i}"
        s["icon"] = section_icon(raw)
        s["short"] = short_title(s["title"])
        s["errors"] = (sum(len(errs) for row in s["fs"].forms for errs in row.errors.values()) + len(s["fs"].non_form_errors())) if posting else 0
    stabs = [{k: s[k] for k in ("id", "icon", "title", "short", "errors")} for s in (*sections, *sets)]
    active_section = next((s["id"] for s in stabs if s["errors"]), stabs[0]["id"] if stabs else "")
    has_tabs = any(s["langs"] for s in sections) or any(f.panel_lang for s in sets for f in s["fs"].empty_form.fields.values())
    tabs = [{"code": c, "label": TAB_LABELS[c], "bad": c in bad} for c in TAB_LANGS] if has_tabs else []
    active_tab = next((c for c in TAB_LANGS if c in bad), TAB_LANGS[0])
    info = [{"title": t(title), "rows": [(header_for(res.model, n)[1], cell(obj, n)) for n in fs]}
            for title, fs in res.info] if not creating else []
    tables = []
    if not creating:
        for title, rel, cols in res.info_tables:
            rm = getattr(obj, rel).model
            hs = [header_for(rm, c) for c in cols]
            tables.append({"title": t(title), "heads": [h for _, h in hs],
                           "rows": [[cell(o, n) for n, _ in hs] for o in getattr(obj, rel).all()]})
    return page(request, "dashboard/form.html", res=res, obj=obj, creating=creating, form=form, sections=sections,
                sets=sets, stabs=stabs, active_section=active_section, info=info, tables=tables, tabs=tabs,
                active_tab=active_tab, can_delete=res.can_delete and not creating and can(request.user, res, "delete"))


@panel_required
def resource_delete(request, key, pk):
    res = get_res(key)
    need(request.user, res, "delete")
    if not res.can_delete:
        raise Http404
    obj = get_object_or_404(res.queryset(), pk=pk)
    if request.method == "POST":
        try:
            with transaction.atomic():
                audit.record(request.user, obj, audit.DELETION)    # before delete() clears the pk
                obj.delete()
        except (ProtectedError, RestrictedError):
            messages.error(request, t("این مورد جای دیگری استفاده شده و حذف نمی‌شود."))
            return redirect("dashboard:edit", key=key, pk=pk)
        messages.success(request, t("حذف شد."))
        return redirect("dashboard:list", key=key)
    return page(request, "dashboard/delete.html", res=res, obj=obj)


@panel_required
@require_POST
def resource_quick(request, key, pk, field, value):
    """One-click status change from the list (e.g. approve / reject a review)."""
    res = get_res(key)
    need(request.user, res, "change")
    if (field, value) not in {(f, v) for f, v, _l, _i in res.quick}:
        raise Http404
    obj = get_object_or_404(res.queryset(), pk=pk)
    setattr(obj, field, value)
    obj.save()
    audit.record(request.user, obj, audit.CHANGE, [field])
    messages.success(request, t("وضعیت تغییر کرد."))
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("dashboard:list", args=[key])
    return redirect(target)
