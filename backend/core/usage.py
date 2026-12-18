"""How many live records point at a row. Used to refuse deleting masters that are in use
(BR-9): the database also blocks it with PROTECT foreign keys, this gives a friendly count."""

from django.db import models


def usage_counts(instance: models.Model) -> dict[str, int]:
    """{verbose name of referring model: count} for referrers that are not soft-deleted."""
    counts: dict[str, int] = {}
    for rel in instance._meta.related_objects:
        if not (rel.one_to_many or rel.one_to_one) or rel.field.model is instance.__class__:
            continue
        model = rel.related_model
        qs = model._base_manager.filter(**{rel.field.name: instance})
        if any(f.name == "is_deleted" for f in model._meta.concrete_fields):
            qs = qs.filter(is_deleted=False)
        n = qs.count()
        if n:
            label = str(model._meta.verbose_name_plural)
            counts[label] = counts.get(label, 0) + n
    return counts


def describe_usage(instance: models.Model) -> str | None:
    counts = usage_counts(instance)
    if not counts:
        return None
    parts = ", ".join(f"{n} {label}" for label, n in counts.items())
    return f"In use by {parts}. Deactivate it instead."
