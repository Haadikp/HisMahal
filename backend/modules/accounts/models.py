"""M7 Accounts core: account heads, ledger accounts, vouchers and a double-entry journal.

Users see simple income and expense forms; every voucher writes a balanced journal entry.
Journals are append-only: edits and cancellations are posted as reversing entries (BR-3).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Coalesce, Upper

from core.models_base import BaseModel, SoftDeleteModel
from core.scoping import ScopedQuerySet


class Kind(models.TextChoices):
    INCOME = "income", "Income"
    EXPENSE = "expense", "Expense"


class AccountHead(SoftDeleteModel):
    """Income or expense category, in a tree up to 3 levels. Global (sub_committee empty)
    or owned by one sub-committee (BR-5). Only leaf heads take postings."""

    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    sub_committee = models.ForeignKey(
        "organisation.SubCommittee",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="account_heads",
    )
    code = models.CharField(max_length=12)
    name = models.CharField(max_length=120)
    name_ml = models.CharField(max_length=120, blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    level = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "account_heads"
        constraints = [
            models.UniqueConstraint(
                Coalesce("sub_committee", 0),
                Upper("code"),
                condition=Q(is_deleted=False),
                name="uniq_head_code",
            ),
            models.CheckConstraint(condition=Q(level__gte=1, level__lte=3), name="head_level"),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class LedgerAccount(models.Model):
    """What journal lines post to. One per head per sub-committee, plus cash, each bank
    account and an opening-balance equity account per sub-committee."""

    class Type(models.TextChoices):
        HEAD = "head", "Account head"
        CASH = "cash", "Cash"
        BANK = "bank", "Bank"
        EQUITY = "equity", "Opening balances"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    type = models.CharField(max_length=6, choices=Type.choices)
    sub_committee = models.ForeignKey(
        "organisation.SubCommittee", on_delete=models.PROTECT, related_name="+"
    )
    account_head = models.ForeignKey(
        AccountHead, null=True, blank=True, on_delete=models.PROTECT, related_name="ledgers"
    )
    bank_account = models.OneToOneField(
        "masters.BankAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ledger",
    )
    # The journal entry holding this account's opening balance, if any (FR-7.6).
    opening_entry = models.ForeignKey(
        "JournalEntry", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    objects = models.Manager()
    scoped = ScopedQuerySet.as_manager()

    class Meta:
        db_table = "ledger_accounts"
        constraints = [
            models.UniqueConstraint(
                fields=["sub_committee", "account_head"],
                condition=Q(type="head"),
                name="uniq_head_ledger",
            ),
            models.UniqueConstraint(
                fields=["sub_committee"], condition=Q(type="cash"), name="uniq_cash_ledger"
            ),
            models.UniqueConstraint(
                fields=["sub_committee"], condition=Q(type="equity"), name="uniq_equity_ledger"
            ),
            models.CheckConstraint(
                condition=(
                    Q(type="head", account_head__isnull=False, bank_account__isnull=True)
                    | Q(type="bank", bank_account__isnull=False, account_head__isnull=True)
                    | Q(
                        type__in=["cash", "equity"],
                        account_head__isnull=True,
                        bank_account__isnull=True,
                    )
                ),
                name="ledger_target",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.type}:{self.account_head_id or self.bank_account_id or self.sub_committee_id}"
        )


class JournalEntry(models.Model):
    class Source(models.TextChoices):
        VOUCHER = "voucher", "Voucher"
        REVERSAL = "reversal", "Reversal"
        OPENING = "opening", "Opening balance"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sub_committee = models.ForeignKey(
        "organisation.SubCommittee", on_delete=models.PROTECT, related_name="+"
    )
    entry_date = models.DateField()
    source = models.CharField(max_length=10, choices=Source.choices)
    voucher = models.ForeignKey(
        "Voucher", null=True, blank=True, on_delete=models.PROTECT, related_name="entries"
    )
    reverses = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by"
    )
    narration = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()
    scoped = ScopedQuerySet.as_manager()

    class Meta:
        db_table = "journal_entries"
        indexes = [models.Index(fields=["sub_committee", "entry_date"], name="je_sc_date")]

    def __str__(self) -> str:
        return f"JE{self.pk} {self.entry_date}"


class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    ledger_account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT, related_name="lines"
    )
    # Copied from the entry so row-level security and ledger reports need no join.
    sub_committee = models.ForeignKey(
        "organisation.SubCommittee", on_delete=models.PROTECT, related_name="+"
    )
    entry_date = models.DateField()
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = "journal_lines"
        indexes = [models.Index(fields=["ledger_account", "entry_date"], name="jl_ledger_date")]
        constraints = [
            models.CheckConstraint(
                condition=Q(debit__gte=0, credit__gte=0)
                & ((Q(debit=0) & Q(credit__gt=0)) | (Q(credit=0) & Q(debit__gt=0))),
                name="jl_one_side",
            )
        ]

    def __str__(self) -> str:
        return f"{self.ledger_account_id} Dr {self.debit} Cr {self.credit}"


class Voucher(BaseModel):
    class Mode(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank transfer"
        UPI = "upi", "UPI"
        CHEQUE = "cheque", "Cheque"

    class Status(models.TextChoices):
        POSTED = "posted", "Posted"
        CANCELLED = "cancelled", "Cancelled"

    sub_committee = models.ForeignKey(
        "organisation.SubCommittee", on_delete=models.PROTECT, related_name="vouchers"
    )
    financial_year = models.ForeignKey(
        "organisation.FinancialYear", on_delete=models.PROTECT, related_name="vouchers"
    )
    voucher_type = models.CharField(max_length=10, choices=Kind.choices)
    voucher_no = models.CharField(max_length=40)
    voucher_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    head = models.ForeignKey(AccountHead, on_delete=models.PROTECT, related_name="vouchers")
    mode = models.CharField(max_length=6, choices=Mode.choices, default=Mode.CASH)
    bank_account = models.ForeignKey(
        "masters.BankAccount",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="vouchers",
    )
    reference_no = models.CharField(max_length=40, blank=True)
    party_name = models.CharField(max_length=120, blank=True)
    narration = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.POSTED)
    cancelled_reason = models.CharField(max_length=300, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # The entry that currently carries this voucher (replaced on edit).
    journal_entry = models.OneToOneField(
        JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="current_for"
    )
    attachments = models.ManyToManyField(
        "core.StoredFile", blank=True, related_name="+", db_table="voucher_attachments"
    )

    objects = models.Manager()
    scoped = ScopedQuerySet.as_manager()

    class Meta:
        db_table = "vouchers"
        indexes = [models.Index(fields=["sub_committee", "voucher_date"], name="voucher_sc_date")]
        constraints = [
            models.UniqueConstraint(
                fields=["sub_committee", "voucher_type", "financial_year", "voucher_no"],
                name="uniq_voucher_no",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="voucher_amount_positive"),
            models.CheckConstraint(
                condition=Q(mode="cash", bank_account__isnull=True)
                | (~Q(mode="cash") & Q(bank_account__isnull=False)),
                name="voucher_bank_when_not_cash",
            ),
        ]

    def __str__(self) -> str:
        return self.voucher_no
