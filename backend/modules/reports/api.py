"""HTTP API for M10: dashboard statement and the report catalogue, as JSON, CSV, Excel or PDF.
CSV and Excel downloads over 5,000 rows are built in the background (FR-10.4)."""

from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from ninja import Query, Router, Schema

from core import audit, files
from core.errors import NotFound
from core.permissions import require
from modules.organisation.services import get_profile

from . import services, tasks
from .models import ReportJob
from .runner import FINANCIAL, PEOPLE, Format, ReportFilters, build
from .table import MAX_SYNC_ROWS, Table, to_csv, to_pdf, to_xlsx

router = Router(tags=["reports"])


def _render(request: HttpRequest, table: Table, fmt: str):
    if fmt == "json":
        return table.as_json()
    audit.record("export", table="reports", note=f"{table.title} ({fmt})"[:500])
    if fmt == "csv":
        return to_csv(table)
    if fmt == "xlsx":
        return to_xlsx(table)
    return to_pdf(table, mahal=get_profile(), user=request.user)


@router.get("/dashboard/consolidated")
def dashboard_consolidated(request: HttpRequest, fy: UUID | None = None, format: Format = "json"):
    """FR-10.1: income and expense per sub-committee for the previous and current year and
    month. Only the user's sub-committees are included."""
    require(request, "dashboard", "view")
    if format != "json":
        require(request, "reports", "export")
    table = services.consolidated(services.fy_for(fy), timezone.localdate())
    return _render(request, table, format)


def _check(request: HttpRequest, name: str, fmt: str) -> None:
    if name not in FINANCIAL | PEOPLE:
        raise NotFound("No such report.")
    require(request, "reports", "view")
    if name in PEOPLE:
        # Family and member lists hold personal data: they also need the families right.
        require(request, "families", "export" if fmt != "json" else "view")
    elif fmt != "json":
        require(request, "reports", "export")


class JobOut(Schema):
    id: UUID
    name: str
    format: str
    status: str
    row_count: int
    error: str
    created_at: datetime
    finished_at: datetime | None


def _job_out(job: ReportJob) -> dict:
    return {
        "id": job.public_id,
        "name": job.name,
        "format": job.format,
        "status": job.status,
        "row_count": job.row_count,
        "error": job.error,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
    }


@router.get("/reports/{name}")
def report(request: HttpRequest, name: str, f: Query[ReportFilters]):
    _check(request, name, f.format)
    table = build(name, f, request.user)
    if f.format in ("csv", "xlsx") and len(table.rows) > MAX_SYNC_ROWS:
        job = ReportJob.objects.create(
            user_id=_user_id(request),
            name=name,
            format=f.format,
            params=f.model_dump(mode="json", exclude={"format"}),
            row_count=len(table.rows),
        )
        audit.record("export", table="reports", record_id=job.public_id, note=f"{name} (queued)")
        transaction.on_commit(lambda: tasks.build_report.delay(job.pk))
        return JsonResponse(JobOut(**_job_out(job)).model_dump(mode="json"), status=202)
    return _render(request, table, f.format)


def _user_id(request: HttpRequest) -> int:
    # Every endpoint here requires a signed-in user (django_auth), so pk is set.
    return int(request.user.pk or 0)


def _own_job(request: HttpRequest, public_id: UUID) -> ReportJob:
    job = ReportJob.objects.filter(public_id=public_id, user_id=_user_id(request)).first()
    if job is None:
        raise NotFound()
    return job


@router.get("/report-jobs/{public_id}", response=JobOut)
def report_job(request: HttpRequest, public_id: UUID):
    """Status of a background download. Only the user who asked for it can see it."""
    return _job_out(_own_job(request, public_id))


@router.get("/report-jobs/{public_id}/download")
def report_job_download(request: HttpRequest, public_id: UUID):
    job = _own_job(request, public_id)
    # Rights are checked again: they may have been taken away since the job was queued.
    _check(request, job.name, job.format)
    if job.status != ReportJob.Status.DONE or job.file is None:
        raise NotFound("The file is not ready.")
    return files.serve(job.file)
