"""Business rules for M7: heads, posting, edits by reversal, cancellation, opening balances."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from core import audit
from core.errors import Conflict, NotFound, ValidationFailed
from core.scoping import get_scope
from modules.masters.models import BankAccount
from modules.organisation.models import SubCommittee
from modules.organisation.services import (
    get_profile,
    next_document_number,
    period_problem,
    year_for_date,
)

from .models import AccountHead, JournalEntry, JournalLine, Kind, LedgerAccount, Voucher

MAX_ATTACHMENTS = 5


# ---------------------------------------------------------------- scope helpers


def scoped_subcommittee(public_id, field: str = "sub_committee_id") -> SubCommittee:
    sc = SubCommittee.objects.filter(public_id=public_id).first()
    if sc is None or not get_scope().allows(sc.pk):
        raise ValidationFailed(fields={field: ["Choose one of your sub-committees."]})
    if not sc.is_active:
        raise ValidationFailed(fields={field: ["This sub-committee is not active."]})
    return sc


def visible_heads(include_deleted: bool = False):
    """Global heads plus those of the user's sub-committees (BR-5)."""
    qs = (AccountHead.all_objects if include_deleted else AccountHead.objects).all()
    scope = get_scope()
    if not scope.all:
        qs = qs.filter(Q(sub_committee__isnull=True) | Q(sub_committee_id__in=scope.ids))
    return qs


def _check_period(sc_id: int, d: date, field: str) -> None:
    problem = period_problem(sc_id, d)
    if problem:
        raise ValidationFailed(fields={field: [problem]})


# ---------------------------------------------------------------- account heads (FR-7.1)


def _has_postings(head: AccountHead) -> bool:
    return (
        Voucher.objects.filter(head=head).exists()
        or JournalLine.objects.filter(ledger_account__account_head=head).exists()
    )


def _duplicate_code() -> Conflict:
    return Conflict(
        "Another account head already uses this code.",
        code="duplicate",
        fields={"code": ["Already used."]},
    )


@transaction.atomic
def create_head(data: dict, *, user) -> AccountHead:
    parent = None
    if data.get("parent_id"):
        parent = visible_heads().filter(public_id=data["parent_id"]).first()
        if parent is None:
            raise ValidationFailed(fields={"parent_id": ["Choose a parent head."]})
    sc = scoped_subcommittee(data["sub_committee_id"]) if data.get("sub_committee_id") else None
    if sc is None and not get_scope().all:
        raise ValidationFailed(
            fields={
                "sub_committee_id": [
                    "Only users with access to all sub-committees can add "
                    "global heads. Choose your sub-committee."
                ]
            }
        )
    if parent is not None:
        if parent.level >= 3:
            raise ValidationFailed(fields={"parent_id": ["Heads go at most 3 levels deep."]})
        if parent.kind != data["kind"]:
            raise ValidationFailed(fields={"kind": ["Must be the same type as its parent."]})
        if parent.sub_committee_id is not None and parent.sub_committee_id != getattr(
            sc, "pk", None
        ):
            raise ValidationFailed(
                fields={
                    "sub_committee_id": ["Must belong to the same sub-committee as its parent."]
                }
            )
        if _has_postings(parent):
            raise ValidationFailed(
                fields={"parent_id": ["This head already has entries, so it cannot get sub-heads."]}
            )
    try:
        with transaction.atomic():
            head = AccountHead.objects.create(
                parent=parent,
                sub_committee=sc,
                code=data["code"],
                name=data["name"],
                name_ml=data.get("name_ml", ""),
                kind=data["kind"],
                level=(parent.level + 1) if parent else 1,
                is_active=data.get("is_active", True),
                created_by=user,
                updated_by=user,
            )
    except IntegrityError as exc:
        raise _duplicate_code() from exc
    audit.record_model_change("create", head)
    return head


@transaction.atomic
def update_head(head: AccountHead, data: dict, *, user, expected_version: int) -> AccountHead:
    if head.sub_committee_id is None and not get_scope().all:
        raise ValidationFailed(
            fields={
                "__all__": ["Only users with access to all sub-committees can change global heads."]
            }
        )
    old = audit.snapshot(head, data.keys())
    for k, v in data.items():
        setattr(head, k, v)
    head.updated_by = user
    try:
        with transaction.atomic():
            head.save_versioned(expected_version, [*data.keys(), "updated_by_id"])
    except IntegrityError as exc:
        raise _duplicate_code() from exc
    old_d, new_d = audit.diff(old, audit.snapshot(head, data.keys()))
    if new_d:
        audit.record(
            "update", table="account_heads", record_id=head.public_id, old=old_d, new=new_d
        )
    return head


