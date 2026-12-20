"""Builds a report from its name and filters, for the API and for background jobs."""

from datetime import date
from typing import Literal
from uuid import UUID

from django.utils import timezone
from ninja import Schema
from pydantic import Field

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
    # Member list only (FR-4.5): the same filters as Member Search.
    gender: str | None = None
    age_min: int | None = Field(None, ge=0, le=130)
    age_max: int | None = Field(None, ge=0, le=130)
    education_level_id: UUID | None = None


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
        if f.gender and f.gender not in Member.Gender.values:
            raise ValidationFailed(fields={"gender": ["Choose a valid gender."]})
        if f.age_min is not None and f.age_max is not None and f.age_min > f.age_max:
            raise ValidationFailed(fields={"age_max": ["Must be at least the minimum age."]})
        return services.member_list(
            f.area_id,
            _status(f.status, Member.Status),
            contact=contact,
            gender=f.gender or None,
            age_min=f.age_min,
            age_max=f.age_max,
            education_level_id=f.education_level_id,
        )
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
