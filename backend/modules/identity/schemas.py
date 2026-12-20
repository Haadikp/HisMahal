import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from ninja import Schema
from pydantic import ConfigDict, EmailStr, Field, field_validator

from core.schemas import StrictSchema
from core.validators import clean_mobile, clean_name, clean_plain_text

from .models import ACTION_FIELDS

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,40}$")
Password = Field(max_length=128)  # length policy (12+) is enforced by Django's validators


class NoStripSchema(StrictSchema):
    """Bodies carrying passwords: spaces are part of a password, so nothing is stripped."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


# ---------------------------------------------------------------- auth


class LoginIn(NoStripSchema):
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class MfaIn(StrictSchema):
    code: str = Field(min_length=6, max_length=20)


class StepOut(Schema):
    next: Literal["ok", "mfa_required", "mfa_setup_required", "password_change_required"]


class ResetRequestIn(StrictSchema):
    email: EmailStr


class ResetConfirmIn(NoStripSchema):
    uid: UUID
    token: str = Field(min_length=10, max_length=100)
    new_password: str = Password


class MessageOut(Schema):
    message: str


# ---------------------------------------------------------------- shared bits


class RefOut(Schema):
    id: UUID = Field(alias="public_id")
    name: str
    code: str


def _name(v: str) -> str:
    return clean_name(v, max_length=120)


def _phone(v: str | None) -> str:
    return clean_mobile(v or "")


# ---------------------------------------------------------------- me


class MeOut(Schema):
    id: UUID
    username: str
    full_name: str
    email: str
    phone: str
    language: str
    is_superuser: bool
    role: RefOut | None
    must_reset_password: bool
    mfa_enabled: bool
    mfa_required: bool
    mfa_setup_pending: bool
    permissions: dict[str, list[str]]
    field_groups: list[str]
    version: int


class MeIn(StrictSchema):
    version: int
    full_name: str | None = None
    phone: str | None = None
    language: Literal["en", "ml"] | None = None

    _n = field_validator("full_name")(classmethod(lambda cls, v: None if v is None else _name(v)))
    _p = field_validator("phone")(classmethod(lambda cls, v: None if v is None else _phone(v)))


class PasswordChangeIn(NoStripSchema):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Password


class PasswordIn(NoStripSchema):
    password: str = Field(min_length=1, max_length=128)


class MfaSetupOut(Schema):
    secret: str
    otpauth_uri: str
    qr_svg: str


class RecoveryCodesOut(Schema):
    recovery_codes: list[str]


class MenuNodeOut(Schema):
    code: str
    label_en: str
    label_ml: str
    route: str
    icon: str
    children: list["MenuNodeOut"]


class SessionOut(Schema):
    id: int
    ip: str | None
    user_agent: str
    created_at: datetime
    last_seen_at: datetime
    current: bool


# ---------------------------------------------------------------- users


class UserOut(Schema):
    id: UUID = Field(alias="public_id")
    username: str
    full_name: str
    email: str
    phone: str
    language: str
    role: RefOut | None
    sub_committees: list[RefOut]
    is_active: bool
    is_superuser: bool
    must_reset_password: bool
    mfa_enabled: bool
    last_login: datetime | None
    version: int

    @staticmethod
    def resolve_sub_committees(obj) -> list:
        return list(obj.sub_committees.all())

    @staticmethod
    def resolve_mfa_enabled(obj) -> bool:
        device = getattr(obj, "mfa_device", None)
        return bool(device and device.confirmed_at)


class UserFilters(Schema):
    q: str = Field("", max_length=60)
    role: UUID | None = None
    active: bool | None = None


class UserCreateIn(NoStripSchema):
    username: str
    full_name: str
    email: EmailStr | None = None
    phone: str = ""
    language: Literal["en", "ml"] = "en"
    role_id: UUID
    sub_committee_ids: list[UUID] = Field(default_factory=list, max_length=100)
    password: str = Password
    must_reset_password: bool = True

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        v = v.strip()
        if not USERNAME_RE.match(v):
            raise ValueError("3 to 40 letters, digits, dot, dash or underscore.")
        return v

    _n = field_validator("full_name")(classmethod(lambda cls, v: _name(v)))
    _p = field_validator("phone")(classmethod(lambda cls, v: _phone(v)))


class UserUpdateIn(StrictSchema):
    version: int
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    language: Literal["en", "ml"] | None = None
    role_id: UUID | None = None
    sub_committee_ids: list[UUID] | None = Field(None, max_length=100)

    _n = field_validator("full_name")(classmethod(lambda cls, v: None if v is None else _name(v)))
    _p = field_validator("phone")(classmethod(lambda cls, v: None if v is None else _phone(v)))


class TempPasswordIn(NoStripSchema):
    password: str = Password


# ---------------------------------------------------------------- roles


class RoleOut(Schema):
    id: UUID = Field(alias="public_id")
    code: str
    name: str
    description: str
    is_system: bool
    all_subcommittees: bool
    mfa_required: bool
    field_groups: list[str]
    user_count: int = 0
    version: int


class RoleDetailOut(RoleOut):
    permissions: dict[str, list[str]]


class RoleIn(StrictSchema):
    name: str
    description: str = Field("", max_length=300)
    all_subcommittees: bool = False
    mfa_required: bool = False
    field_groups: list[str] = Field(default_factory=list, max_length=10)
    clone_from: UUID | None = None

    _n = field_validator("name")(classmethod(lambda cls, v: clean_plain_text(v, max_length=80)))


class RoleUpdateIn(StrictSchema):
    version: int
    name: str | None = Field(None, min_length=2, max_length=80)
    description: str | None = Field(None, max_length=300)
    all_subcommittees: bool | None = None
    mfa_required: bool | None = None
    field_groups: list[str] | None = Field(None, max_length=10)


Action = Literal[ACTION_FIELDS]  # type: ignore[valid-type]


class PermissionGridIn(StrictSchema):
    permissions: dict[str, list[Action]] = Field(max_length=200)


class FieldGroupOut(Schema):
    code: str
    label: str


# ---------------------------------------------------------------- menus


class MenuOut(Schema):
    id: UUID = Field(alias="public_id")
    code: str
    parent_id: UUID | None
    label_en: str
    label_ml: str
    route: str
    icon: str
    order: int
    is_active: bool
    is_system: bool
    version: int

    @staticmethod
    def resolve_parent_id(obj):
        return obj.parent.public_id if obj.parent_id else None


class MenuIn(StrictSchema):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    parent_id: UUID | None = None
    label_en: str = Field(min_length=1, max_length=60)
    label_ml: str = Field("", max_length=60)
    route: str = Field("", max_length=60)
    icon: str = Field("", max_length=40, pattern=r"^[a-z0-9\-]*$")
    order: int = Field(0, ge=0, le=999)
    is_active: bool = True


class MenuUpdateIn(StrictSchema):
    version: int
    parent_id: UUID | None = None
    label_en: str | None = Field(None, min_length=1, max_length=60)
    label_ml: str | None = Field(None, max_length=60)
    route: str | None = Field(None, max_length=60)
    icon: str | None = Field(None, max_length=40, pattern=r"^[a-z0-9\-]*$")
    order: int | None = Field(None, ge=0, le=999)
    is_active: bool | None = None


class RouteOut(Schema):
    route: str
    label: str
