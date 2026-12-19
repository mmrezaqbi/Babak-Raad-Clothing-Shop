"""Panel sections of the SMS panel (see dashboard/registry.py) and the texts of the "send SMS" screen."""


def resources(Resource):
    from .forms import protect_password
    from .models import SmsMessage, SmsSettings, SmsTemplate

    return [
        Resource("sms-settings", SmsSettings, "تنظیمات پنل پیامک", "bi-gear", columns=(), singleton=True,
                 can_add=False, can_delete=False, superuser_only=True, hook=protect_password,
                 fieldsets=(("اتصال به ملی‌پیامک", ("enabled", "username", "password", "sender")),
                            ("اعلان به مدیر", ("admin_phone",)))),
        Resource("sms-templates", SmsTemplate, "قالب پیامک‌ها", "bi-card-text",
                 columns=("event", "is_active", ("short_text", "متن پیامک")), filters=("is_active",),
                 can_add=False, can_delete=False, locked=lambda obj: ("event",),
                 fieldsets=(("قالب پیامک", ("event", "is_active", "text", "body_id")),)),
        Resource("sms-log", SmsMessage, "گزارش پیامک‌ها", "bi-chat-left-text", select=("order",),
                 columns=("to", "kind", "event", "status", "created_at"), search=("to", "text"),
                 filters=("status", "kind", "event"), can_add=False, can_delete=False,
                 info=(("جزئیات", ("to", "text", "kind", "event", "status", "error", "provider_id", "order",
                                   "created_at", "sent_at")),)),
    ]


TEXTS = {
    "پیامک": ("SMS", "الرسائل القصيرة"),
    "ارسال پیامک": ("Send SMS", "إرسال رسالة"),
    "تنظیمات پنل پیامک": ("SMS panel settings", "إعدادات لوحة الرسائل"),
    "قالب پیامک‌ها": ("SMS templates", "قوالب الرسائل"),
    "گزارش پیامک‌ها": ("SMS log", "سجل الرسائل"),
    "اتصال به ملی‌پیامک": ("Melipayamak connection", "الاتصال بملي بيامك"),
    "اعلان به مدیر": ("Manager alerts", "إشعارات المدير"),
    "قالب پیامک": ("SMS template", "قالب الرسالة"),
    "جزئیات": ("Details", "التفاصيل"),
    "ارسال پیامک فعال باشد": ("Sending enabled", "تفعيل الإرسال"),
    "نام کاربری پنل ملی‌پیامک": ("Melipayamak username", "اسم مستخدم ملي بيامك"),
    "رمز عبور پنل (یا کلید وب‌سرویس)": ("Panel password (or web service key)", "كلمة المرور (أو مفتاح الخدمة)"),
    "شمارهٔ خط ارسال": ("Sender line number", "رقم خط الإرسال"),
    "موبایل مدیر برای اعلان سفارش جدید": ("Manager mobile for new-order alerts", "جوال المدير لإشعار الطلب الجديد"),
    "رویداد": ("Event", "الحدث"), "متن پیامک": ("Message text", "نص الرسالة"),
    "کد قالب (bodyId) خط خدماتی": ("Shared-line template code (bodyId)", "رمز القالب (bodyId)"),
    "ثبت سفارش": ("Order placed", "تسجيل الطلب"), "پرداخت موفق": ("Payment received", "تم الدفع"),
    "در حال پردازش": ("Processing", "قيد المعالجة"), "ارسال سفارش": ("Order shipped", "شحن الطلب"),
    "تحویل سفارش": ("Order delivered", "تسليم الطلب"), "لغو سفارش": ("Order cancelled", "إلغاء الطلب"),
    "اعلان سفارش جدید به مدیر": ("New-order alert to manager", "إشعار طلب جديد للمدير"),
    "گیرنده": ("Recipient", "المستلم"), "متن": ("Text", "النص"), "نوع": ("Type", "النوع"),
    "خودکار (رویداد سفارش)": ("Automatic (order event)", "تلقائي (حدث الطلب)"), "دستی": ("Manual", "يدوي"),
    "در صف ارسال": ("Queued", "في الانتظار"), "در حال ارسال": ("Sending", "قيد الإرسال"),
    "ارسال شد": ("Sent", "تم الإرسال"), "ارسال نشد": ("Not sent", "لم يُرسل"),
    "شناسهٔ پیگیری ملی‌پیامک": ("Melipayamak tracking id", "معرّف التتبع"),
    "خطا": ("Error", "خطأ"), "زمان ارسال": ("Sent at", "وقت الإرسال"),
    "ارسال‌کننده": ("Sent by", "المرسل"),
    "گیرندگان": ("Recipients", "المستلمون"),
    "وضعیت اتصال": ("Connection", "الاتصال"), "فعال و آماده": ("Active and ready", "نشط وجاهز"),
    "خاموش است": ("Switched off", "متوقف"), "اطلاعات اتصال کامل نیست": ("Connection details incomplete", "بيانات الاتصال ناقصة"),
    "نمایش اعتبار": ("Show credit", "عرض الرصيد"), "اعتبار پنل: {n}": ("Panel credit: {n}", "رصيد اللوحة: {n}"),
    "ارسال": ("Send", "إرسال"),
    "هر شماره در یک خط (یا با ویرگول جدا کنید). فقط موبایل ایرانی.": (
        "One number per line (or separated by commas). Iranian mobiles only.", "رقم في كل سطر (أو افصل بفواصل). جوالات إيرانية فقط."),
    "{n} پیامک در صف ارسال قرار گرفت.": ("{n} message(s) queued.", "تمت إضافة {n} رسالة إلى قائمة الإرسال."),
    "پیامک‌های ناموفق": ("Failed messages", "الرسائل الفاشلة"), "ارسال دوباره": ("Send again", "إعادة الإرسال"),
    "ارسال دوبارهٔ ناموفق‌های ۲۴ ساعت اخیر": ("Retry failures of the last 24 hours", "إعادة إرسال الفاشلة خلال 24 ساعة"),
    "{n} پیامک دوباره به صف رفت.": ("{n} message(s) queued again.", "أُعيدت {n} رسالة إلى القائمة."),
    "آخرین پیامک‌ها": ("Latest messages", "آخر الرسائل"), "همهٔ گزارش‌ها": ("Full log", "السجل الكامل"),
    "هنوز پیامکی ثبت نشده است.": ("No messages yet.", "لا رسائل بعد."),
    "ابتدا اتصال به ملی‌پیامک را در «تنظیمات پنل پیامک» کامل و فعال کنید.": (
        "First complete and enable the connection in “SMS panel settings”.", "أكمل الاتصال وفعّله أولاً من «إعدادات لوحة الرسائل»."),
    "فرم خطا دارد؛ موارد قرمز را اصلاح کنید.": ("The form has errors.", "النموذج به أخطاء."),
}
