"""HTTP API for M10: dashboard statement and the report catalogue, as JSON, CSV, Excel or PDF."""

from datetime import date
from typing import Literal
from uuid import UUID

from django.http import HttpRequest
from django.utils import timezone
from ninja import Query, Router, Schema

from core.errors import NotFound, ValidationFailed
from core.permissions import require
from modules.families.models import Family, Member
from modules.identity.access import has_field_group
from modules.organisation.services import get_profile

from . import services
from .table import Table, to_csv, to_pdf, to_xlsx

router = Router(tags=["reports"])

Format = Literal["json", "csv", "xlsx", "pdf"]

FINANCIAL = {
    "income-expenditure",
    "receipts-payments",
    "trial-balance",
    "cash-book",
    "bank-book",
    "head-ledger",
    "committee-statement",
}
PEOPLE = {"family-list", "member-list"}


class ReportFilters(Schema):
    format: Format = "json"
    fy: UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    as_on: date | None = None
    sub_committee_id: UUID | None = None
    bank_account_id: UUID | None = None
    head_id: UUID | None = None
    area_id: UUID | None = None
    status: str | None = None


def _render(request: HttpRequest, table: Table, fmt: str):
    if fmt == "json":
        return table.as_json()
    if fmt == "csv":
        return to_csv(table)
    if fmt == "xlsx":
        return to_xlsx(table)
    return to_pdf(table, mahal=get_profile(), user=request.user)


def _period(f: ReportFilters) -> tuple[date, date]:
    """Missing dates default to the financial year (to today, if the year is still running)."""
    if f.date_from and f.date_to:
        return f.date_from, f.date_to
    today = timezone.localdate()
    fy = services.fy_for(f.fy)
    start = f.date_from or fy.start_date
    end = f.date_to or min(fy.end_date, max(today, start))
    return start, end


def _status(value: str | None, choices) -> str | None:
    if value and value not in choices.values:
        raise ValidationFailed(fields={"status": ["Choose a valid status."]})
    return value or None


@router.get("/dashboard/consolidated")
def dashboard_consolidated(request: HttpRequest, fy: UUID | None = None, format: Format = "json"):
    """FR-10.1: income and expense per sub-committee for the previous and current year and
    month. Only the user's sub-committees are included."""
    require(request, "dashboard", "view")
    if format != "json":
        require(request, "reports", "export")
    table = services.consolidated(services.fy_for(fy), timezone.localdate())
    return _render(request, table, format)


@router.get("/reports/{name}")
def report(request: HttpRequest, name: str, f: Query[ReportFilters]):
    if name not in FINANCIAL | PEOPLE:
        raise NotFound("No such report.")
    require(request, "reports", "view")
    if name in PEOPLE:
        # Family and member lists hold personal data: they also need the families right.
        require(request, "families", "export" if f.format != "json" else "view")
    elif f.format != "json":
        require(request, "reports", "export")

    sc = f.sub_committee_id
    table: Table
    if name == "trial-balance":
        table = services.trial_balance(f.as_on or timezone.localdate(), sc)
    elif name in PEOPLE:
        contact = has_field_group(request.user, "member_contact")
        if name == "family-list":
            table = services.family_list(
                f.area_id, _status(f.status, Family.Status), contact=contact
            )
        else:
            table = services.member_list(
                f.area_id, _status(f.status, Member.Status), contact=contact
            )
    else:
        start, end = _period(f)
        if name == "income-expenditure":
            table = services.income_expense(start, end, sc)
        elif name == "receipts-payments":
            table = services.receipts_payments(start, end, sc)
        elif name == "cash-book":
            table = services.cash_book(start, end, sc)
        elif name == "bank-book":
            table = services.bank_book(start, end, f.bank_account_id)
        elif name == "head-ledger":
            table = services.head_ledger(start, end, f.head_id, sc)
        else:
            table = services.committee_statement(start, end)
    return _render(request, table, f.format)
