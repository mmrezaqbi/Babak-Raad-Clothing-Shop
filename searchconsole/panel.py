"""(English, Arabic) of every Persian text of the screen; the Persian text is the key (see dashboard/panel_i18n.py)."""

TEXTS = {
    "گزارش سئو": ("SEO report", "تقرير السيو"),
    "صفحه‌ها": ("Pages", "الصفحات"), "کلمات کلیدی": ("Keywords", "الكلمات المفتاحية"),
    "افت رتبه": ("Ranking drops", "تراجع الترتيب"), "بدون نمایش": ("No impressions", "بلا ظهور"),
    "خطاهای ایندکس": ("Index problems", "مشاكل الفهرسة"), "نقشهٔ سایت": ("Sitemaps", "خرائط الموقع"),
    "کلیک": ("Clicks", "النقرات"), "نمایش": ("Impressions", "مرات الظهور"),
    "نرخ کلیک": ("CTR", "نسبة النقر"), "رتبه": ("Position", "الترتيب"), "میانگین رتبه": ("Average position", "متوسط الترتيب"),
    "{n} روز": ("{n} days", "{n} يومًا"),
    "{start} تا {end}": ("{start} to {end}", "من {start} إلى {end}"),
    "آخرین دریافت از گوگل": ("Last download from Google", "آخر جلب من جوجل"),
    "آخرین دریافت کامل انجام نشد:": ("The last download did not complete:", "لم يكتمل آخر جلب:"),
    "اتصال به Search Console هنوز تنظیم نشده است.": (
        "The Search Console connection is not set up yet.", "لم يُضبط الاتصال بـ Search Console بعد."),
    "مقدارهای GSC_SITE_URL و GSC_CREDENTIALS_FILE را در فایل .env سرور قرار دهید (راهنما در README).": (
        "Set GSC_SITE_URL and GSC_CREDENTIALS_FILE in the server's .env file (see the README).",
        "اضبط GSC_SITE_URL و GSC_CREDENTIALS_FILE في ملف ‎.env على الخادم (انظر README)."),
    "هنوز داده‌ای دریافت نشده است. این فرمان را روی سرور اجرا کنید:": (
        "No data yet. Run this command on the server:", "لا توجد بيانات بعد. شغّل هذا الأمر على الخادم:"),
    "{n}٪ نسبت به دورهٔ قبل": ("{n}% vs the previous period", "{n}% مقارنة بالفترة السابقة"),
    "دورهٔ قبل داده‌ای ندارد": ("No data for the previous period", "لا بيانات للفترة السابقة"),
    "دورهٔ قبل: {n}": ("Previous period: {n}", "الفترة السابقة: {n}"),
    "روند روزانه": ("Daily trend", "الاتجاه اليومي"),
    "{label}: {clicks} کلیک، {impressions} نمایش": (
        "{label}: {clicks} clicks, {impressions} impressions", "{label}: {clicks} نقرة، {impressions} ظهور"),
    "مرتب‌سازی:": ("Sort:", "الترتيب حسب:"),
    "آدرس": ("Address", "العنوان"), "عبارت": ("Query", "العبارة"),
    "رتبهٔ قبل": ("Position before", "الترتيب السابق"), "رتبهٔ فعلی": ("Position now", "الترتيب الحالي"),
    "تغییر": ("Change", "التغير"), "کلیک قبل": ("Clicks before", "النقرات السابقة"),
    "صفحه‌هایی که میانگین رتبه‌شان دست‌کم {n} پله بدتر شده و در هر دو دوره حداقل {m} بار دیده شده‌اند.": (
        "Pages whose average position got at least {n} places worse, seen at least {m} times in both periods.",
        "صفحات تراجع متوسط ترتيبها {n} مراكز على الأقل وظهرت {m} مرات على الأقل في الفترتين."),
    "{n} آدرس از {total} آدرسِ نقشهٔ سایت در این بازه هیچ نمایشی نداشته‌اند.": (
        "{n} of the {total} sitemap addresses had no impressions in this period.",
        "{n} من أصل {total} عنوانًا في خريطة الموقع لم تظهر في هذه الفترة."),
    "هیچ آدرسی با داده‌های گوگل تطبیق ندارد. مطمئن شوید SITE_URL با دامنهٔ ثبت‌شده در Search Console یکی است (https و www).": (
        "No address matches Google's data. Check that SITE_URL is the same site as the Search Console property (https, www).",
        "لا يطابق أي عنوان بيانات جوجل. تأكد أن SITE_URL هو نفس الموقع المسجل في Search Console (https و www)."),
    "بررسی‌شده: {checked} · ایندکس‌شده: {indexed}": (
        "Checked: {checked} · indexed: {indexed}", "تم فحص: {checked} · مفهرس: {indexed}"),
    "وضعیت": ("Status", "الحالة"), "توضیح گوگل": ("Google's explanation", "توضيح جوجل"),
    "آخرین خزش": ("Last crawl", "آخر زحف"),
    "خطا": ("Error", "خطأ"), "ایندکس نشده": ("Not indexed", "غير مفهرس"), "نیازمند بررسی": ("Needs a look", "يحتاج مراجعة"),
    "مشکلی در آدرس‌های بررسی‌شده پیدا نشد.": ("No problem among the checked addresses.", "لا مشاكل في العناوين المفحوصة."),
    "هنوز هیچ آدرسی بررسی نشده است.": ("No address has been checked yet.", "لم يُفحص أي عنوان بعد."),
    "canonical انتخابی گوگل متفاوت است": ("Google chose another canonical", "اختار جوجل عنوانًا أساسيًا مختلفًا"),
    "canonical سایت": ("Site's canonical", "العنوان الأساسي للموقع"), "canonical گوگل": ("Google's canonical", "العنوان الأساسي لدى جوجل"),
    "هیچ نقشهٔ سایتی در Search Console ثبت نشده است. این آدرس را ثبت کنید:": (
        "No sitemap is submitted in Search Console. Submit this address:",
        "لا توجد خريطة موقع مرسلة في Search Console. أرسل هذا العنوان:"),
    "آخرین ارسال": ("Last submitted", "آخر إرسال"), "آخرین دانلود گوگل": ("Last read by Google", "آخر قراءة من جوجل"),
    "تعداد آدرس": ("Addresses", "العناوين"), "خطاها": ("Errors", "الأخطاء"), "هشدارها": ("Warnings", "التحذيرات"),
    "در انتظار پردازش": ("Pending", "قيد المعالجة"), "دارای خطا": ("Has errors", "به أخطاء"),
    "دارای هشدار": ("Has warnings", "به تحذيرات"), "سالم": ("Healthy", "سليم"),
    "تاریخ‌ها به وقت گوگل (اقیانوس آرام) است و داده‌های چند روز آخر معمولاً دیرتر می‌رسد.": (
        "Dates are Google's (Pacific time); the last few days usually arrive later.",
        "التواريخ بتوقيت جوجل (المحيط الهادئ)، وتصل بيانات الأيام الأخيرة متأخرة عادةً."),
}
