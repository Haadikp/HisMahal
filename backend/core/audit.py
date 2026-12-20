"""Audit trail: who did what, when, with old and new values. Sensitive values are masked."""

from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import models

from core.context import get_context
from core.models import AuditEvent

MASK = "***"


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, models.Model):
        return str(value.pk)
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [_jsonable(v) for v in value]
    return value


def mask(values: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if values is None:
        return None
    masked_names = {n.lower() for n in settings.AUDIT_MASKED_FIELDS}
    out: dict[str, Any] = {}
    for key, value in values.items():
        if any(name in key.lower() for name in masked_names):
            out[key] = MASK
        else:
            out[key] = _jsonable(value)
    return out


def snapshot(instance: models.Model, fields: Iterable[str] | None = None) -> dict[str, Any]:
    """Return {field: value} for the concrete fields of a model instance."""
    names = (
        list(fields) if fields is not None else [f.attname for f in instance._meta.concrete_fields]
    )
    return {name: getattr(instance, name) for name in names}


def diff(old: Mapping[str, Any], new: Mapping[str, Any]) -> tuple[dict, dict]:
    """Keep only the keys whose value changed."""
    keys = [k for k in new if old.get(k) != new.get(k)]
    return {k: old.get(k) for k in keys}, {k: new.get(k) for k in keys}


def record(
    action: str,
    *,
    table: str,
    record_id: Any = "",
    old: Mapping[str, Any] | None = None,
    new: Mapping[str, Any] | None = None,
    note: str = "",
    actor_id: int | None = None,
) -> AuditEvent:
    """Write one audit event. Call inside the same transaction as the change it describes."""
    ctx = get_context()
    return AuditEvent.objects.create(
        action=action,
        table=table,
        record_id=str(record_id),
        old_values=mask(old),
        new_values=mask(new),
        note=note[:500],
        actor_id=actor_id if actor_id is not None else ctx.user_id,
        ip=ctx.ip,
        request_id=ctx.request_id,
    )


def record_model_change(
    action: str, instance: models.Model, old: Mapping[str, Any] | None = None, note: str = ""
) -> AuditEvent:
    new = snapshot(instance)
    if old is not None and action == AuditEvent.Action.UPDATE:
        old, new = diff(old, new)
    return record(
        action,
        table=instance._meta.db_table,
        record_id=getattr(instance, "public_id", instance.pk),
        old=old,
        new=new,
        note=note,
    )
