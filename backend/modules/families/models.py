"""M4 Families and members. Family data is mahal-wide (not tied to a sub-committee)."""

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper

from core.models_base import BaseModel, SoftDeleteModel


class Family(SoftDeleteModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        MIGRATED = "migrated", "Moved out of the mahal"
        DISSOLVED = "dissolved", "Dissolved"

    family_no = models.CharField(max_length=30, unique=True)
    house_name = models.CharField(max_length=120)
    house_no = models.CharField(max_length=20, blank=True)
    area = models.ForeignKey("masters.Area", on_delete=models.PROTECT, related_name="families")
    ward_no = models.PositiveSmallIntegerField(null=True, blank=True)
    address = models.TextField(max_length=500, blank=True)
    pin_code = models.CharField(max_length=6, blank=True)
    phone = models.CharField(max_length=13, blank=True)  # E.164 mobile
    landline = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    notes = models.TextField(max_length=1000, blank=True)

    class Meta:
        db_table = "families"
        verbose_name_plural = "families"
        indexes = [
            models.Index(fields=["area", "status"], name="family_area_status"),
            models.Index(fields=["phone"], name="family_phone"),
            GinIndex(OpClass(Upper("house_name"), name="gin_trgm_ops"), name="family_house_trgm"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ward_no__isnull=True) | Q(ward_no__gte=1, ward_no__lte=999),
                name="family_ward_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.family_no} {self.house_name}"


class Member(SoftDeleteModel):
    class Relation(models.TextChoices):
        HEAD = "head", "Head of family"
        SPOUSE = "spouse", "Spouse"
        SON = "son", "Son"
        DAUGHTER = "daughter", "Daughter"
        FATHER = "father", "Father"
        MOTHER = "mother", "Mother"
        BROTHER = "brother", "Brother"
        SISTER = "sister", "Sister"
        GRANDSON = "grandson", "Grandson"
        GRANDDAUGHTER = "granddaughter", "Granddaughter"
        GRANDFATHER = "grandfather", "Grandfather"
        GRANDMOTHER = "grandmother", "Grandmother"
        SON_IN_LAW = "son_in_law", "Son-in-law"
        DAUGHTER_IN_LAW = "daughter_in_law", "Daughter-in-law"
        OTHER = "other", "Other relative"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"

    class Marital(models.TextChoices):
        SINGLE = "single", "Single"
        MARRIED = "married", "Married"
        WIDOWED = "widowed", "Widowed"
        DIVORCED = "divorced", "Divorced"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DECEASED = "deceased", "Deceased"
        MIGRATED = "migrated", "Moved away"

    class Blood(models.TextChoices):
        A_POS = "A+", "A+"
        A_NEG = "A-", "A-"
        B_POS = "B+", "B+"
        B_NEG = "B-", "B-"
        AB_POS = "AB+", "AB+"
        AB_NEG = "AB-", "AB-"
        O_POS = "O+", "O+"
        O_NEG = "O-", "O-"

    family = models.ForeignKey(Family, on_delete=models.PROTECT, related_name="members")
    name = models.CharField(max_length=120)
    relation = models.CharField(max_length=20, choices=Relation.choices)
    gender = models.CharField(max_length=6, choices=Gender.choices)
    dob = models.DateField(null=True, blank=True)
    marital_status = models.CharField(
        max_length=10, choices=Marital.choices, default=Marital.SINGLE
    )
    phone = models.CharField(max_length=13, blank=True)
    email = models.EmailField(max_length=254, blank=True)
    education_spec = models.ForeignKey(
        "masters.EducationSpec",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="members",
    )
    occupation = models.CharField(max_length=120, blank=True)
    blood_group = models.CharField(max_length=3, choices=Blood.choices, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    status_date = models.DateField(null=True, blank=True)
    migrated_to = models.CharField(max_length=120, blank=True)
    is_head = models.BooleanField(default=False)
    is_anonymised = models.BooleanField(default=False)

    class Meta:
        db_table = "members"
        indexes = [
            models.Index(fields=["phone"], name="member_phone"),
            models.Index(fields=["family", "status"], name="member_family_status"),
            GinIndex(OpClass(Upper("name"), name="gin_trgm_ops"), name="member_name_trgm"),
        ]
        constraints = [
            # BR-8: exactly one active head per family (the "at least one" half is enforced
            # by the services, which never leave a family without a head).
            models.UniqueConstraint(
                fields=["family"],
                condition=Q(is_head=True, is_deleted=False),
                name="one_head_per_family",
            ),
            models.CheckConstraint(
                condition=Q(is_head=False) | Q(status="active"), name="head_is_active"
            ),
            models.CheckConstraint(
                condition=Q(is_head=False) | Q(relation="head"), name="head_relation"
            ),
            models.CheckConstraint(
                condition=Q(status="active") | Q(status_date__isnull=False),
                name="member_status_date",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class MemberConsent(BaseModel):
    """FR-4.8: who agreed to the mahal keeping the family's data, for which members, and when.
    Guardian consent covers minors."""

    family = models.ForeignKey(Family, on_delete=models.PROTECT, related_name="consents")
    given_by = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="consents_given")
    given_at = models.DateField()
    purpose = models.CharField(max_length=200)
    covers = models.ManyToManyField(Member, related_name="consents", db_table="consent_members")
    guardian_for = models.ManyToManyField(
        Member, related_name="guardian_consents", blank=True, db_table="consent_guardian_for"
    )
    withdrawn_at = models.DateField(null=True, blank=True)
    withdrawn_note = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "member_consents"

    def __str__(self) -> str:
        return f"Consent {self.family_id} {self.given_at}"


class DataRequest(BaseModel):
    """FR-4.7: a member's request to get a copy of their data or to be erased."""

    class Kind(models.TextChoices):
        EXPORT = "export", "Copy of data"
        ERASE = "erase", "Erase / anonymise"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        DONE = "done", "Done"
        REJECTED = "rejected", "Rejected"

    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name="data_requests")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=500)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = "data_requests"
        constraints = [
            models.UniqueConstraint(
                fields=["member", "kind"],
                condition=Q(status="pending"),
                name="one_open_request_per_kind",
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.member_id} {self.status}"
