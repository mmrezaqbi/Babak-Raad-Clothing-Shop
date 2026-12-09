from django.core.management.base import BaseCommand

from dashboard.models import Announcement, FooterColumn, MenuItem, SiteSettings, SocialLink

HEADER = [  # (fa, en, ar, url, active)
    ("خانه", "Home", "الرئيسية", "home", True),
    ("مقالات", "Articles", "المقالات", "article_list", True),
    ("درباره ما", "About", "من نحن", "about", True),
    ("دسته‌بندی‌ها", "Categories", "الفئات", "#", False),
    ("سبد خرید", "Cart", "السلة", "cart:detail", True),
    ("پرداخت", "Checkout", "الدفع", "orders:checkout", True),
    ("تماس با ما", "Contact", "اتصل بنا", "#", False),
]
FOOTER = {
    ("فروشگاه", "Shop", "المتجر"): [("تازه‌ها", "New Arrivals", "وصل حديثاً"), ("پرفروش‌ها", "Bestsellers", "الأكثر مبيعاً"),
                                   ("تخفیف‌ها", "Sale", "تخفيضات")],
    ("پشتیبانی", "Support", "الدعم"): [("مرکز راهنما", "Help Center", "مركز المساعدة"),
                                      ("ارسال و تحویل", "Shipping Info", "معلومات الشحن"),
                                      ("مرجوعی", "Returns and Exchanges", "الإرجاع والاستبدال")],
}
LEGAL = [("قوانین", "Terms", "الشروط"), ("حریم خصوصی", "Privacy", "الخصوصية")]
ANN = [("🚚 ارسال رایگان برای سفارش‌های واجد شرایط", "🚚 Free shipping on qualifying orders", "🚚 شحن مجاني للطلبات المؤهلة"),
       ("💰 ضمانت بازگشت وجه", "💰 Money back guarantee", "💰 ضمان استرداد الأموال")]
SOCIAL = ["instagram", "telegram", "whatsapp", "youtube"]


class Command(BaseCommand):
    help = "Fill the panel tables with starter header/footer content (only on empty tables)."

    def handle(self, *args, **opts):
        SiteSettings.load()
        if not MenuItem.objects.exists():
            for i, (fa, en, ar, url, on) in enumerate(HEADER):
                MenuItem.objects.create(place="header", title_fa=fa, title_en=en, title_ar=ar, url=url, order=i, is_active=on)
            for i, ((fa, en, ar), links) in enumerate(FOOTER.items()):
                col = FooterColumn.objects.create(title_fa=fa, title_en=en, title_ar=ar, order=i)
                for j, (lf, le, la) in enumerate(links):
                    MenuItem.objects.create(place="footer", column=col, title_fa=lf, title_en=le, title_ar=la,
                                            url="#", order=j, is_active=False)
            for i, (fa, en, ar) in enumerate(LEGAL):
                MenuItem.objects.create(place="legal", title_fa=fa, title_en=en, title_ar=ar, url="#", order=i, is_active=False)
        if not Announcement.objects.exists():
            for i, (fa, en, ar) in enumerate(ANN):
                Announcement.objects.create(text_fa=fa, text_en=en, text_ar=ar, order=i)
        if not SocialLink.objects.exists():
            for i, p in enumerate(SOCIAL):
                SocialLink.objects.create(platform=p, url="https://example.com/", order=i, is_active=False)
        self.stdout.write(self.style.SUCCESS("پنل با داده‌های اولیه پر شد. لینک‌های غیرفعال را ویرایش و فعال کنید."))