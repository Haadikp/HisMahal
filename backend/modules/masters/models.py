"""M3 Masters: designations, areas, bank accounts and the three-level education list."""

from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from core.models_base import SoftDeleteModel
from core.scoping import ScopedQuerySet


class NamedMaster(SoftDeleteModel):
    name = models.CharField(max_length=120)
    name_ml = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.name


class Designation(NamedMaster):
    class Meta:
        db_table = "designations"
        verbose_name_plural = "designations"
        constraints = [
            models.UniqueConstraint(
                Lower("name"), condition=Q(is_deleted=False), name="uniq_designation_name_ci"
            )
        ]


class Area(NamedMaster):
    ward_no = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = "areas"
        verbose_name_plural = "areas"
        constraints = [
            models.UniqueConstraint(
                Lower("name"), condition=Q(is_deleted=False), name="uniq_area_name_ci"
            ),
            models.CheckConstraint(
                condition=Q(ward_no__isnull=True) | Q(ward_no__gte=1, ward_no__lte=999),
                name="area_ward_range",
            ),
        ]


class EducationLevel(NamedMaster):
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "education_levels"
        verbose_name_plural = "education levels"
        constraints = [
            models.UniqueConstraint(
                Lower("name"), condition=Q(is_deleted=False), name="uniq_edu_level_name_ci"
            )
        ]


class EducationCategory(NamedMaster):
    level = models.ForeignKey(EducationLevel, on_delete=models.PROTECT, related_name="categories")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "education_categories"
        verbose_name_plural = "education categories"
        constraints = [
            models.UniqueConstraint(
                "level", Lower("name"), condition=Q(is_deleted=False), name="uniq_edu_cat_name_ci"
            )
        ]


class EducationSpec(NamedMaster):
    category = models.ForeignKey(EducationCategory, on_delete=models.PROTECT, related_name="specs")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "education_specs"
        verbose_name_plural = "education specifications"
        constraints = [
            models.UniqueConstraint(
                "category",
                Lower("name"),
                condition=Q(is_deleted=False),
                name="uniq_edu_spec_name_ci",
            )
        ]


class BankAccount(SoftDeleteModel):
    """A sub-committee's bank account. The number is encrypted; only the last 4 digits show."""

    class Type(models.TextChoices):
        SAVINGS = "savings", "Savings"
        CURRENT = "current", "Current"
        FIXED = "fixed", "Fixed deposit"
        OTHER = "other", "Other"

    sub_committee = models.ForeignKey(
        "organisation.SubCommittee", on_delete=models.PROTECT, related_name="bank_accounts"
    )
    bank_name = models.CharField(max_length=120)
    branch = models.CharField(max_length=120, blank=True)
    ifsc = models.CharField(max_length=11)
    account_no_encrypted = models.TextField()
    account_no_hash = models.CharField(max_length=64)
    last4 = models.CharField(max_length=4)
    account_type = models.CharField(max_length=10, choices=Type.choices, default=Type.SAVINGS)
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    opening_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    scoped = ScopedQuerySet.as_manager()

    class Meta:
        db_table = "bank_accounts"
        verbose_name_plural = "bank accounts"
        constraints = [
            models.UniqueConstraint(
                fields=["ifsc", "account_no_hash"],
                condition=Q(is_deleted=False),
                name="uniq_bank_account",
            ),
            models.CheckConstraint(
                condition=Q(opening_balance__gte=0), name="bank_opening_not_negative"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.bank_name} XXXX{self.last4}"

    @property
    def masked_number(self) -> str:
        return f"XXXX{self.last4}"
