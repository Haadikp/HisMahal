"""Builds a report from its name and filters, for the API and for background jobs."""

from datetime import date
from typing import Literal
from uuid import UUID

from django.utils import timezone
from ninja import Schema

from core.errors import ValidationFailed
from modules.families.models import Family, Member
from modules.identity.access import has_field_group

from . import services
from .table import Table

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


def build(name: str, f: ReportFilters, user) -> Table:
    """Callers check permissions first; the sub-committee scope must already be set."""
    sc = f.sub_committee_id
    if name == "trial-balance":
        return services.trial_balance(f.as_on or timezone.localdate(), sc)
    if name in PEOPLE:
        contact = has_field_group(user, "member_contact")
        if name == "family-list":
            return services.family_list(
                f.area_id, _status(f.status, Family.Status), contact=contact
            )
        return services.member_list(f.area_id, _status(f.status, Member.Status), contact=contact)
    start, end = _period(f)
    if name == "income-expenditure":
        return services.income_expense(start, end, sc)
    if name == "receipts-payments":
        return services.receipts_payments(start, end, sc)
    if name == "cash-book":
        return services.cash_book(start, end, sc)
    if name == "bank-book":
        return services.bank_book(start, end, f.bank_account_id)
    if name == "head-ledger":
        return services.head_ledger(start, end, f.head_id, sc)
    return services.committee_statement(start, end)
