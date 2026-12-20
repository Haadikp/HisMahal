"""HTTP API for M14: audit log viewer and backups."""

from datetime import date, datetime
from typing import Any

from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.pagination import paginate

from core import audit
from core.csvexport import csv_response
from core.errors import Forbidden
from core.pagination import PagePagination
from core.permissions import require

from . import backups, services

router = Router(tags=["operations"])

MAX_EXPORT_ROWS = 100_000


class AuditFilters(Schema):
    user: str | None = None
    table: str | None = None
    record_id: str | None = None
    action: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    q: str | None = None


class AuditOut(Schema):
    id: int
    at: datetime
    actor: str
    action: str
    table: str
    record_id: str
    old_values: Any
    new_values: Any
    note: str
    ip: str | None
    request_id: str


class AuditPagination(PagePagination):
    def paginate_queryset(self, queryset, pagination, request=None, **params):
        out = super().paginate_queryset(queryset, pagination, request=request, **params)
        out["items"] = [services.audit_row(e) for e in out["items"]]
        return out


def _filters(f: AuditFilters) -> dict:
    return {k: (v.strip() if isinstance(v, str) else v) or None for k, v in f.dict().items()}


@router.get("/audit-events", response=list[AuditOut])
@paginate(AuditPagination)
def list_audit_events(request: HttpRequest, filters: Query[AuditFilters]):
    """FR-14.1. The log is append-only: there is no endpoint to change or delete it."""
    require(request, "audit_log", "view")
    return services.audit_queryset(**_filters(filters))


@router.get("/audit-events/tables", response=list[str])
def audit_tables(request: HttpRequest):
    require(request, "audit_log", "view")
    return services.audit_tables()


@router.get("/audit-events/export.csv")
def export_audit_events(request: HttpRequest, filters: Query[AuditFilters]):
    require(request, "audit_log", "export")
    qs = services.audit_queryset(**_filters(filters))[:MAX_EXPORT_ROWS]
    audit.record("export", table="audit_events", note="audit log CSV export")
    header = ["When", "User", "Action", "Table", "Record", "Old values", "New values", "Note", "IP"]
    rows = (
        [
            r["at"].isoformat(),
            r["actor"],
            r["action"],
            r["table"],
            r["record_id"],
            "" if r["old_values"] is None else str(r["old_values"]),
            "" if r["new_values"] is None else str(r["new_values"]),
            r["note"],
            r["ip"] or "",
        ]
        for r in (services.audit_row(e) for e in qs.iterator())
    )
    return csv_response("audit-log.csv", header, rows)


class BackupFile(Schema):
    tier: str
    name: str
    size: int
    modified_at: datetime


class BackupStatus(Schema):
    configured: bool
    last: dict | None
    last_ok: dict | None
    files: list[BackupFile]
    pending: int
    stale: bool


@router.get("/backups", response=BackupStatus)
def backup_status(request: HttpRequest):
    require(request, "backup", "view")
    return backups.status()


class BackupRequested(Schema):
    request_id: str


@router.post("/backups", response={202: BackupRequested})
def request_backup(request: HttpRequest):
    """On-demand backup: Super Admin only, whatever the role matrix says (FR-14.2)."""
    if not request.user.is_superuser:
        raise Forbidden("Only a Super Admin can start a backup.")
    request_id = backups.request_backup()
    audit.record("other", table="backups", record_id=request_id, note="backup requested")
    return 202, {"request_id": request_id}
