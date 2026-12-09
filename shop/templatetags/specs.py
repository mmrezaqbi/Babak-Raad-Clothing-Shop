from django import template

from ..models import SPEC_KEYS, spec_label

register = template.Library()


@register.simple_tag
def spec_keys():
    """Keys of every product specification, in display order (for the compare table)."""
    return SPEC_KEYS


@register.simple_tag
def spec_label_for(key):
    """{% spec_label_for key %} -> heading of the specification in the active language."""
    return spec_label(key)


@register.filter
def spec_value(product, key):
    """{{ product|spec_value:key }} -> the specification as text ('' when not filled in)."""
    return product.spec_value(key)
