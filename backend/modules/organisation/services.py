"""Business rules for the organisation module. API views stay thin and call these."""

import calendar
import logging
from collections.abc import Callable
from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from core import audit, numbering
from core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from core.models import NotificationOutbox

from .models import FinancialYear, MahalProfile, NumberingFormat, PeriodLock, SubCommittee

logger = logging.getLogger("mm.organisation")

# Other modules register "is this sub-committee in use?" checks (e.g. M7 vouchers).
_usage_checks: list[Callable[[SubCommittee], str | None]] = []


def register_subcommittee_usage_check(check: Callable[[SubCommittee], str | None]) -> None:
    _usage_checks.append(check)


# ---------------------------------------------------------------- mahal profile


def get_profile() -> MahalProfile:
    profile, _ = MahalProfile.objects.get_or_create(
        id=1, defaults={"name": "Mahal", "fy_start_month": 4}
    )
    return profile


@transaction.atomic
def update_profile(data: dict, *, user, expected_version: int) -> MahalProfile:
    profile = MahalProfile.objects.select_for_update().get(pk=get_profile().pk)
    old = audit.snapshot(profile, data.keys())
    for key, value in data.items():
        setattr(profile, key, value)
    profile.updated_by = user
    profile.save_versioned(expected_version, [*data.keys(), "updated_by_id"])
    audit.record("update", table="mahal_profile", record_id=1, old=old, new=data)
    return profile


# ---------------------------------------------------------------- sub-committees


@transaction.atomic
def create_subcommittee(data: dict, *, user) -> SubCommittee:
    try:
        with transaction.atomic():
            sc = SubCommittee.objects.create(**data, created_by=user, updated_by=user)
    except IntegrityError as exc:
        raise Conflict(
            "A sub-committee with this name or code already exists.", code="duplicate"
        ) from exc
    audit.record_model_change("create", sc)
    return sc


@transaction.atomic
def update_subcommittee(
    sc: SubCommittee, data: dict, *, user, expected_version: int
) -> SubCommittee:
    old = audit.snapshot(sc, data.keys())
    for key, value in data.items():
        setattr(sc, key, value)
    sc.updated_by = user
    try:
        with transaction.atomic():
            sc.save_versioned(expected_version, [*data.keys(), "updated_by_id"])
    except IntegrityError as exc:
        raise Conflict(
            "A sub-committee with this name or code already exists.", code="duplicate"
        ) from exc
    audit.record("update", table="sub_committees", record_id=sc.public_id, old=old, new=data)
    return sc


@transaction.atomic
def delete_subcommittee(sc: SubCommittee, *, user) -> None:
    for check in _usage_checks:
        reason = check(sc)
        if reason:
            raise Conflict(
                f"This sub-committee cannot be deleted: {reason}. Deactivate it instead.",
                code="in_use",
            )
    if PeriodLock.objects.filter(sub_committee=sc).exists():
        raise Conflict(
            "This sub-committee has locked periods. Deactivate it instead.", code="in_use"
        )
    sc.soft_delete(user)
    audit.record("delete", table="sub_committees", record_id=sc.public_id)


@transaction.atomic
def restore_subcommittee(sc: SubCommittee, *, user) -> None:
    try:
        with transaction.atomic():
            sc.restore(user)
    except IntegrityError as exc:
        raise Conflict("An active sub-committee already uses this name.", code="duplicate") from exc
    audit.record("restore", table="sub_committees", record_id=sc.public_id)


# ---------------------------------------------------------------- financial years


def _add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def fy_bounds(start: date) -> tuple[date, date, str]:
    end = date.fromordinal(_add_months(start, 12).toordinal() - 1)
    label = f"{start.year}-{str(end.year)[-2:]}" if end.year != start.year else str(start.year)
    return start, end, label


@transaction.atomic
def create_financial_year(start: date, *, user, make_current: bool = False) -> FinancialYear:
    profile = get_profile()
    if start.day != 1 or start.month != profile.fy_start_month:
        month_name = calendar.month_name[profile.fy_start_month]
        raise ValidationFailed(
            fields={"start_date": [f"A financial year starts on 1 {month_name}."]}
        )
    start, end, label = fy_bounds(start)
    try:
        with transaction.atomic():
            fy = FinancialYear.objects.create(
                label=label, start_date=start, end_date=end, created_by=user, updated_by=user
            )
    except IntegrityError as exc:
        raise Conflict(
            "This financial year already exists or overlaps another.", code="duplicate"
        ) from exc
    audit.record_model_change("create", fy)
    if make_current or not FinancialYear.objects.filter(is_current=True).exists():
        set_current_year(fy, user=user)
    return fy


@transaction.atomic
def set_current_year(fy: FinancialYear, *, user) -> FinancialYear:
    if fy.is_closed:
        raise ValidationFailed("A closed financial year cannot be made current.", code="fy_closed")
    FinancialYear.objects.filter(is_current=True).exclude(pk=fy.pk).update(is_current=False)
    FinancialYear.objects.filter(pk=fy.pk).update(is_current=True, updated_by=user)
    fy.refresh_from_db()
    audit.record(
        "update", table="financial_years", record_id=fy.public_id, new={"is_current": True}
    )
    return fy


