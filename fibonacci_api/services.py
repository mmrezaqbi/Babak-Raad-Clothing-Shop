"""اعمال موجودی انبار Fibonacci روی ترکیب‌های رنگ/سایز سایت.

قانون مهم: سایت هنگام ثبت سفارش موجودی را رزرو می‌کند، ولی انبار هنوز آن خروج را ثبت نکرده است.
پس:   موجودی سایت = موجودی انبار − تعداد سفارش‌های باز (در انتظار / در حال پردازش)
وقتی سفارش «ارسال شده» شد، خروج آن باید در Fibonacci ثبت شود.
"""
import re
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from orders.models import Order, OrderItem
from shop.models import Color, Product, ProductVariant, Size

MAX_ITEMS = 500
MAX_STOCK = 1_000_000
MAX_REPORTED = 100
OPEN_STATUSES = (Order.Status.PENDING, Order.Status.PROCESSING)

_TRANSLATE = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يىك‌", "01234567890123456789ییک ")
_HEX = re.compile(r"#[0-9A-Fa-f]{6}")


class PayloadError(ValueError):
    pass


def norm(value):
    """مقایسه‌ی بدون حساسیت به ي/ی، ك/ک، ارقام فارسی، نیم‌فاصله و حروف بزرگ/کوچک."""
    return " ".join(str(value or "").translate(_TRANSLATE).split()).casefold()


# ---------------------------------------------------------------------------
# اعتبارسنجی ورودی
# ---------------------------------------------------------------------------
def _text(item, key, limit, required=True):
    value = item.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise PayloadError(f"«{key}» باید متن باشد.")
    value = value.strip()
    if required and not value:
        raise PayloadError(f"«{key}» خالی است.")
    if len(value) > limit:
        raise PayloadError(f"«{key}» بلندتر از {limit} نویسه است.")
    return value


def _number(item, key, maximum, default=None):
    value = item.get(key, default)
    if type(value) is not int or not 0 <= value <= maximum:
        raise PayloadError(f"«{key}» باید عدد صحیح بین ۰ تا {maximum} باشد.")
    return value


def clean_items(raw):
    if not isinstance(raw, list) or not raw:
        raise PayloadError("فهرست کالاها خالی است.")
    if len(raw) > MAX_ITEMS:
        raise PayloadError(f"حداکثر {MAX_ITEMS} قلم در هر درخواست.")
    items, seen = [], set()
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise PayloadError(f"ردیف {index} نامعتبر است.")
        try:
            row = {
                "product_sku": _text(item, "product_sku", 50),
                "product_name": _text(item, "product_name", 200),
                "sku": _text(item, "sku", 80, required=False),
                "color": _text(item, "color", 50),
                "color_hex": _text(item, "color_hex", 7, required=False),
                "size": _text(item, "size", 20),
                "size_order": _number(item, "size_order", 32767, 0),
                "stock": _number(item, "stock", MAX_STOCK),
                "price": _number(item, "price", 9_999_999_999, 0),
                "active": item.get("active", True) is True,
            }
        except PayloadError as exc:
            raise PayloadError(f"ردیف {index}: {exc}") from None
        key = (norm(row["product_sku"]), norm(row["color"]), norm(row["size"]))
        if key in seen:
            raise PayloadError(f"ردیف {index}: ترکیب تکراری است.")
        seen.add(key)
        items.append(row)
    return items


# ---------------------------------------------------------------------------
# اعمال
# ---------------------------------------------------------------------------
class _Catalog:
    """تطبیق کالاها. باید داخل transaction.atomic ساخته شود."""

    def __init__(self, items):
        self.products = {}
        for pk, sku in Product.objects.exclude(sku=None).values_list("pk", "sku"):
            self.products.setdefault(norm(sku), []).append(pk)
        self.by_variant_sku = {
            norm(sku): product_id
            for sku, product_id in ProductVariant.objects.exclude(sku=None).values_list("sku", "product_id")
        }
        self.colors = {norm(c.name): c for c in Color.objects.all()}
        self.sizes = {norm(s.name): s for s in Size.objects.all()}

        ids = {pk for item in items for pk in [self.product_id(item)] if pk}
        # قفل ردیف‌ها: سفارش هم‌زمان منتظر می‌ماند و موجودی دوبار فروخته نمی‌شود
        variants = list(ProductVariant.objects.select_for_update().filter(product_id__in=ids).order_by("pk"))
        self.variants = {}
        for v in variants:
            self.variants.setdefault(v.product_id, []).append(v)
        # رزروها بعد از قفل خوانده می‌شوند
        self.reserved = dict(
            OrderItem.objects.filter(variant_id__in=[v.pk for v in variants], order__status__in=OPEN_STATUSES)
            .values_list("variant_id").annotate(n=Sum("quantity")))

    def product_id(self, item):
        found = self.products.get(norm(item["product_sku"]))
        if found:
            return found[0] if len(found) == 1 else None
        return self.by_variant_sku.get(norm(item["sku"])) if item["sku"] else None

    def variant(self, product_id, item):
        variants = self.variants.get(product_id, [])
        if item["sku"]:
            for v in variants:
                if v.sku and norm(v.sku) == norm(item["sku"]):
                    return v
        color, size = self.colors.get(norm(item["color"])), self.sizes.get(norm(item["size"]))
        if color and size:
            return next((v for v in variants if v.color_id == color.pk and v.size_id == size.pk), None)
        return None

    def color(self, item):
        key = norm(item["color"])
        if key not in self.colors:
            hex_code = item["color_hex"] if _HEX.fullmatch(item["color_hex"]) else ""
            self.colors[key] = Color.objects.create(name=item["color"], hex_code=hex_code)
        return self.colors[key]

    def size(self, item):
        key = norm(item["size"])
        if key not in self.sizes:
            self.sizes[key] = Size.objects.create(name=item["size"], order=item["size_order"])
        return self.sizes[key]

    def free_sku(self, sku):
        """SKU ترکیب، فقط اگر جا شود و تکراری نباشد."""
        if sku and len(sku) <= 64 and norm(sku) not in self.by_variant_sku:
            return sku
        return None


