"""Abstract base models every feature module builds on."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.errors import Conflict


class BaseModel(models.Model):
    """Adds a public UUID, who/when columns and an optimistic-locking version."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True

    def save_versioned(self, expected_version: int, update_fields: list[str]) -> None:
        """Save only if nobody else saved since `expected_version` was read.

        Raises Conflict (HTTP 409) when the row changed in between.
        """
        fields = {name: getattr(self, name) for name in update_fields}
        fields["version"] = expected_version + 1
        fields["updated_at"] = timezone.now()
        if "updated_by_id" not in fields and self.updated_by_id is not None:
            fields["updated_by_id"] = self.updated_by_id
        changed = (
            type(self)._base_manager.filter(pk=self.pk, version=expected_version).update(**fields)
        )
        if changed == 0:
            raise Conflict(
                "This record was changed by someone else. Reload it and try again.",
                code="stale_version",
            )
        self.version = expected_version + 1
        self.updated_at = fields["updated_at"]


class ActiveManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class SoftDeleteModel(BaseModel):
    """Rows are hidden, never removed. `objects` hides deleted rows; `all_objects` shows all."""

    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = ActiveManager()
    all_objects = models.Manager()  # noqa: DJ012

    class Meta:
        abstract = True

    def soft_delete(self, user=None) -> None:
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.updated_by = user
        self.save(update_fields=["is_deleted", "deleted_at", "updated_by", "updated_at"])

    def restore(self, user=None) -> None:
        self.is_deleted = False
        self.deleted_at = None
        self.updated_by = user
        self.save(update_fields=["is_deleted", "deleted_at", "updated_by", "updated_at"])
