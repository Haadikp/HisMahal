from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from ninja import Schema
from pydantic import Field, field_validator

from core.schemas import StrictSchema
from core.validators import clean_account_no, clean_ifsc, clean_label

from .models import BankAccount

Money = Field(Decimal(0), ge=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2)


def _label(v: str | None) -> str | None:
    return None if v is None else clean_label(v)


def _label_opt(v: str | None) -> str | None:
    return None if v is None else (clean_label(v) if v.strip() else "")


class MasterFilters(Schema):
    q: str = Field("", max_length=60)
    include_deleted: bool = False
    is_active: bool | None = None


class NamedOut(Schema):
    id: UUID = Field(alias="public_id")
    name: str
    name_ml: str
    is_active: bool
    is_deleted: bool
    version: int
    updated_at: datetime


class NamedIn(StrictSchema):
    name: str
    name_ml: str = ""
    is_active: bool = True

    _n = field_validator("name")(classmethod(lambda cls, v: clean_label(v)))
    _m = field_validator("name_ml")(classmethod(lambda cls, v: _label_opt(v)))


class NamedUpdate(StrictSchema):
    version: int
    name: str | None = None
    name_ml: str | None = None
    is_active: bool | None = None

    _n = field_validator("name")(classmethod(lambda cls, v: _label(v)))
    _m = field_validator("name_ml")(classmethod(lambda cls, v: _label_opt(v)))


class AreaOut(NamedOut):
    ward_no: int | None


class AreaIn(NamedIn):
    ward_no: int | None = Field(None, ge=1, le=999)


class AreaUpdate(NamedUpdate):
    ward_no: int | None = Field(None, ge=1, le=999)


class OrderedOut(NamedOut):
    order: int


class OrderedIn(NamedIn):
    order: int = Field(0, ge=0, le=999)


class OrderedUpdate(NamedUpdate):
    order: int | None = Field(None, ge=0, le=999)


class CategoryOut(OrderedOut):
    level_id: UUID

    @staticmethod
    def resolve_level_id(obj) -> UUID:
        return obj.level.public_id


class SpecOut(OrderedOut):
    category_id: UUID

    @staticmethod
    def resolve_category_id(obj) -> UUID:
        return obj.category.public_id


class SubCommitteeRef(Schema):
    id: UUID = Field(alias="public_id")
    name: str
    code: str


class BankAccountOut(Schema):
    id: UUID = Field(alias="public_id")
    sub_committee: SubCommitteeRef
    bank_name: str
    branch: str
    ifsc: str
    masked_number: str
    account_type: BankAccount.Type
    opening_balance: Decimal
    opening_date: date | None
    is_active: bool
    is_deleted: bool
    version: int


class BankAccountIn(StrictSchema):
    sub_committee_id: UUID
    bank_name: str
    branch: str = ""
    ifsc: str
    account_no: str
    account_type: BankAccount.Type = BankAccount.Type.SAVINGS
    opening_balance: Decimal = Money
    opening_date: date | None = None
    is_active: bool = True

    _b = field_validator("bank_name")(classmethod(lambda cls, v: clean_label(v)))
    _br = field_validator("branch")(classmethod(lambda cls, v: _label_opt(v)))
    _i = field_validator("ifsc")(classmethod(lambda cls, v: clean_ifsc(v)))
    _a = field_validator("account_no")(classmethod(lambda cls, v: clean_account_no(v)))


class BankAccountUpdate(StrictSchema):
    version: int
    bank_name: str | None = None
    branch: str | None = None
    ifsc: str | None = None
    account_no: str | None = None
    account_type: BankAccount.Type | None = None
    opening_balance: Decimal | None = Field(
        None, ge=0, le=Decimal("9999999999.99"), max_digits=12, decimal_places=2
    )
    opening_date: date | None = None
    is_active: bool | None = None

    _b = field_validator("bank_name")(classmethod(lambda cls, v: _label(v)))
    _br = field_validator("branch")(classmethod(lambda cls, v: _label_opt(v)))
    _i = field_validator("ifsc")(classmethod(lambda cls, v: None if v is None else clean_ifsc(v)))
    _a = field_validator("account_no")(
        classmethod(lambda cls, v: None if v is None else clean_account_no(v))
    )


class AccountNumberOut(Schema):
    account_no: str
