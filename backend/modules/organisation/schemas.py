from datetime import date, datetime
from uuid import UUID

from ninja import Schema
from pydantic import EmailStr, Field, field_validator

from core.schemas import StrictSchema
from core.validators import clean_mobile, clean_name, clean_pin, clean_plain_text

from .models import NumberingFormat, SubCommittee


class MahalProfileOut(Schema):
    name: str
    name_ml: str
    registration_no: str
    address: str
    pin_code: str
    phone: str
    email: str
    fy_start_month: int
    amount_lock_days: int | None
    has_logo: bool
    version: int

    @staticmethod
    def resolve_has_logo(obj) -> bool:
        return obj.logo_id is not None


class MahalProfileIn(StrictSchema):
    version: int
    name: str = Field(max_length=150)
    name_ml: str = Field("", max_length=150)
    registration_no: str = Field("", max_length=60)
    address: str = Field("", max_length=500)
    pin_code: str = ""
    phone: str = ""
    email: EmailStr | None = None
    fy_start_month: int = Field(4, ge=1, le=12)
    amount_lock_days: int | None = Field(None, ge=1, le=90)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("This field is required.")
        return v

    _pin = field_validator("pin_code")(classmethod(lambda cls, v: clean_pin(v)))
    _phone = field_validator("phone")(classmethod(lambda cls, v: clean_mobile(v)))
    _address = field_validator("address", "registration_no", "name_ml")(
        classmethod(lambda cls, v: clean_plain_text(v, max_length=500))
    )


class SubCommitteeOut(Schema):
    id: UUID = Field(alias="public_id")
    name: str
    name_ml: str
    kind: SubCommittee.Kind
    code: str
    is_active: bool
    is_deleted: bool
    version: int
    updated_at: datetime


class SubCommitteeIn(StrictSchema):
    name: str
    name_ml: str = Field("", max_length=120)
    kind: SubCommittee.Kind
    code: str = Field(min_length=2, max_length=6)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return clean_name(v, max_length=120)

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        v = v.strip().upper()
        if not v.isascii() or not v.isalpha():
            raise ValueError("Use 2 to 6 letters, for example MSJ.")
        return v


class SubCommitteeUpdate(SubCommitteeIn):
    version: int


class SubCommitteeFilters(Schema):
    q: str | None = Field(None, max_length=100)
    kind: SubCommittee.Kind | None = None
    is_active: bool | None = None
    include_deleted: bool = False


class FinancialYearOut(Schema):
    id: UUID = Field(alias="public_id")
    label: str
    start_date: date
    end_date: date
    is_current: bool
    is_closed: bool


class FinancialYearIn(StrictSchema):
    start_date: date
    make_current: bool = False


class PeriodLockOut(Schema):
    id: int
    sub_committee_id: UUID
    sub_committee_code: str
    month: date
    locked_by: str
    locked_at: datetime
    reason: str

    @staticmethod
    def resolve_sub_committee_id(obj) -> UUID:
        return obj.sub_committee.public_id

    @staticmethod
    def resolve_sub_committee_code(obj) -> str:
        return obj.sub_committee.code

    @staticmethod
    def resolve_locked_by(obj) -> str:
        return obj.locked_by.get_username()


class PeriodLockIn(StrictSchema):
    sub_committee_id: UUID
    month: date
    reason: str = Field("", max_length=300)


class UnlockIn(StrictSchema):
    reason: str = Field(min_length=10, max_length=300)


class NumberingFormatOut(Schema):
    doc_type: NumberingFormat.DocType
    pattern: str
    example: str


class NumberingFormatIn(StrictSchema):
    pattern: str = Field(min_length=5, max_length=60)
