from django import template
from django.utils import timezone

from .. import calendars

register = template.Library()


@register.filter
def local_date(value, fmt=calendars.DEFAULT_FORMAT):
    """{{ obj.created_at|local_date:"j F Y" }} -> Jalali (fa), Gregorian (en) or Hijri (ar) date."""
    return calendars.format_date(value, fmt)


@register.simple_tag
def today_local(fmt="l j F Y"):
    """{% today_local "l j F Y" %} -> today's date in the calendar of the active language."""
    return calendars.format_date(timezone.localtime(), fmt)


@register.simple_tag
def calendar_name():
    """'jalali' | 'gregorian' | 'hijri' for the active language."""
    return calendars.calendar_for()
