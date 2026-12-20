"""Business rules for masters. Views stay thin and call these."""

from collections.abc import Callable

from django.db import IntegrityError, models, transaction

from core import audit
from core.crypto import encrypt, keyed_hash
from core.errors import Conflict, NotFound, ValidationFailed
from core.scoping import get_scope
from core.usage import describe_usage
from modules.organisation.models import SubCommittee

from .models import BankAccount

# M7 listens so that a bank account's opening balance is posted to the books.
_bank_listeners: list[Callable[[BankAccount], None]] = []


def register_bank_account_listener(fn: Callable[[BankAccount], None]) -> None:
    _bank_listeners.append(fn)


def _duplicate(label: str) -> Conflict:
    return Conflict(
        f"A {label} with this name already exists.",
        code="duplicate",
        fields={"name": ["Already exists."]},
    )


@transaction.atomic
def create_named(model: type[models.Model], data: dict, *, user, label: str):
    try:
        with transaction.atomic():
            obj = model._default_manager.create(**data, created_by=user, updated_by=user)
    except IntegrityError as exc:
        raise _duplicate(label) from exc
    audit.record_model_change("create", obj)
    return obj


@transaction.atomic
def update_named(obj, data: dict, *, user, expected_version: int, label: str):
    old = audit.snapshot(obj, data.keys())
    for key, value in data.items():
        setattr(obj, key, value)
    obj.updated_by = user
    try:
        with transaction.atomic():
            obj.save_versioned(expected_version, [*data.keys(), "updated_by_id"])
    except IntegrityError as exc:
        raise _duplicate(label) from exc
    audit.record("update", table=obj._meta.db_table, record_id=obj.public_id, old=old, new=data)
    return obj


@transaction.atomic
def delete_named(obj, *, user) -> None:
    problem = describe_usage(obj)
    if problem:
        raise Conflict(problem, code="in_use")
    obj.soft_delete(user)
    audit.record("delete", table=obj._meta.db_table, record_id=obj.public_id)


@transaction.atomic
def restore_named(obj, *, user, label: str):
    if not obj.is_deleted:
        return obj
    obj.is_deleted = False
    obj.deleted_at = None
    obj.updated_by = user
    try:
        with transaction.atomic():
            obj.save(update_fields=["is_deleted", "deleted_at", "updated_by", "updated_at"])
    except IntegrityError as exc:
        raise Conflict(
            f"Another {label} now uses this name. Rename it first.", code="duplicate"
        ) from exc
    audit.record("restore", table=obj._meta.db_table, record_id=obj.public_id)
    return obj


# ---------------------------------------------------------------- bank accounts

BANK_AUDIT_FIELDS = [
    "bank_name",
    "branch",
    "ifsc",
    "last4",
    "account_type",
    "opening_balance",
    "opening_date",
    "is_active",
]


def scoped_subcommittee(public_id) -> SubCommittee:
    sc = SubCommittee.objects.filter(public_id=public_id).first()
    if sc is None or not get_scope().allows(sc.pk):
        raise ValidationFailed(fields={"sub_committee_id": ["Choose one of your sub-committees."]})
    return sc


def _set_number(acc: BankAccount, number: str) -> None:
    acc.account_no_encrypted = encrypt(number)
    acc.account_no_hash = keyed_hash(f"{acc.ifsc}:{number}")
    acc.last4 = number[-4:]


def _check_opening(data: dict) -> None:
    if data.get("opening_balance") and not data.get("opening_date"):
        raise ValidationFailed(fields={"opening_date": ["Give the date of the opening balance."]})


def _notify(acc: BankAccount) -> None:
    for fn in _bank_listeners:
        fn(acc)


@transaction.atomic
def create_bank_account(data: dict, *, user) -> BankAccount:
    sc = scoped_subcommittee(data.pop("sub_committee_id"))
    number = data.pop("account_no")
    _check_opening(data)
    acc = BankAccount(**data, sub_committee=sc, created_by=user, updated_by=user)
    _set_number(acc, number)
    try:
        with transaction.atomic():
            acc.save()
    except IntegrityError as exc:
        raise Conflict(
            "This bank account is already registered.",
            code="duplicate",
            fields={"account_no": ["Already registered."]},
        ) from exc
    audit.record(
        "create",
        table="bank_accounts",
        record_id=acc.public_id,
        new={**audit.snapshot(acc, BANK_AUDIT_FIELDS), "sub_committee": sc.code},
    )
    _notify(acc)
    return acc


@transaction.atomic
def update_bank_account(acc: BankAccount, data: dict, *, user, expected_version: int):
    old = audit.snapshot(acc, BANK_AUDIT_FIELDS)
    number = data.pop("account_no", None)
    for key, value in data.items():
        setattr(acc, key, value)
    _check_opening({"opening_balance": acc.opening_balance, "opening_date": acc.opening_date})
    fields = list(data.keys())
    if number is not None or "ifsc" in data:
        from core.crypto import decrypt

        _set_number(acc, number or decrypt(acc.account_no_encrypted))
        fields += ["account_no_encrypted", "account_no_hash", "last4"]
    acc.updated_by = user
    try:
        with transaction.atomic():
            acc.save_versioned(expected_version, [*fields, "updated_by_id"])
    except IntegrityError as exc:
        raise Conflict("This bank account is already registered.", code="duplicate") from exc
    old_d, new_d = audit.diff(old, audit.snapshot(acc, BANK_AUDIT_FIELDS))
    if number is not None:
        new_d["account_no"] = "changed"
    if new_d:
        audit.record("update", table="bank_accounts", record_id=acc.public_id, old=old_d, new=new_d)
    _notify(acc)
    return acc


def reveal_account_number(acc: BankAccount) -> str:
    from core.crypto import decrypt

    audit.record("other", table="bank_accounts", record_id=acc.public_id, note="number viewed")
    return decrypt(acc.account_no_encrypted)


def get_or_404(qs, public_id):
    obj = qs.filter(public_id=public_id).first()
    if obj is None:
        raise NotFound()
    return obj