@transaction.atomic
def delete_head(head: AccountHead, *, user) -> None:
    if head.sub_committee_id is None and not get_scope().all:
        raise ValidationFailed(
            fields={
                "__all__": ["Only users with access to all sub-committees can delete global heads."]
            }
        )
    if AccountHead.objects.filter(parent=head).exists():
        raise Conflict("Delete or move its sub-heads first.", code="in_use")
    if _has_postings(head):
        raise Conflict(
            "This head has entries and cannot be deleted. Deactivate it instead.", code="in_use"
        )
    head.soft_delete(user)
    audit.record("delete", table="account_heads", record_id=head.public_id)


@transaction.atomic
def restore_head(head: AccountHead, *, user) -> AccountHead:
    if not head.is_deleted:
        return head
    if head.parent is not None and head.parent.is_deleted:
        raise Conflict("Restore its parent head first.", code="parent_deleted")
    try:
        with transaction.atomic():
            head.restore(user)
    except IntegrityError as exc:
        raise Conflict(
            "Another head now uses this code. Change it first.", code="duplicate"
        ) from exc
    audit.record("restore", table="account_heads", record_id=head.public_id)
    return head


# ---------------------------------------------------------------- ledger accounts


def head_ledger(sc: SubCommittee, head: AccountHead) -> LedgerAccount:
    obj, _ = LedgerAccount.objects.get_or_create(
        type=LedgerAccount.Type.HEAD, sub_committee=sc, account_head=head
    )
    return obj


def cash_ledger(sc: SubCommittee) -> LedgerAccount:
    obj, _ = LedgerAccount.objects.get_or_create(type=LedgerAccount.Type.CASH, sub_committee=sc)
    return obj


def equity_ledger(sc: SubCommittee) -> LedgerAccount:
    obj, _ = LedgerAccount.objects.get_or_create(type=LedgerAccount.Type.EQUITY, sub_committee=sc)
    return obj


def bank_ledger(acc: BankAccount) -> LedgerAccount:
    obj, _ = LedgerAccount.objects.get_or_create(
        type=LedgerAccount.Type.BANK,
        bank_account=acc,
        defaults={"sub_committee": acc.sub_committee},
    )
    return obj


# ---------------------------------------------------------------- journal


def post_entry(
    *,
    sc: SubCommittee,
    entry_date: date,
    source: str,
    lines: Iterable[tuple[LedgerAccount, Decimal, Decimal]],
    user,
    voucher: Voucher | None = None,
    reverses: JournalEntry | None = None,
    narration: str = "",
) -> JournalEntry:
    """Write one balanced journal entry. The database re-checks balance at commit (BR-1)."""
    lines = list(lines)
    dr = sum((d for _, d, _ in lines), Decimal(0))
    cr = sum((c for _, _, c in lines), Decimal(0))
    if dr != cr or len(lines) < 2:
        raise ValueError(f"Unbalanced journal: debit {dr} credit {cr}")
    entry = JournalEntry.objects.create(
        sub_committee=sc,
        entry_date=entry_date,
        source=source,
        voucher=voucher,
        reverses=reverses,
        narration=narration[:300],
        created_by=user,
    )
    JournalLine.objects.bulk_create(
        JournalLine(
            entry=entry,
            ledger_account=la,
            sub_committee=sc,
            entry_date=entry_date,
            debit=d,
            credit=c,
        )
        for la, d, c in lines
    )
    return entry


def reverse_entry(entry: JournalEntry, *, on: date, user, narration: str) -> JournalEntry:
    lines = [
        (ln.ledger_account, ln.credit, ln.debit)
        for ln in entry.lines.select_related("ledger_account")
    ]
    return post_entry(
        sc=entry.sub_committee,
        entry_date=on,
        source=JournalEntry.Source.REVERSAL,
        lines=lines,
        user=user,
        voucher=entry.voucher,
        reverses=entry,
        narration=narration,
    )


