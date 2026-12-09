from django import template

from ..panel_i18n import t

register = template.Library()


@register.filter
def pt(value):
    """{{ "ذخیره"|pt }} : the text in the panel's language."""
    return t(value)


@register.simple_tag
def ptf(text, **kwargs):
    """{% ptf "صفحهٔ {n}" n=3 %} : translate, then fill in the placeholders."""
    return t(text).format(**kwargs)
