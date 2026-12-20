"""Background report builds (FR-10.4)."""

import logging

from celery import shared_task
from django.utils import timezone

from core import files
from core.context import RequestContext, reset_context, set_context
from core.scoping import use_scope
from modules.identity.access import scope_for_user

from . import runner
from .models import ReportJob
from .table import XLSX_TYPE, csv_file, xlsx_file

logger = logging.getLogger(__name__)


@shared_task(acks_late=True)
def build_report(job_id: int) -> str:
    job = ReportJob.objects.select_related("user").filter(pk=job_id, status="queued").first()
    if job is None:
        return "skipped"
    job.status = ReportJob.Status.RUNNING
    job.save(update_fields=["status"])
    token = set_context(RequestContext(user_id=job.user_id))
    try:
        # The job runs with the scope the user has NOW, not when they asked.
        with use_scope(scope_for_user(job.user)):
            table = runner.build(job.name, runner.ReportFilters(**job.params), job.user)
            if job.format == "csv":
                data, ctype, ext = csv_file(table), "text/csv", ".csv"
            else:
                data, ctype, ext = xlsx_file(table), XLSX_TYPE, ".xlsx"
            job.file = files.store_generated(
                data,
                name=f"{table.filename}{ext}",
                content_type=ctype,
                extension=ext,
                user=job.user,
            )
            job.row_count = len(table.rows)
            job.status = ReportJob.Status.DONE
    except Exception as exc:
        logger.exception("report_job_failed", extra={"job": job.pk})
        job.status = ReportJob.Status.FAILED
        job.error = getattr(exc, "message", "") or "The report could not be built."
    finally:
        reset_context(token)
    job.finished_at = timezone.now()
    job.save()
    return job.status