# ---------------------------------------------------------------- vouchers (FR-7.2 to FR-7.4)


def _voucher_lines(v: Voucher) -> list[tuple[LedgerAccount, Decimal, Decimal]]:
    money = (
        bank_ledger(v.bank_account) if v.bank_account is not None else cash_ledger(v.sub_committee)
    )
    head = head_ledger(v.sub_committee, v.head)
    zero = Decimal(0)
    if v.voucher_type == Kind.INCOME:
        return [(money, v.amount, zero), (head, zero, v.amount)]
    return [(head, v.amount, zero), (money, zero, v.amount)]


def _resolve_head(public_id, sc: SubCommittee, kind: str) -> AccountHead:
    head = AccountHead.objects.filter(public_id=public_id).first()
    if head is None or (head.sub_committee_id not in (None, sc.pk)):
        raise ValidationFailed(fields={"head_id": ["Choose a head of this sub-committee (BR-5)."]})
    if head.kind != kind:
        raise ValidationFailed(fields={"head_id": [f"Choose an {kind} head."]})
    if not head.is_active:
        raise ValidationFailed(fields={"head_id": ["This head is not active."]})
    if AccountHead.objects.filter(parent=head).exists():
        raise ValidationFailed(fields={"head_id": ["Choose a sub-head; this head has sub-heads."]})
    return head


def _resolve_bank(public_id, sc: SubCommittee, mode: str) -> BankAccount | None:
    if mode == Voucher.Mode.CASH:
        return None
    if not public_id:
        raise ValidationFailed(fields={"bank_account_id": ["Choose the bank account."]})
    acc = BankAccount.objects.filter(public_id=public_id).first()
    if acc is None or acc.sub_committee_id != sc.pk:
        raise ValidationFailed(
            fields={"bank_account_id": ["Choose a bank account of this sub-committee (BR-6)."]}
        )
    if not acc.is_active:
        raise ValidationFailed(fields={"bank_account_id": ["This bank account is not active."]})
    return acc


def _check_date(sc: SubCommittee, d: date):
    if d > timezone.localdate():
        raise ValidationFailed(
            fields={"voucher_date": ["A voucher cannot be dated in the future."]}
        )
    _check_period(sc.pk, d, "voucher_date")
    fy = year_for_date(d)
    if fy is None:  # pragma: no cover - period_problem already checked
        raise ValidationFailed(fields={"voucher_date": ["Not in any financial year."]})
    return fy


AUDIT_FIELDS = [
    "voucher_date",
    "amount",
    "head_id",
    "mode",
    "bank_account_id",
    "reference_no",
    "party_name",
    "narration",
]


@transaction.atomic
def create_voucher(kind: str, data: dict, *, user) -> Voucher:
    sc = scoped_subcommittee(data["sub_committee_id"])
    fy = _check_date(sc, data["voucher_date"])
    head = _resolve_head(data["head_id"], sc, kind)
    bank = _resolve_bank(data.get("bank_account_id"), sc, data["mode"])
    v = Voucher(
        sub_committee=sc,
        financial_year=fy,
        voucher_type=kind,
        voucher_no=next_document_number(kind, sub_committee=sc, fy=fy),
        voucher_date=data["voucher_date"],
        amount=data["amount"],
        head=head,
        mode=data["mode"],
        bank_account=bank,
        reference_no=data.get("reference_no", ""),
        party_name=data.get("party_name", ""),
        narration=data.get("narration", ""),
        created_by=user,
        updated_by=user,
    )
    v.save()
    entry = post_entry(
        sc=sc,
        entry_date=v.voucher_date,
        source=JournalEntry.Source.VOUCHER,
        lines=_voucher_lines(v),
        user=user,
        voucher=v,
        narration=f"{v.voucher_no} {v.party_name}".strip(),
    )
    Voucher.objects.filter(pk=v.pk).update(journal_entry=entry)
    v.journal_entry = entry
    audit.record(
        "create",
        table="vouchers",
        record_id=v.public_id,
        new={"voucher_no": v.voucher_no, **audit.snapshot(v, AUDIT_FIELDS)},
    )
    return v