@transaction.atomic
def close_financial_year(fy: FinancialYear, *, user) -> FinancialYear:
    if fy.is_current:
        raise ValidationFailed(
            "Make another year current before closing this one.", code="fy_is_current"
        )
    if fy.is_closed:
        raise Conflict("This financial year is already closed.", code="already_closed")
    FinancialYear.objects.filter(pk=fy.pk).update(
        is_closed=True, closed_at=timezone.now(), updated_by=user
    )
    fy.refresh_from_db()
    audit.record(
        "lock", table="financial_years", record_id=fy.public_id, note="Financial year closed"
    )
    return fy


def year_for_date(d: date) -> FinancialYear | None:
    return FinancialYear.objects.filter(start_date__lte=d, end_date__gte=d).first()


# ---------------------------------------------------------------- period locks


def period_problem(sub_committee_id: int, d: date) -> str | None:
    """None if entries can be dated `d` for this sub-committee, else a reason to show users."""
    fy = year_for_date(d)
    if fy is None:
        return f"{d:%d-%m-%Y} is not in any financial year."
    if fy.is_closed:
        return f"Financial year {fy.label} is closed."
    if PeriodLock.objects.filter(
        sub_committee_id=sub_committee_id, month=d.replace(day=1)
    ).exists():
        return f"{d:%B %Y} is locked for this sub-committee."
    return None


@transaction.atomic
def lock_period(sc: SubCommittee, month: date, *, user, reason: str = "") -> PeriodLock:
    month = month.replace(day=1)
    fy = year_for_date(month)
    if fy is None:
        raise ValidationFailed(fields={"month": ["This month is not in any financial year."]})
    if month > timezone.localdate().replace(day=1):
        raise ValidationFailed(fields={"month": ["A future month cannot be locked."]})
    try:
        with transaction.atomic():
            lock = PeriodLock.objects.create(
                sub_committee=sc, month=month, locked_by=user, reason=reason
            )
    except IntegrityError as exc:
        raise Conflict("This month is already locked.", code="already_locked") from exc
    audit.record(
        "lock",
        table="period_locks",
        record_id=lock.pk,
        new={"sub_committee": sc.code, "month": month.isoformat()},
        note=reason,
    )
    return lock


@transaction.atomic
def unlock_period(lock: PeriodLock, *, user, reason: str) -> None:
    if not user.is_superuser:
        raise Forbidden("Only a Super Admin can unlock a locked month.")
    if len(reason.strip()) < 10:
        raise ValidationFailed(fields={"reason": ["Explain why in at least 10 characters."]})
    details = {"sub_committee_id": lock.sub_committee_id, "month": lock.month.isoformat()}
    PeriodLock.objects.filter(pk=lock.pk).delete()
    audit.record("unlock", table="period_locks", record_id=lock.pk, old=details, note=reason)
    _alert_admins_of_unlock(details, reason, user)


def _alert_admins_of_unlock(details: dict, reason: str, user) -> None:
    user_model = get_user_model()
    stamp = timezone.now().strftime("%Y%m%d%H%M%S%f")
    recipients = user_model.objects.filter(is_active=True, is_staff=True).exclude(email="")
    for admin in recipients:
        NotificationOutbox.objects.create(
            channel=NotificationOutbox.Channel.EMAIL,
            recipient=admin.email,
            template="period_unlocked",
            payload={**details, "reason": reason, "unlocked_by": user.get_username()},
            dedupe_key=f"unlock:{details['sub_committee_id']}:{details['month']}:{admin.pk}:{stamp}",
        )


# ---------------------------------------------------------------- numbering


@transaction.atomic
def set_numbering_pattern(doc_type: str, pattern: str, *, user) -> NumberingFormat:
    numbering.validate_pattern(pattern)
    try:
        fmt = NumberingFormat.objects.select_for_update().get(doc_type=doc_type)
    except NumberingFormat.DoesNotExist as exc:
        raise NotFound() from exc
    old = {"pattern": fmt.pattern}
    fmt.pattern = pattern
    fmt.updated_by = user
    fmt.save(update_fields=["pattern", "updated_by", "updated_at"])
    audit.record(
        "update", table="numbering_formats", record_id=doc_type, old=old, new={"pattern": pattern}
    )
    return fmt


def next_document_number(
    doc_type: str, *, sub_committee: SubCommittee | None, fy: FinancialYear | None
) -> str:
    """Allocate and format the next number. Call inside the transaction that saves the document."""
    fmt = NumberingFormat.objects.get(doc_type=doc_type)
    scope_key = f"sc:{sub_committee.pk if sub_committee else 0}:fy:{fy.pk if fy else 0}"
    seq = numbering.allocate(doc_type, scope_key)
    return numbering.format_number(
        fmt.pattern,
        seq,
        SC=sub_committee.code if sub_committee else "",
        FY=fy.label if fy else "",
        TYPE=doc_type.upper()[:3],
    )
