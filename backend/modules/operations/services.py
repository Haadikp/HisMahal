"""M14 services: audit log queries and retention."""

from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.db.models import Q
from django.utils import timezone

from core import files
from core.models import AuditEvent, NotificationOutbox
from modules.identity.models import UserSession
from modules.reports.models import ReportJob


def audit_queryset(
    *, user=None, table=None, record_id=None, action=None, date_from=None, date_to=None, q=None
):
    qs = AuditEvent.objects.select_related("actor").order_by("-at", "-id")
    if user:
        qs = qs.filter(Q(actor__username__iexact=user) | Q(actor__public_id__iexact=user))
    if table:
        qs = qs.filter(table=table)
    if record_id:
        qs = qs.filter(record_id=record_id)
    if action:
        qs = qs.filter(action=action)
    if date_from:
        qs = qs.filter(at__date__gte=date_from)
    if date_to:
        qs = qs.filter(at__date__lte=date_to)
    if q:
        qs = qs.filter(note__icontains=q)
    return qs


def audit_row(e: AuditEvent) -> dict:
    return {
        "id": e.id,
        "at": e.at,
        "actor": e.actor.get_username() if e.actor else "",
        "action": e.action,
        "table": e.table,
        "record_id": e.record_id,
        "old_values": e.old_values,
        "new_values": e.new_values,
        "note": e.note,
        "ip": e.ip,
        "request_id": e.request_id,
    }


def audit_tables() -> list[str]:
    return list(AuditEvent.objects.order_by("table").values_list("table", flat=True).distinct())


def retention_sweep(now=None) -> dict[str, int]:
    """Delete data past its retention period (FR-14.4). The audit log and the books are never
    deleted; see docs/m14-operations.md for the full schedule."""
    now = now or timezone.now()
    out: dict[str, int] = {}
    out["sessions"] = Session.objects.filter(expire_date__lt=now).delete()[0]
    out["user_sessions"] = UserSession.objects.filter(
        Q(revoked_at__lt=now - timedelta(days=settings.RETENTION_SESSION_DAYS))
        | Q(last_seen_at__lt=now - timedelta(days=settings.RETENTION_SESSION_DAYS))
    ).delete()[0]
    out["outbox"] = NotificationOutbox.objects.filter(
        status__in=["sent", "failed"],
        created_at__lt=now - timedelta(days=settings.RETENTION_OUTBOX_DAYS),
    ).delete()[0]
    # Background report downloads: the file and the job go after 7 days.
    old_jobs = ReportJob.objects.filter(
        created_at__lt=now - timedelta(days=settings.RETENTION_REPORT_JOB_DAYS)
    ).select_related("file")
    count = 0
    for job in old_jobs:
        stored = job.file
        job.delete()
        if stored is not None:
            files.absolute_path(stored).unlink(missing_ok=True)
            stored.delete()
        count += 1
    out["report_jobs"] = count
    return out