def _describe(item, reason):
    return {"sku": item["product_sku"], "product": item["product_name"],
            "color": item["color"], "size": item["size"], "reason": reason}


def apply_stock(items, *, create_missing=False, dry_run=False):
    report = {"received": len(items), "updated": 0, "unchanged": 0, "created_products": 0,
              "created_variants": 0, "reserved_adjusted": 0, "unmatched_count": 0,
              "unmatched": [], "shortfalls": []}

    def unmatched(item, reason):
        report["unmatched_count"] += 1
        if len(report["unmatched"]) < MAX_REPORTED:
            report["unmatched"].append(_describe(item, reason))

    with transaction.atomic():
        catalog = _Catalog(items)
        touched = set()
        for item in items:
            product_id = catalog.product_id(item)
            if product_id is None:
                if len(catalog.products.get(norm(item["product_sku"]), [])) > 1:
                    unmatched(item, "کد محصول در سایت تکراری است")
                    continue
                if not (create_missing and item["active"]):
                    unmatched(item, "محصول با این کد در سایت نیست")
                    continue
                if len(item["product_sku"]) > 64:
                    unmatched(item, "کد محصول بیش از حد بلند است")
                    continue
                # غیرفعال ساخته می‌شود تا بعد از افزودن عکس و بررسی قیمت منتشر شود
                product = Product.objects.create(
                    name=item["product_name"], sku=item["product_sku"],
                    price=Decimal(item["price"]), is_active=False)
                product_id = product.pk
                catalog.products[norm(item["product_sku"])] = [product_id]
                report["created_products"] += 1

            variant = catalog.variant(product_id, item)
            if variant is None:
                existing = catalog.variants.get(product_id, [])
                if not (create_missing and item["active"]):
                    unmatched(item, "این رنگ/سایز برای محصول در سایت تعریف نشده است")
                    continue
                if any(v.color_id is None or v.size_id is None for v in existing):
                    unmatched(item, "ساختار رنگ/سایز این محصول در سایت متفاوت است")
                    continue
                variant = ProductVariant.objects.create(
                    product_id=product_id, color=catalog.color(item), size=catalog.size(item),
                    stock=item["stock"], sku=catalog.free_sku(item["sku"]))
                catalog.variants.setdefault(product_id, []).append(variant)
                if variant.sku:
                    catalog.by_variant_sku[norm(variant.sku)] = product_id
                touched.add(variant.pk)
                report["created_variants"] += 1
                continue

            if variant.pk in touched:
                unmatched(item, "دو ردیف انبار به یک ترکیب سایت می‌رسند")
                continue
            touched.add(variant.pk)

            physical = item["stock"] if item["active"] else 0
            reserved = catalog.reserved.get(variant.pk, 0)
            target = max(0, physical - reserved)
            if reserved:
                report["reserved_adjusted"] += 1
            if reserved > physical and len(report["shortfalls"]) < MAX_REPORTED:
                report["shortfalls"].append({**_describe(item, ""), "stock": physical, "reserved": reserved})

            changes = {}
            if variant.stock != target:
                changes["stock"] = target
            sku = None if variant.sku else catalog.free_sku(item["sku"])
            if sku:
                changes["sku"] = sku
                catalog.by_variant_sku[norm(sku)] = product_id
            if changes:
                ProductVariant.objects.filter(pk=variant.pk).update(**changes)
            report["updated" if "stock" in changes else "unchanged"] += 1

        if dry_run:
            transaction.set_rollback(True)
    return report
