from datetime import date, datetime
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.utils import timezone
from ninja import Schema
from pydantic import Field, field_validator, model_validator

from core.schemas import StrictSchema
from core.validators import (
    clean_label,
    clean_landline,
    clean_mobile,
    clean_name,
    clean_pin,
    clean_plain_text,
)

from .models import DataRequest, Family, Member


def _email(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip().lower()
    if not v:
        return ""
    if len(v) > 254:
        raise ValueError("Must be at most 254 characters.")
    try:
        validate_email(v)
    except DjangoValidationError as exc:
        raise ValueError("Enter a valid email address.") from exc
    return v


def _dob(v: date | None) -> date | None:
    if v is None:
        return None
    if v > timezone.localdate():
        raise ValueError("Date of birth cannot be in the future.")
    if v.year < 1900:
        raise ValueError("Date of birth cannot be before 1900.")
    return v


def _past(v: date | None) -> date | None:
    if v is not None and v > timezone.localdate():
        raise ValueError("Cannot be in the future.")
    return v


def _opt(fn):
    return lambda v: None if v is None else fn(v)


def _opt_text(max_length: int):
    return lambda v: None if v is None else clean_plain_text(v, max_length=max_length)


def _opt_label(v: str | None) -> str | None:
    if v is None:
        return None
    return clean_label(v) if v.strip() else ""


# ---------------------------------------------------------------- shared refs


class Ref(Schema):
    id: UUID = Field(alias="public_id")
    name: str


class EducationRef(Schema):
    spec_id: UUID
    spec: str
    category_id: UUID
    category: str
    level_id: UUID
    level: str


# ---------------------------------------------------------------- members


class MemberFields(StrictSchema):
    """Fields a user can set on a member. Every field is optional so PATCH can reuse it."""

    name: str | None = None
    gender: Member.Gender | None = None
    dob: date | None = None
    marital_status: Member.Marital | None = None
    phone: str | None = None
    email: str | None = None
    education_spec_id: UUID | None = None
    occupation: str | None = None
    blood_group: Member.Blood | None = None

    _name = field_validator("name")(classmethod(lambda cls, v: _opt(clean_name)(v)))
    _phone = field_validator("phone")(classmethod(lambda cls, v: _opt(clean_mobile)(v)))
    _email = field_validator("email")(classmethod(lambda cls, v: _email(v)))
    _dob = field_validator("dob")(classmethod(lambda cls, v: _dob(v)))
    _occ = field_validator("occupation")(classmethod(lambda cls, v: _opt_label(v)))
    _blood = field_validator("blood_group", mode="before")(
        classmethod(lambda cls, v: None if v == "" else v)
    )


class HeadIn(MemberFields):
    name: str
    gender: Member.Gender


class MemberIn(HeadIn):
    relation: Member.Relation

    @field_validator("relation")
    @classmethod
    def _not_head(cls, v):
        if v == Member.Relation.HEAD:
            raise ValueError("Use 'Change head' to make someone the head of family.")
        return v


class MemberUpdate(MemberFields):
    version: int
    relation: Member.Relation | None = None
    status: Member.Status | None = None
    status_date: date | None = None
    migrated_to: str | None = None

    _sd = field_validator("status_date")(classmethod(lambda cls, v: _past(v)))
    _mt = field_validator("migrated_to")(classmethod(lambda cls, v: _opt_label(v)))


class MemberOut(Schema):
    id: UUID = Field(alias="public_id")
    family_id: UUID
    name: str
    relation: Member.Relation
    gender: Member.Gender
    dob: date | None
    age: int | None
    marital_status: Member.Marital
    phone: str
    email: str
    education: EducationRef | None
    occupation: str
    blood_group: str
    status: Member.Status
    status_date: date | None
    migrated_to: str
    is_head: bool
    is_anonymised: bool
    is_deleted: bool
    version: int


class ChangeHeadIn(StrictSchema):
    member_id: UUID
    old_head_relation: Member.Relation
    # Optional new relations for other members, e.g. the old head's wife becomes "mother".
    relations: dict[UUID, Member.Relation] = Field(default_factory=dict, max_length=50)

    @model_validator(mode="after")
    def _no_head_relation(self):
        if self.old_head_relation == Member.Relation.HEAD or Member.Relation.HEAD in set(
            self.relations.values()
        ):
            raise ValueError("Only the new head gets the relation 'head'.")
        return self


# ---------------------------------------------------------------- families


class FamilyFields(StrictSchema):
    house_name: str | None = None
    house_no: str | None = None
    area_id: UUID | None = None
    ward_no: int | None = Field(None, ge=1, le=999)
    address: str | None = None
    pin_code: str | None = None
    phone: str | None = None
    landline: str | None = None
    notes: str | None = None

    _hn = field_validator("house_name")(classmethod(lambda cls, v: _opt(clean_label)(v)))
    _hno = field_validator("house_no")(
        classmethod(lambda cls, v: None if v is None else clean_plain_text(v, max_length=20))
    )
    _addr = field_validator("address")(classmethod(lambda cls, v: _opt_text(500)(v)))
    _pin = field_validator("pin_code")(classmethod(lambda cls, v: _opt(clean_pin)(v)))
    _ph = field_validator("phone")(classmethod(lambda cls, v: _opt(clean_mobile)(v)))
    _ll = field_validator("landline")(classmethod(lambda cls, v: _opt(clean_landline)(v)))
    _notes = field_validator("notes")(classmethod(lambda cls, v: _opt_text(1000)(v)))


class FamilyIn(FamilyFields):
    house_name: str
    area_id: UUID
    head: HeadIn
    # Set after the user has seen the duplicate warning and chosen to continue (FR-4.6).
    confirm_duplicate: bool = False


class FamilyUpdate(FamilyFields):
    version: int
    status: Family.Status | None = None


class FamilyListItem(Schema):
    id: UUID = Field(alias="public_id")
    family_no: str
    house_name: str
    house_no: str
    area: Ref
    ward_no: int | None
    head_name: str | None
    member_count: int
    phone: str
    status: Family.Status
    is_deleted: bool


class FamilyOut(FamilyListItem):
    address: str
    pin_code: str
    landline: str
    notes: str
    version: int
    created_at: datetime
    members: list[MemberOut]


class FamilyFilters(Schema):
    q: str = Field("", max_length=60)
    area_id: UUID | None = None
    ward_no: int | None = Field(None, ge=1, le=999)
    status: Family.Status | None = None
    include_deleted: bool = False


class DuplicateMatch(Schema):
    id: UUID
    family_no: str
    house_name: str
    head_name: str | None
    reason: str


# ---------------------------------------------------------------- member lists and search


class MemberFilters(Schema):
    q: str = Field("", max_length=60)
    area_id: UUID | None = None
    ward_no: int | None = Field(None, ge=1, le=999)
    status: Member.Status | None = None
    gender: Member.Gender | None = None
    age_min: int | None = Field(None, ge=0, le=130)
    age_max: int | None = Field(None, ge=0, le=130)
    education_level_id: UUID | None = None


class MemberRow(Schema):
    id: UUID
    name: str
    relation: Member.Relation
    gender: Member.Gender
    age: int | None
    phone: str
    status: Member.Status
    is_head: bool
    family_id: UUID
    family_no: str
    house_name: str
    area: str
    education: str


# ---------------------------------------------------------------- consent


class ConsentIn(StrictSchema):
    given_by_id: UUID
    given_at: date
    purpose: str = "Keeping family and member records for mahal administration"
    covers: list[UUID] = Field(min_length=1, max_length=50)
    guardian_for: list[UUID] = Field(default_factory=list, max_length=50)

    _p = field_validator("purpose")(classmethod(lambda cls, v: clean_plain_text(v, max_length=200)))
    _g = field_validator("given_at")(classmethod(lambda cls, v: _past(v)))


class ConsentOut(Schema):
    id: UUID = Field(alias="public_id")
    given_by: Ref
    given_at: date
    purpose: str
    covers: list[Ref]
    guardian_for: list[Ref]
    withdrawn_at: date | None
    withdrawn_note: str


class WithdrawIn(StrictSchema):
    note: str = Field(min_length=1, max_length=300)


# ---------------------------------------------------------------- data requests


class DataRequestIn(StrictSchema):
    member_id: UUID
    kind: DataRequest.Kind
    reason: str = Field(min_length=3, max_length=500)

    _r = field_validator("reason")(classmethod(lambda cls, v: clean_plain_text(v, max_length=500)))


class DecisionIn(StrictSchema):
    note: str = Field("", max_length=500)


class DataRequestOut(Schema):
    id: UUID = Field(alias="public_id")
    member_id: UUID
    member_name: str
    family_no: str
    kind: DataRequest.Kind
    status: DataRequest.Status
    reason: str
    requested_by: str
    requested_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    decision_note: str


class HistoryRow(Schema):
    at: datetime
    actor: str | None
    action: str
    table: str
    record_id: str
    changes: dict | None
