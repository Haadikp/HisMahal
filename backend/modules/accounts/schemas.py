import re
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from ninja import Schema
from pydantic import Field, field_validator

from core.schemas import StrictSchema
from core.validators import clean_label, clean_plain_text

from .models import Kind, Voucher

CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9./-]{0,11}$")
MAX_AMOUNT = Decimal("9999999999.99")


def _code(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip().upper()
    if not CODE_RE.match(v):
        raise ValueError("Use 1 to 12 letters, digits, dot, slash or hyphen, e.g. INC-01.")
    return v


def _opt_label(v: str | None) -> str | None:
    if v is None:
        return None
    return clean_label(v) if v.strip() else ""


def _text(max_length: int):
    return lambda v: None if v is None else clean_plain_text(v, max_length=max_length)


class Ref(Schema):
    id: UUID = Field(alias="public_id")
    name: str


class SubCommitteeRef(Ref):
    code: str


# ---------------------------------------------------------------- heads


class HeadOut(Schema):
    id: UUID = Field(alias="public_id")
    parent_id: UUID | None
    sub_committee: SubCommitteeRef | None
    code: str
    name: str
    name_ml: str
    kind: Kind
    level: int
    is_active: bool
    is_deleted: bool
    version: int

    @staticmethod
    def resolve_parent_id(obj) -> UUID | None:
        return obj.parent.public_id if obj.parent_id else None


class HeadIn(StrictSchema):
    parent_id: UUID | None = None
    sub_committee_id: UUID | None = None
    code: str
    name: str
    name_ml: str = ""
    kind: Kind
    is_active: bool = True

    _c = field_validator("code")(classmethod(lambda cls, v: _code(v)))
    _n = field_validator("name")(classmethod(lambda cls, v: clean_label(v)))
    _m = field_validator("name_ml")(classmethod(lambda cls, v: _opt_label(v)))


class HeadUpdate(StrictSchema):
    version: int
    code: str | None = None
    name: str | None = None
    name_ml: str | None = None
    is_active: bool | None = None

    _c = field_validator("code")(classmethod(lambda cls, v: _code(v)))
    _n = field_validator("name")(classmethod(lambda cls, v: None if v is None else clean_label(v)))
    _m = field_validator("name_ml")(classmethod(lambda cls, v: _opt_label(v)))


class HeadFilters(Schema):
    kind: Kind | None = None
    sub_committee_id: UUID | None = None
    include_deleted: bool = False
    postable: bool = False


# ---------------------------------------------------------------- vouchers

Amount = Field(gt=0, le=MAX_AMOUNT, max_digits=12, decimal_places=2)


class VoucherIn(StrictSchema):
    sub_committee_id: UUID
    voucher_date: date
    head_id: UUID
    amount: Decimal = Amount
    mode: Voucher.Mode = Voucher.Mode.CASH
    bank_account_id: UUID | None = None
    reference_no: str = Field("", max_length=40)
    party_name: str = ""
    narration: str = ""

    _p = field_validator("party_name")(classmethod(lambda cls, v: _opt_label(v)))
    _n = field_validator("narration")(classmethod(lambda cls, v: _text(1000)(v)))
    _r = field_validator("reference_no")(classmethod(lambda cls, v: _text(40)(v)))


class VoucherUpdate(StrictSchema):
    version: int
    voucher_date: date | None = None
    head_id: UUID | None = None
    amount: Decimal | None = Field(None, gt=0, le=MAX_AMOUNT, max_digits=12, decimal_places=2)
    mode: Voucher.Mode | None = None
    bank_account_id: UUID | None = None
    reference_no: str | None = Field(None, max_length=40)
    party_name: str | None = None
    narration: str | None = None

    _p = field_validator("party_name")(classmethod(lambda cls, v: _opt_label(v)))
    _n = field_validator("narration")(classmethod(lambda cls, v: _text(1000)(v)))
    _r = field_validator("reference_no")(classmethod(lambda cls, v: _text(40)(v)))


class CancelIn(StrictSchema):
    reason: str = Field(min_length=5, max_length=300)

    _r = field_validator("reason")(classmethod(lambda cls, v: clean_plain_text(v, max_length=300)))


class BankRef(Schema):
    id: UUID = Field(alias="public_id")
    bank_name: str
    masked_number: str


class FileOut(Schema):
    id: UUID = Field(alias="public_id")
    original_name: str
    content_type: str
    size: int


class VoucherOut(Schema):
    id: UUID = Field(alias="public_id")
    voucher_type: Kind
    voucher_no: str
    voucher_date: date
    sub_committee: SubCommitteeRef
    financial_year: str
    head: Ref
    head_code: str
    amount: Decimal
    amount_in_words: str
    mode: Voucher.Mode
    bank_account: BankRef | None
    reference_no: str
    party_name: str
    narration: str
    status: Voucher.Status
    cancelled_reason: str
    cancelled_at: datetime | None
    created_by: str
    created_at: datetime
    version: int
    attachments: list[FileOut]

    @staticmethod
    def resolve_financial_year(obj) -> str:
        return obj.financial_year.label

    @staticmethod
    def resolve_head_code(obj) -> str:
        return obj.head.code

    @staticmethod
    def resolve_amount_in_words(obj) -> str:
        from core.money import rupees_in_words

        return rupees_in_words(obj.amount)

    @staticmethod
    def resolve_created_by(obj) -> str:
        return obj.created_by.get_username() if obj.created_by else ""

    @staticmethod
    def resolve_attachments(obj) -> list:
        return list(obj.attachments.all())


class VoucherFilters(Schema):
    sub_committee_id: UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    head_id: UUID | None = None
    status: Voucher.Status | None = None
    mode: Voucher.Mode | None = None
    q: str = Field("", max_length=60)


# ---------------------------------------------------------------- opening balances


class CashOpeningIn(StrictSchema):
    sub_committee_id: UUID
    amount: Decimal = Field(ge=0, le=MAX_AMOUNT, max_digits=12, decimal_places=2)
    opening_date: date | None = None


class OpeningRow(Schema):
    sub_committee: SubCommitteeRef
    kind: str
    label: str
    amount: Decimal
    opening_date: date | None
