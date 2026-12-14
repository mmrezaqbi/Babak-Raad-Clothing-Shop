"""The two panel sections: redirect rules and the 404 report (see dashboard/registry.py)."""


def resources(Resource):
    from .models import NotFound, Redirect

    return [
        Resource("redirects", Redirect, "ریدایرکت‌ها", "bi-signpost-2",
                 columns=("old_path", "new_path", "status_code", "is_active", "automatic", "hits"),
                 search=("old_path", "new_path"), filters=("status_code", "is_active", "automatic"),
                 fieldsets=(("ریدایرکت", ("old_path", "new_path", "status_code", "is_active")),),
                 # "create redirect" in the 404 report opens the new form with the address filled in
                 initial=lambda request: {"old_path": request.GET.get("old", "")[:500]}),
        Resource("not-found", NotFound, "خطاهای 404", "bi-question-octagon",
                 columns=("path", "hits", "referrer", "last_seen"), search=("path", "referrer"), can_add=False,
                 info=(("جزئیات", ("path", "hits", "referrer", "last_seen")),)),
    ]


TEXTS = {
    "سئو": ("SEO", "السيو"),
    "ریدایرکت‌ها": ("Redirects", "إعادة التوجيه"), "ریدایرکت": ("Redirect", "إعادة توجيه"),
    "خطاهای 404": ("404 errors", "أخطاء 404"), "جزئیات": ("Details", "التفاصيل"),
    "آدرس قدیمی": ("Old address", "العنوان القديم"), "آدرس جدید": ("New address", "العنوان الجديد"),
    "نوع ریدایرکت": ("Redirect type", "نوع إعادة التوجيه"),
    "دائمی (301)": ("Permanent (301)", "دائم (301)"), "موقت (302)": ("Temporary (302)", "مؤقت (302)"),
    "خودکار": ("Automatic", "تلقائي"), "تعداد استفاده": ("Times used", "مرات الاستخدام"),
    "آدرس پیدانشده": ("Missing address", "العنوان المفقود"), "دفعات": ("Times", "المرات"),
    "آخرین صفحهٔ ارجاع‌دهنده": ("Last referrer", "آخر صفحة محيلة"), "آخرین بازدید": ("Last seen", "آخر زيارة"),
    "ساخت ریدایرکت": ("Create redirect", "إنشاء إعادة توجيه"),
    "مثل /fa/product/love-tracksuit/ — بدون پیشوند زبان (/product/...) برای هر سه زبان اعمال می‌شود.": (
        "E.g. /fa/product/love-tracksuit/ — without a language prefix (/product/...) it applies to all languages.",
        "مثل /fa/product/love-tracksuit/ — دون بادئة اللغة (/product/...) يُطبَّق على كل اللغات."),
    "آدرس داخلی (/product/new-name/) یا آدرس کامل سایت دیگر (https://...).": (
        "A local address (/product/new-name/) or the full address of another site (https://...).",
        "عنوان داخلي (/product/new-name/) أو عنوان كامل لموقع آخر (https://...)."),
    "آدرس معتبر نیست.": ("Invalid address.", "العنوان غير صالح."),
    "آدرس قدیمی باید از همین سایت باشد.": ("The old address must be on this site.", "يجب أن يكون العنوان القديم من هذا الموقع."),
    "برای صفحهٔ اصلی و بخش‌های داخلی سایت نمی‌توان ریدایرکت ساخت.": (
        "The home page and internal areas cannot be redirected.", "لا يمكن إعادة توجيه الصفحة الرئيسية أو الأقسام الداخلية."),
    "این ریدایرکت حلقه می‌سازد (آدرس جدید دوباره به آدرس قدیمی برمی‌گردد).": (
        "This redirect makes a loop (the new address leads back to the old one).",
        "تُنشئ إعادة التوجيه هذه حلقة (العنوان الجديد يعود إلى القديم)."),
}
