"""M1 Organisation core: mahal profile, sub-committees, financial years, period locks,
document numbering formats."""

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.db import models
from django.db.models import F, Func, Q
from django.db.models.functions import Lower

from core.models_base import BaseModel, SoftDeleteModel
from core.scoping import ScopedQuerySet


class MahalProfile(BaseModel):
    """Exactly one row (id=1): the mahal's identity shown on receipts and certificates."""

    name = models.CharField(max_length=150)
    name_ml = models.CharField(max_length=150, blank=True)
    registration_no = models.CharField(max_length=60, blank=True)
    address = models.TextField(max_length=500, blank=True)
    pin_code = models.CharField(max_length=6, blank=True)
    phone = models.CharField(max_length=16, blank=True)
    email = models.EmailField(blank=True)
    logo = models.ForeignKey(
        "core.StoredFile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    fy_start_month = models.PositiveSmallIntegerField(default=4)  # April
    # FR-7.4 / BR-7: optional rule. When set, a voucher's amount cannot be changed once it is
    # this many days old (only a Super Admin may still change it). Empty means the rule is off.
    amount_lock_days = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = "mahal_profile"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="mahal_profile_singleton"),
            models.CheckConstraint(
                condition=Q(fy_start_month__gte=1, fy_start_month__lte=12),
                name="mahal_profile_fy_month_valid",
            ),
            models.CheckConstraint(
                condition=Q(amount_lock_days__isnull=True)
                | Q(amount_lock_days__gte=1, amount_lock_days__lte=90),
                name="mahal_profile_amount_lock_days_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class SubCommitteeQuerySet(ScopedQuerySet):
    scope_field = "id"


class SubCommittee(SoftDeleteModel):
    class Kind(models.TextChoices):
        MASJID = "masjid", "Masjid"
        MADRASSA = "madrassa", "Madrassa"
        SCHOOL = "school", "School"
        ASSOCIATION = "association", "Association"
        OTHER = "other", "Other"

    name = models.CharField(max_length=120)
    name_ml = models.CharField(max_length=120, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    code = models.CharField(max_length=6)
    is_active = models.BooleanField(default=True)

    scoped = SubCommitteeQuerySet.as_manager()

    class Meta:
        db_table = "sub_committees"
        constraints = [
            models.UniqueConstraint(
                Lower("name"), condition=Q(is_deleted=False), name="uniq_subcommittee_name_ci"
            ),
            models.UniqueConstraint(fields=["code"], name="uniq_subcommittee_code"),
            models.CheckConstraint(
                condition=Q(code__regex=r"^[A-Z]{2,6}$"), name="subcommittee_code_format"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class DateRange(Func):
    function = "DATERANGE"
    output_field = models.Field()


class FinancialYear(BaseModel):
    label = models.CharField(max_length=9)  # 2026-27
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)
    is_closed = models.BooleanField(default=False)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "financial_years"
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["label"], name="uniq_financial_year_label"),
            models.UniqueConstraint(
                fields=["is_current"], condition=Q(is_current=True), name="one_current_fy"
            ),
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")), name="fy_dates_order"
            ),
            ExclusionConstraint(
                name="fy_no_overlap",
                expressions=[
                    (
                        DateRange("start_date", "end_date", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    )
                ],
            ),
        ]

    def __str__(self) -> str:
        return self.label


class PeriodLock(models.Model):
    """A locked month for one sub-committee. Entries dated in it are refused (app + DB)."""

    sub_committee = models.ForeignKey(SubCommittee, on_delete=models.PROTECT, related_name="+")
    month = models.DateField()  # always the first day of the month
    locked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    locked_at = models.DateTimeField(auto_now_add=True)
    reason = models.CharField(max_length=300, blank=True)

    scoped = ScopedQuerySet.as_manager()
    objects = models.Manager()

    class Meta:
        db_table = "period_locks"
        constraints = [
            models.UniqueConstraint(fields=["sub_committee", "month"], name="uniq_period_lock"),
            models.CheckConstraint(condition=Q(month__day=1), name="period_lock_first_of_month"),
        ]

    def __str__(self) -> str:
        return f"{self.sub_committee_id}:{self.month:%Y-%m}"


class NumberingFormat(BaseModel):
    class DocType(models.TextChoices):
        INCOME = "income", "Income voucher"
        EXPENSE = "expense", "Expense voucher"
        RECEIPT = "receipt", "Contribution receipt"
        CERTIFICATE = "certificate", "Certificate"
        FAMILY = "family", "Family number"

    doc_type = models.CharField(max_length=20, choices=DocType.choices, unique=True)
    pattern = models.CharField(max_length=60)

    class Meta:
        db_table = "numbering_formats"

    def __str__(self) -> str:
        return f"{self.doc_type}: {self.pattern}"


DEFAULT_PATTERNS = {
    "income": "{SC}/{FY}/INC/{SEQ:4}",
    "expense": "{SC}/{FY}/EXP/{SEQ:4}",
    "receipt": "{SC}/{FY}/RCT/{SEQ:5}",
    "certificate": "CERT/{FY}/{SEQ:4}",
    "family": "F{SEQ:5}",
}
