from datetime import date, datetime, timezone as dt_timezone

from django.template import Context, Template
from django.test import SimpleTestCase
from django.utils import translation

from .calendars import calendar_for, format_date, to_hijri, to_jalali


class ConversionTests(SimpleTestCase):
    def test_jalali(self):
        self.assertEqual(to_jalali(date(2024, 3, 20)), (1403, 1, 1))
        self.assertEqual(to_jalali(date(2025, 3, 20)), (1403, 12, 30))     # 1403 is a leap year
        self.assertEqual(to_jalali(date(2025, 3, 21)), (1404, 1, 1))
        self.assertEqual(to_jalali(date(2026, 3, 21)), (1405, 1, 1))
        self.assertEqual(to_jalali(date(2000, 1, 1)), (1378, 10, 11))

    def test_hijri(self):
        self.assertEqual(to_hijri(date(2000, 1, 1)), (1420, 9, 24))
        self.assertEqual(to_hijri(date(622, 7, 19)), (1, 1, 1))

    def test_calendar_follows_language(self):
        self.assertEqual([calendar_for(l) for l in ("fa", "en", "ar")], ["jalali", "gregorian", "hijri"])


class FormatTests(SimpleTestCase):
    day = datetime(2026, 12, 3, 14, 5, tzinfo=dt_timezone.utc)

    def test_each_language(self):
        with translation.override("fa"):
            self.assertEqual(format_date(self.day, "j F Y"), "12 آذر 1405")
            self.assertEqual(format_date(self.day, "Y/m/d H:i"), "1405/09/12 14:05")
            self.assertEqual(format_date(self.day, "l"), "پنجشنبه")
        with translation.override("en"):
            self.assertEqual(format_date(self.day, "j F Y"), "3 December 2026")
        with translation.override("ar"):
            self.assertEqual(format_date(self.day, "j F Y"), "22 جمادى الآخرة 1448")

    def test_plain_date_and_empty(self):
        with translation.override("fa"):
            self.assertEqual(format_date(date(2026, 3, 21), "Y/m/d"), "1405/01/01")
            self.assertEqual(format_date(None), "")

    def test_filter_and_tag(self):
        tpl = Template('{% load local_dates %}{{ d|local_date:"Y/m/d" }}|{% today_local "Y" %}')
        with translation.override("fa"):
            out = tpl.render(Context({"d": self.day}))
        self.assertTrue(out.startswith("1405/09/12|14"))
