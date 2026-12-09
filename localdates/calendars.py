"""
Calendars of the site, chosen by the active language (no third-party packages needed):

    fa -> Jalali (شمسی)      en -> Gregorian (میلادی)      ar -> Hijri (قمری)

The Jalali conversion is the usual 33-year arithmetic algorithm. The Hijri conversion is the
*tabular civil* Islamic calendar, so it can differ by one day from the moon-sighting based
Umm al-Qura / official calendars.
"""
from datetime import date, datetime
from math import ceil

from django.utils import dateformat, timezone, translation

JALALI_MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
                 "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")
HIJRI_MONTHS = ("محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
                "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة")
# Python's date.weekday(): Monday = 0
WEEKDAYS = {
    "fa": ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"),
    "ar": ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"),
}
CALENDAR_OF = {"fa": "jalali", "ar": "hijri"}      # every other language: gregorian
DEFAULT_FORMAT = "j F Y"


def calendar_for(lang=None):
    lang = (lang or translation.get_language() or "fa")[:2]
    return CALENDAR_OF.get(lang, "gregorian")


# ---------------------------------------------------------------------------
# Conversions: each returns (year, month, day)
# ---------------------------------------------------------------------------
def to_jalali(d):
    gy, gm, gd = d.year, d.month, d.day
    cumulative = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400
            + gd + cumulative[gm - 1])
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


def _hijri_to_jdn(y, m, d):
    return d + ceil(29.5 * (m - 1)) + (y - 1) * 354 + (3 + 11 * y) // 30 + 1948440 - 1


def to_hijri(d):
    jdn = d.toordinal() + 1721425            # Julian day number of the (proleptic Gregorian) date
    y = (30 * (jdn - 1948440) + 10646) // 10631
    m = min(12, ceil((jdn - (29 + _hijri_to_jdn(y, 1, 1))) / 29.5) + 1)
    return y, m, jdn - _hijri_to_jdn(y, m, 1) + 1


def to_calendar(d, lang=None):
    """(calendar, (year, month, day)) of a date in the calendar of the language."""
    cal = calendar_for(lang)
    if cal == "jalali":
        return cal, to_jalali(d)
    if cal == "hijri":
        return cal, to_hijri(d)
    return cal, (d.year, d.month, d.day)


# ---------------------------------------------------------------------------
# Formatting (Django `date` format letters)
# ---------------------------------------------------------------------------
def _as_date(value):
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value, value.date()
    if isinstance(value, date):
        return value, value
    return None, None


def format_date(value, fmt=DEFAULT_FORMAT, lang=None):
    """
    Format a date / datetime in the calendar of `lang` (default: the active language).
    Gregorian goes straight to Django's own formatter. For Jalali / Hijri the date letters
    Y y m n d j F M l D are converted; every other letter (H i s A ...) is passed on to Django.
    """
    if value in (None, ""):
        return ""
    original, day = _as_date(value)
    if day is None:
        return str(value)
    lang = (lang or translation.get_language() or "fa")[:2]
    cal, (y, m, d) = to_calendar(day, lang)
    if cal == "gregorian":
        return dateformat.format(original, fmt)

    months = JALALI_MONTHS if cal == "jalali" else HIJRI_MONTHS
    names = WEEKDAYS[lang]
    pieces = {
        "Y": f"{y:04d}", "y": f"{y % 100:02d}", "m": f"{m:02d}", "n": str(m),
        "d": f"{d:02d}", "j": str(d), "F": months[m - 1], "M": months[m - 1],
        "l": names[day.weekday()], "D": names[day.weekday()],
    }
    out, escaped = [], False
    for ch in fmt:
        if escaped:
            out.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch in pieces:
            out.append(pieces[ch])
        elif ch.isalpha():
            try:
                out.append(dateformat.format(original, ch))
            except (AttributeError, TypeError, ValueError):   # time letter on a plain date
                out.append("")
        else:
            out.append(ch)
    return "".join(out)
