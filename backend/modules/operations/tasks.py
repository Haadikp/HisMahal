"""Scheduled jobs for M14."""

import logging

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from . import backups, notify, services

logger = logging.getLogger(__name__)


@shared_task
def deliver_outbox() -> int:
    return notify.deliver_due()


@shared_task
def retention_sweep() -> dict[str, int]:
    result = services.retention_sweep()
    logger.info("retention_sweep", extra=result)
    return result


@shared_task
def check_backups() -> bool:
    """Email every active Super Admin when the last good backup is over 26 hours old.
    One email per day at most (the outbox key includes the date)."""
    if not backups.is_stale():
        return False
    last = backups.last_ok_at()
    when = f"{timezone.localtime(last):%d-%m-%Y %H:%M}" if last else "never"
    today = timezone.localdate().isoformat()
    admins = get_user_model().objects.filter(is_superuser=True, is_active=True).exclude(email="")
    for admin in admins:
        notify.enqueue(
            "email",
            admin.email,
            "backup_stale",
            {"last_ok": when},
            key=f"backup-stale:{admin.pk}:{today}",
        )
    logger.warning("backup_stale")
    return True