def _current_entry(v: Voucher) -> JournalEntry:
    entry = v.journal_entry
    if entry is None:  # pragma: no cover - every voucher is posted when created
        raise Conflict("This voucher has no journal entry.", code="conflict")
    return entry


POSTING_FIELDS = {"voucher_date", "amount", "head_id", "mode", "bank_account_id"}


def _check_amount_lock(v: Voucher, user) -> None:
    """FR-7.4: optional rule, off unless the mahal profile sets amount_lock_days. Once a voucher
    is that many days old its amount is locked; a Super Admin may still correct it (audited)."""
    days = get_profile().amount_lock_days
    if not days or getattr(user, "is_superuser", False):
        return
    age = (timezone.localdate() - timezone.localdate(v.created_at)).days
    if age >= days:
        raise ValidationFailed(
            fields={
                "amount": [
                    f"The amount is locked {days} days after entry. "
                    "Ask a Super Admin, or cancel and re-enter the voucher."
                ]
            }
        )


@transaction.atomic
def update_voucher(v: Voucher, data: dict, *, user, expected_version: int) -> Voucher:
    """BR-7: edits keep the number. A change to date, amount, head or account reverses the old
    journal (on its own date) and posts a new one, so both months must be open."""
    v = Voucher.objects.select_for_update().get(pk=v.pk)
    if v.version != expected_version:
        raise Conflict(
            "This record was changed by someone else. Reload it and try again.",
            code="stale_version",
        )
    if v.status == Voucher.Status.CANCELLED:
        raise Conflict("A cancelled voucher cannot be edited.", code="cancelled")
    sc = v.sub_committee
    old = audit.snapshot(v, AUDIT_FIELDS)
    if "voucher_date" in data:
        fy = _check_date(sc, data["voucher_date"])
        if fy.pk != v.financial_year_id:
            raise ValidationFailed(
                fields={
                    "voucher_date": [
                        "The date must stay in financial year "
                        f"{v.financial_year.label}. Cancel and re-enter instead."
                    ]
                }
            )
        v.voucher_date = data["voucher_date"]
    if "amount" in data:
        if data["amount"] != v.amount:
            _check_amount_lock(v, user)
        v.amount = data["amount"]
    if "head_id" in data:
        v.head = _resolve_head(data["head_id"], sc, v.voucher_type)
    if "mode" in data or "bank_account_id" in data:
        mode = data.get("mode", v.mode)
        bank_id = data.get("bank_account_id", v.bank_account.public_id if v.bank_account else None)
        v.bank_account = _resolve_bank(bank_id, sc, mode)
        v.mode = mode
    for key in ("reference_no", "party_name", "narration"):
        if key in data:
            setattr(v, key, data[key] or "")
    new = audit.snapshot(v, AUDIT_FIELDS)
    old_d, new_d = audit.diff(old, new)
    if not new_d:
        return v
    reposting = bool(POSTING_FIELDS & set(new_d))
    if reposting:
        _check_period(sc.pk, old["voucher_date"], "voucher_date")
        current = _current_entry(v)
        reverse_entry(
            current,
            on=current.entry_date,
            user=user,
            narration=f"Edit of {v.voucher_no}",
        )
    v.updated_by = user
    v.version += 1
    v.save()
    if reposting:
        entry = post_entry(
            sc=sc,
            entry_date=v.voucher_date,
            source=JournalEntry.Source.VOUCHER,
            lines=_voucher_lines(v),
            user=user,
            voucher=v,
            narration=f"{v.voucher_no} {v.party_name}".strip(),
        )
        Voucher.objects.filter(pk=v.pk).update(journal_entry=entry)
        v.journal_entry = entry
    audit.record("update", table="vouchers", record_id=v.public_id, old=old_d, new=new_d)
    return v


