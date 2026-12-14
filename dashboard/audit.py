"""Who changed what in the panel, kept in Django's admin log (read-only view for superusers in /admin/)."""
import json

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry  # noqa: F401  (re-exported flags)
from django.contrib.contenttypes.models import ContentType


def record(user, obj, flag, changed=(), previous=None, pk=None):
    """
    `changed`: names of the changed fields (values are never logged, they may be secrets).
    `previous`: {field: old value} only for fields where the old text must be recoverable (custom site code).
    """
    message = []
    if changed:
        message.append({"changed": {"fields": list(changed)}})
    if previous:
        message.append({"previous": previous})
    LogEntry.objects.create(
        user_id=user.pk,
        content_type_id=ContentType.objects.get_for_model(obj, for_concrete_model=False).pk,
        object_id=str(pk or obj.pk),
        object_repr=str(obj)[:200],
        action_flag=flag,
        change_message=json.dumps(message, ensure_ascii=False),
    )