@transaction.atomic
def cancel_voucher(v: Voucher, reason: str, *, user) -> Voucher:
    """BR-3: the voucher keeps its number; a reversing entry is dated on the voucher's date if
    that month is still open, otherwise today."""
    v = Voucher.objects.select_for_update().get(pk=v.pk)
    if v.status == Voucher.Status.CANCELLED:
        raise Conflict("This voucher is already cancelled.", code="cancelled")
    on = v.voucher_date
    if period_problem(v.sub_committee_id, on):
        on = timezone.localdate()
        _check_period(v.sub_committee_id, on, "reason")
    reverse_entry(_current_entry(v), on=on, user=user, narration=f"Cancellation of {v.voucher_no}")
    v.status = Voucher.Status.CANCELLED
    v.cancelled_reason = reason
    v.cancelled_at = timezone.now()
    v.cancelled_by = user
    v.updated_by = user
    v.version += 1
    v.save(
        update_fields=[
            "status",
            "cancelled_reason",
            "cancelled_at",
            "cancelled_by",
            "updated_by",
            "version",
            "updated_at",
        ]
    )
    audit.record(
        "cancel",
        table="vouchers",
        record_id=v.public_id,
        new={"status": "cancelled", "reversal_date": on},
        note=reason,
    )
    return v


@transaction.atomic
def attach_file(v: Voucher, upload, *, user):
    from core.files import store_upload

    v = Voucher.objects.select_for_update().get(pk=v.pk)
    if v.attachments.count() >= MAX_ATTACHMENTS:
        raise ValidationFailed(fields={"file": [f"At most {MAX_ATTACHMENTS} files per voucher."]})
    stored = store_upload(upload, user=user)
    v.attachments.add(stored)
    audit.record(
        "update", table="vouchers", record_id=v.public_id, note=f"file {stored.public_id} attached"
    )
    return stored


# ---------------------------------------------------------------- opening balances (FR-7.6)


def _set_opening(
    ledger: LedgerAccount, amount: Decimal, on: date | None, *, user, label: str
) -> None:
    """Replace the opening balance of a cash or bank ledger: reverse the old entry, post the new
    one against the sub-committee's opening-balance account."""
    sc = ledger.sub_committee
    old = ledger.opening_entry
    if old is not None:
        old_amount = sum(
            (ln.debit for ln in old.lines.all() if ln.ledger_account_id == ledger.pk), Decimal(0)
        )
        if old.entry_date == on and old_amount == amount:
            return
        _check_period(sc.pk, old.entry_date, "opening_date")
        reverse_entry(
            old, on=old.entry_date, user=user, narration=f"Change of opening balance, {label}"
        )
    new_entry = None
    if amount > 0:
        if on is None:
            raise ValidationFailed(
                fields={"opening_date": ["Give the date of the opening balance."]}
            )
        _check_period(sc.pk, on, "opening_date")
        new_entry = post_entry(
            sc=sc,
            entry_date=on,
            source=JournalEntry.Source.OPENING,
            lines=[(ledger, amount, Decimal(0)), (equity_ledger(sc), Decimal(0), amount)],
            user=user,
            narration=f"Opening balance, {label}",
        )
    LedgerAccount.objects.filter(pk=ledger.pk).update(opening_entry=new_entry)
    ledger.opening_entry = new_entry


def post_bank_opening(acc: BankAccount) -> None:
    """Called by M3 after a bank account is saved."""
    _set_opening(
        bank_ledger(acc),
        acc.opening_balance or Decimal(0),
        acc.opening_date,
        user=acc.updated_by,
        label=f"{acc.bank_name} {acc.masked_number}",
    )


@transaction.atomic
def set_cash_opening(sc: SubCommittee, amount: Decimal, on: date | None, *, user) -> LedgerAccount:
    ledger = cash_ledger(sc)
    _set_opening(ledger, amount, on, user=user, label=f"cash, {sc.code}")
    audit.record(
        "update",
        table="ledger_accounts",
        record_id=ledger.public_id,
        new={"cash_opening": amount, "date": on},
    )
    return ledger


def opening_of(ledger: LedgerAccount) -> tuple[Decimal, date | None]:
    entry = ledger.opening_entry
    if entry is None:
        return Decimal(0), None
    amount = sum(
        (ln.debit for ln in entry.lines.all() if ln.ledger_account_id == ledger.pk), Decimal(0)
    )
    return amount, entry.entry_date


def get_voucher(public_id, kind: str | None = None) -> Voucher:
    qs = Voucher.scoped.for_scope().select_related(
        "sub_committee",
        "financial_year",
        "head",
        "bank_account",
        "journal_entry",
        "created_by",
        "cancelled_by",
    )
    if kind:
        qs = qs.filter(voucher_type=kind)
    v = qs.filter(public_id=public_id).first()
    if v is None:
        raise NotFound()
    return v
