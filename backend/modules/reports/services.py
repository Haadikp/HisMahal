"""Report builders (FR-10.1, FR-10.2). Figures come from the journal, so edits and
cancellations (posted as reversals) are always reflected correctly."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum

from core.errors import NotFound, ValidationFailed
from core.scoping import get_scope
from modules.accounts.models import AccountHead, JournalLine, LedgerAccount
from modules.masters.models import BankAccount
from modules.organisation.models import FinancialYear, SubCommittee

from .table import Column, Table

ZERO = Decimal("0.00")


# ---------------------------------------------------------------- scope and helpers


def subcommittees(public_id=None) -> list[SubCommittee]:
    scope = get_scope()
    qs = SubCommittee.objects.filter(is_deleted=False).order_by("name")
    if not scope.all:
        qs = qs.filter(pk__in=scope.ids)
    if public_id:
        qs = qs.filter(public_id=public_id)
        if not qs.exists():
            raise ValidationFailed(
                fields={"sub_committee_id": ["Choose one of your sub-committees."]}
            )
    return list(qs)


def _lines(sc_ids, **filters):
    return JournalLine.objects.filter(sub_committee_id__in=sc_ids, **filters)


def _period_label(date_from: date, date_to: date) -> str:
    return f"{date_from:%d-%m-%Y} to {date_to:%d-%m-%Y}"


def _sc_label(scs: list[SubCommittee], filtered: bool) -> str:
    return scs[0].name if filtered and scs else "All sub-committees"


def _check_range(date_from: date, date_to: date) -> None:
    if date_from > date_to:
        raise ValidationFailed(fields={"date_to": ["Must be on or after the start date."]})
    if (date_to - date_from).days > 366 * 5:
        raise ValidationFailed(fields={"date_to": ["Choose a period of at most 5 years."]})


def head_net(sc_ids, date_from: date, date_to: date):
    """{(sub_committee_id, head_id): (kind, net)} where net is credit-debit for income heads
    and debit-credit for expense heads."""
    rows = (
        _lines(
            sc_ids, ledger_account__type="head", entry_date__gte=date_from, entry_date__lte=date_to
        )
        .values(
            "sub_committee_id",
            "ledger_account__account_head_id",
            "ledger_account__account_head__kind",
        )
        .annotate(dr=Sum("debit"), cr=Sum("credit"))
    )
    out = {}
    for r in rows:
        kind = r["ledger_account__account_head__kind"]
        net = (r["cr"] - r["dr"]) if kind == "income" else (r["dr"] - r["cr"])
        out[(r["sub_committee_id"], r["ledger_account__account_head_id"])] = (kind, net)
    return out


def _totals_by_sc(sc_ids, date_from: date, date_to: date) -> dict[int, dict[str, Decimal]]:
    totals: dict[int, dict[str, Decimal]] = defaultdict(lambda: {"income": ZERO, "expense": ZERO})
    for (sc_id, _), (kind, net) in head_net(sc_ids, date_from, date_to).items():
        totals[sc_id][kind] += net
    return totals


# ---------------------------------------------------------------- FR-10.1 consolidated statement


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _month_end(d: date) -> date:
    nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return nxt - timedelta(days=1)


def consolidated(fy: FinancialYear, today: date) -> Table:
    scs = subcommittees()
    ids = [s.pk for s in scs]
    prev_fy = FinancialYear.objects.filter(end_date__lt=fy.start_date).order_by("-end_date").first()
    anchor = min(max(today, fy.start_date), fy.end_date)
    cur_m = (_month_start(anchor), _month_end(anchor))
    prev_anchor = cur_m[0] - timedelta(days=1)
    prev_m = (_month_start(prev_anchor), _month_end(prev_anchor))
    if prev_fy:
        prev_y = (prev_fy.start_date, prev_fy.end_date)
    else:
        prev_y = (
            fy.start_date.replace(year=fy.start_date.year - 1),
            fy.start_date - timedelta(days=1),
        )
    periods = {
        "py": prev_y,
        "cy": (fy.start_date, fy.end_date),
        "pm": prev_m,
        "cm": cur_m,
    }
    data = {k: _totals_by_sc(ids, a, b) for k, (a, b) in periods.items()}
    rows = []
    sums: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for sc in scs:
        row: dict[str, object] = {"sub_committee": sc.name, "sub_committee_id": str(sc.public_id)}
        for k in periods:
            for kind, short in (("income", "i"), ("expense", "e")):
                v = data[k].get(sc.pk, {}).get(kind, ZERO)
                row[f"{k}_{short}"] = v
                sums[f"{k}_{short}"] += v
        rows.append(row)
    totals: dict[str, object] = {"sub_committee": "Total", **sums}
    labels = {
        "py": f"Previous year {prev_fy.label if prev_fy else ''}".strip(),
        "cy": f"Current year {fy.label}",
        "pm": f"Previous month {prev_m[0]:%b %Y}",
        "cm": f"Current month {cur_m[0]:%b %Y}",
    }
    cols = [Column("sub_committee", "Sub-committee")]
    for k in periods:
        cols.append(Column(f"{k}_i", f"{labels[k]}: Income", "money"))
        cols.append(Column(f"{k}_e", f"{labels[k]}: Expense", "money"))
    return Table(
        title="Consolidated statement",
        subtitle=f"Financial year {fy.label}",
        columns=cols,
        rows=rows,
        totals=totals,
        filename=f"consolidated-{fy.label}",
    )


# ---------------------------------------------------------------- income and expense


def _head_tree():
    children: dict[int | None, list[AccountHead]] = defaultdict(list)
    for h in AccountHead.all_objects.order_by("code"):
        children[h.parent_id].append(h)
    return children


def _head_rows(kind: str, amounts: dict[int, Decimal], label_key: str = "amount"):
    """Depth-first rows for heads with a non-zero amount; parents show subtotals (bold)."""
    children = _head_tree()

    def total(h: AccountHead) -> Decimal:
        return amounts.get(h.pk, ZERO) + sum((total(c) for c in children[h.pk]), ZERO)

    rows: list[dict] = []
    strong: list[int] = []

    def walk(h: AccountHead, depth: int) -> None:
        t = total(h)
        if t == ZERO:
            return
        if children[h.pk]:
            strong.append(len(rows))
        rows.append({"code": h.code, "head": ("    " * depth) + h.name, label_key: t})
        for c in children[h.pk]:
            walk(c, depth + 1)

    for root in children[None]:
        if root.kind == kind:
            walk(root, 0)
    return rows, strong


def income_expense(date_from: date, date_to: date, sc_public_id=None) -> Table:
    _check_range(date_from, date_to)
    scs = subcommittees(sc_public_id)
    net = head_net([s.pk for s in scs], date_from, date_to)
    by_kind: dict[str, dict[int, Decimal]] = {
        "income": defaultdict(lambda: ZERO),
        "expense": defaultdict(lambda: ZERO),
    }
    for (_, head_id), (kind, v) in net.items():
        by_kind[kind][head_id] += v
    rows: list[dict] = []
    strong: set[int] = set()
    sums = {}
    for kind, title in (("income", "Income"), ("expense", "Expenditure")):
        strong.add(len(rows))
        rows.append({"code": "", "head": title, "amount": None})
        part, part_strong = _head_rows(kind, by_kind[kind])
        strong |= {len(rows) + i for i in part_strong}
        rows.extend(part)
        sums[kind] = sum(by_kind[kind].values(), ZERO)
        strong.add(len(rows))
        rows.append({"code": "", "head": f"Total {title.lower()}", "amount": sums[kind]})
    surplus = sums["income"] - sums["expense"]
    return Table(
        title="Income and expenditure statement",
        subtitle=f"{_sc_label(scs, bool(sc_public_id))}, {_period_label(date_from, date_to)}",
        columns=[
            Column("code", "Code"),
            Column("head", "Account head"),
            Column("amount", "Amount (₹)", "money"),
        ],
        rows=rows,
        totals={
            "code": "",
            "head": "Surplus" if surplus >= 0 else "Deficit",
            "amount": abs(surplus),
        },
        strong_rows=strong,
        filename=f"income-expenditure-{date_from:%Y%m%d}-{date_to:%Y%m%d}",
    )


# ---------------------------------------------------------------- receipts and payments


def _money_ledgers(sc_ids):
    return LedgerAccount.objects.filter(
        sub_committee_id__in=sc_ids, type__in=["cash", "bank"]
    ).select_related("bank_account", "sub_committee")


def _balances(
    ledger_ids, before: date | None = None, upto: date | None = None
) -> dict[int, Decimal]:
    qs = JournalLine.objects.filter(ledger_account_id__in=ledger_ids)
    if before:
        qs = qs.filter(entry_date__lt=before)
    if upto:
        qs = qs.filter(entry_date__lte=upto)
    return {
        r["ledger_account_id"]: r["dr"] - r["cr"]
        for r in qs.values("ledger_account_id").annotate(dr=Sum("debit"), cr=Sum("credit"))
    }


def ledger_name(la: LedgerAccount, with_sc: bool = False) -> str:
    if la.type == "cash":
        name = "Cash in hand"
    elif la.type == "bank" and la.bank_account:
        name = f"{la.bank_account.bank_name} {la.bank_account.masked_number}"
    elif la.type == "head" and la.account_head:
        name = f"{la.account_head.code} {la.account_head.name}"
    else:
        name = "Opening balances"
    return f"{name} ({la.sub_committee.code})" if with_sc else name


def receipts_payments(date_from: date, date_to: date, sc_public_id=None) -> Table:
    _check_range(date_from, date_to)
    scs = subcommittees(sc_public_id)
    ids = [s.pk for s in scs]
    multi = len(scs) > 1
    ledgers = list(_money_ledgers(ids))
    lids = [la.pk for la in ledgers]
    opening = _balances(lids, before=date_from)
    closing = _balances(lids, upto=date_to)
    # Opening balances entered during the period are not receipts; show them on their own.
    brought_in = {
        r["ledger_account_id"]: r["dr"] - r["cr"]
        for r in JournalLine.objects.filter(
            ledger_account_id__in=lids,
            entry__source="opening",
            entry_date__gte=date_from,
            entry_date__lte=date_to,
        )
        .values("ledger_account_id")
        .annotate(dr=Sum("debit"), cr=Sum("credit"))
    }
    net = head_net(ids, date_from, date_to)
    inc: dict[int, Decimal] = defaultdict(lambda: ZERO)
    exp: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for (_, hid), (kind, v) in net.items():
        (inc if kind == "income" else exp)[hid] += v

    rows: list[dict] = []
    strong: set[int] = set()

    def add(label: str, r=None, p=None, bold=False):
        if bold:
            strong.add(len(rows))
        rows.append({"particulars": label, "receipts": r, "payments": p})

    add("Opening balance", bold=True)
    for la in ledgers:
        v = opening.get(la.pk, ZERO)
        if v:
            add(f"    {ledger_name(la, multi)}", r=v)
    if any(brought_in.values()):
        add("Opening balances entered in this period", bold=True)
        for la in ledgers:
            v = brought_in.get(la.pk, ZERO)
            if v:
                add(f"    {ledger_name(la, multi)}", r=v)
    add("Receipts", bold=True)
    part, ps = _head_rows("income", inc, "receipts")
    strong |= {len(rows) + i for i in ps}
    for row in part:
        rows.append(
            {
                "particulars": f"    {row['code']} {row['head'].strip()}",
                "receipts": row["receipts"],
                "payments": None,
            }
        )
    add("Payments", bold=True)
    part, ps = _head_rows("expense", exp, "payments")
    strong |= {len(rows) + i for i in ps}
    for row in part:
        rows.append(
            {
                "particulars": f"    {row['code']} {row['head'].strip()}",
                "receipts": None,
                "payments": row["payments"],
            }
        )
    add("Closing balance", bold=True)
    for la in ledgers:
        v = closing.get(la.pk, ZERO)
        if v:
            add(f"    {ledger_name(la, multi)}", p=v)
    # Totals from the sources, not the rows: parent rows repeat their children as subtotals.
    total_r = sum(opening.values(), ZERO) + sum(brought_in.values(), ZERO) + sum(inc.values(), ZERO)
    total_p = sum(exp.values(), ZERO) + sum(closing.values(), ZERO)
    notes = []
    if total_r != total_p:  # pragma: no cover - would mean a posting outside vouchers/openings
        notes.append("Receipts and payments do not agree; check entries posted outside vouchers.")
    return Table(
        title="Receipts and payments account",
        subtitle=f"{_sc_label(scs, bool(sc_public_id))}, {_period_label(date_from, date_to)}",
        columns=[
            Column("particulars", "Particulars"),
            Column("receipts", "Receipts (₹)", "money"),
            Column("payments", "Payments (₹)", "money"),
        ],
        rows=rows,
        totals={"particulars": "Total", "receipts": total_r, "payments": total_p},
        strong_rows=strong,
        notes=notes,
        filename=f"receipts-payments-{date_from:%Y%m%d}-{date_to:%Y%m%d}",
    )


# ---------------------------------------------------------------- trial balance


def trial_balance(as_on: date, sc_public_id=None) -> Table:
    scs = subcommittees(sc_public_id)
    ids = [s.pk for s in scs]
    ledgers = {
        la.pk: la
        for la in LedgerAccount.objects.filter(sub_committee_id__in=ids).select_related(
            "bank_account", "account_head", "sub_committee"
        )
    }
    bal = _balances(list(ledgers), upto=as_on)
    order = {"cash": 0, "bank": 1, "head": 2, "equity": 3}
    rows = []
    tdr = tcr = ZERO
    for lid in sorted(bal, key=lambda i: (order[ledgers[i].type], ledger_name(ledgers[i], True))):
        v = bal[lid]
        if v == ZERO:
            continue
        dr, cr = (v, None) if v > 0 else (None, -v)
        tdr += dr or ZERO
        tcr += cr or ZERO
        rows.append({"account": ledger_name(ledgers[lid], len(scs) > 1), "debit": dr, "credit": cr})
    return Table(
        title="Trial balance",
        subtitle=f"{_sc_label(scs, bool(sc_public_id))}, as on {as_on:%d-%m-%Y}",
        columns=[
            Column("account", "Account"),
            Column("debit", "Debit (₹)", "money"),
            Column("credit", "Credit (₹)", "money"),
        ],
        rows=rows,
        totals={"account": "Total", "debit": tdr, "credit": tcr},
        filename=f"trial-balance-{as_on:%Y%m%d}",
    )


# ---------------------------------------------------------------- cash book, bank book, head ledger


def _particulars(line: JournalLine) -> tuple[str, str]:
    e = line.entry
    v = e.voucher
    if e.source == "opening":
        return "", "Opening balance"
    if v is None:  # pragma: no cover
        return "", e.narration
    text = f"{v.head.code} {v.head.name}" + (f", {v.party_name}" if v.party_name else "")
    if e.source == "reversal":
        text = f"Reversal: {text}" + (" (cancelled)" if v.status == "cancelled" else " (edited)")
    return v.voucher_no, text


def _running(title: str, subtitle: str, ledger_ids, date_from, date_to, filename, sign=1) -> Table:
    _check_range(date_from, date_to)
    opening = sum(_balances(ledger_ids, before=date_from).values(), ZERO) * sign
    lines = (
        JournalLine.objects.filter(
            ledger_account_id__in=ledger_ids, entry_date__gte=date_from, entry_date__lte=date_to
        )
        .select_related("entry__voucher__head")
        .order_by("entry_date", "entry_id", "id")
    )
    bal = opening
    rows = [
        {
            "date": date_from,
            "voucher_no": "",
            "particulars": "Opening balance",
            "in": None,
            "out": None,
            "balance": bal,
        }
    ]
    tin = tout = ZERO
    for ln in lines:
        no, text = _particulars(ln)
        amt_in, amt_out = (ln.debit, ln.credit) if sign == 1 else (ln.credit, ln.debit)
        bal += amt_in - amt_out
        tin += amt_in
        tout += amt_out
        rows.append(
            {
                "date": ln.entry_date,
                "voucher_no": no,
                "particulars": text,
                "in": amt_in or None,
                "out": amt_out or None,
                "balance": bal,
            }
        )
    return Table(
        title=title,
        subtitle=subtitle,
        columns=[
            Column("date", "Date", "date"),
            Column("voucher_no", "Voucher no."),
            Column("particulars", "Particulars"),
            Column("in", "Receipts (₹)" if sign == 1 else "Credit (₹)", "money"),
            Column("out", "Payments (₹)" if sign == 1 else "Debit (₹)", "money"),
            Column("balance", "Balance (₹)", "money"),
        ],
        rows=rows,
        totals={
            "date": None,
            "voucher_no": "",
            "particulars": "Total / closing balance",
            "in": tin,
            "out": tout,
            "balance": bal,
        },
        strong_rows={0},
        filename=filename,
    )


def cash_book(date_from: date, date_to: date, sc_public_id) -> Table:
    if not sc_public_id:
        raise ValidationFailed(fields={"sub_committee_id": ["Choose a sub-committee."]})
    sc = subcommittees(sc_public_id)[0]
    ids = list(
        LedgerAccount.objects.filter(sub_committee=sc, type="cash").values_list("pk", flat=True)
    )
    return _running(
        "Cash book",
        f"{sc.name}, {_period_label(date_from, date_to)}",
        ids,
        date_from,
        date_to,
        f"cash-book-{sc.code}-{date_from:%Y%m%d}",
    )


def bank_book(date_from: date, date_to: date, bank_public_id) -> Table:
    if not bank_public_id:
        raise ValidationFailed(fields={"bank_account_id": ["Choose a bank account."]})
    scope = get_scope()
    acc = (
        BankAccount.all_objects.filter(public_id=bank_public_id)
        .select_related("sub_committee")
        .first()
    )
    if acc is None or not scope.allows(acc.sub_committee_id):
        raise NotFound()
    ids = list(LedgerAccount.objects.filter(bank_account=acc).values_list("pk", flat=True))
    return _running(
        "Bank book",
        f"{acc.bank_name} {acc.masked_number}, {acc.sub_committee.name}, "
        f"{_period_label(date_from, date_to)}",
        ids,
        date_from,
        date_to,
        f"bank-book-{acc.last4}-{date_from:%Y%m%d}",
    )


def head_ledger(date_from: date, date_to: date, head_public_id, sc_public_id=None) -> Table:
    if not head_public_id:
        raise ValidationFailed(fields={"head_id": ["Choose an account head."]})
    scope = get_scope()
    head = AccountHead.all_objects.filter(public_id=head_public_id).first()
    if head is None or (head.sub_committee_id and not scope.allows(head.sub_committee_id)):
        raise NotFound()
    scs = subcommittees(sc_public_id)
    family = [head.pk]
    frontier = [head.pk]
    while frontier:
        frontier = list(
            AccountHead.all_objects.filter(parent_id__in=frontier).values_list("pk", flat=True)
        )
        family += frontier
    ids = list(
        LedgerAccount.objects.filter(account_head_id__in=family, sub_committee__in=scs).values_list(
            "pk", flat=True
        )
    )
    # Income heads carry a credit balance, expense heads a debit balance.
    sign = -1 if head.kind == "income" else 1
    t = _running(
        f"Ledger: {head.code} {head.name}",
        f"{_sc_label(scs, bool(sc_public_id))}, {_period_label(date_from, date_to)}",
        ids,
        date_from,
        date_to,
        f"head-ledger-{head.code}-{date_from:%Y%m%d}",
        sign=sign,
    )
    if head.kind == "expense":
        t.columns[3].label, t.columns[4].label = "Expense (₹)", "Reversed (₹)"
    else:
        t.columns[3].label, t.columns[4].label = "Income (₹)", "Reversed (₹)"
    return t


# ---------------------------------------------------------------- committee-wise statement


def committee_statement(date_from: date, date_to: date) -> Table:
    _check_range(date_from, date_to)
    scs = subcommittees()
    totals = _totals_by_sc([s.pk for s in scs], date_from, date_to)
    rows = []
    ti = te = ZERO
    for sc in scs:
        i = totals.get(sc.pk, {}).get("income", ZERO)
        e = totals.get(sc.pk, {}).get("expense", ZERO)
        ti += i
        te += e
        rows.append({"sub_committee": sc.name, "income": i, "expense": e, "net": i - e})
    return Table(
        title="Committee-wise statement",
        subtitle=_period_label(date_from, date_to),
        columns=[
            Column("sub_committee", "Sub-committee"),
            Column("income", "Income (₹)", "money"),
            Column("expense", "Expense (₹)", "money"),
            Column("net", "Surplus / deficit (₹)", "money"),
        ],
        rows=rows,
        totals={"sub_committee": "Total", "income": ti, "expense": te, "net": ti - te},
        filename=f"committee-statement-{date_from:%Y%m%d}-{date_to:%Y%m%d}",
    )


# ---------------------------------------------------------------- family and member lists


def family_list(area_public_id=None, status=None, *, contact: bool) -> Table:
    from modules.families import services as fam

    qs = fam.family_list_qs().order_by("family_no")
    if area_public_id:
        qs = qs.filter(area__public_id=area_public_id)
    if status:
        qs = qs.filter(status=status)
    rows = fam.family_rows(qs[:50_000], contact=contact)
    return Table(
        title="Family list",
        subtitle=f"{len(rows)} families",
        columns=[
            Column("family_no", "Family no."),
            Column("house_name", "House name"),
            Column("head_name", "Head of family"),
            Column("area", "Area"),
            Column("ward_no", "Ward", "int"),
            Column("member_count", "Members", "int"),
            Column("phone", "Phone"),
            Column("status", "Status"),
        ],
        rows=[{**r, "area": r["area"].name} for r in rows],
        filename="family-list",
    )


def member_list(
    area_public_id=None,
    status=None,
    *,
    contact: bool,
    gender: str | None = None,
    age_min: int | None = None,
    age_max: int | None = None,
    education_level_id=None,
) -> Table:
    from modules.families import services as fam
    from modules.families.models import Member

    qs = Member.objects.filter(family__is_deleted=False).select_related(
        "family__area", "education_spec"
    )
    if area_public_id:
        qs = qs.filter(family__area__public_id=area_public_id)
    if status:
        qs = qs.filter(status=status)
    if gender:
        qs = qs.filter(gender=gender)
    qs = fam.filter_by_age(qs, age_min, age_max)
    if education_level_id:
        qs = qs.filter(education_spec__category__level__public_id=education_level_id)
    rows = [
        {
            "family_no": m.family.family_no,
            "name": m.name,
            "relation": m.get_relation_display(),
            "gender": m.get_gender_display(),
            "age": fam.age_on(m.dob),
            "phone": m.phone if contact else fam.mask_phone(m.phone),
            "area": m.family.area.name,
            "education": m.education_spec.name if m.education_spec else "",
            "status": m.get_status_display(),
        }
        for m in qs.order_by("family__family_no", "-is_head", "dob")[:100_000]
    ]
    return Table(
        title="Member list",
        subtitle=f"{len(rows)} members",
        columns=[
            Column("family_no", "Family no."),
            Column("name", "Name"),
            Column("relation", "Relation"),
            Column("gender", "Gender"),
            Column("age", "Age", "int"),
            Column("phone", "Phone"),
            Column("area", "Area"),
            Column("education", "Education"),
            Column("status", "Status"),
        ],
        rows=rows,
        filename="member-list",
    )


def fy_for(public_id=None) -> FinancialYear:
    qs = FinancialYear.objects.all()
    fy = (
        qs.filter(public_id=public_id).first()
        if public_id
        else (qs.filter(is_current=True).first() or qs.first())
    )
    if fy is None:
        raise ValidationFailed(fields={"fy": ["Add a financial year in Settings first."]})
    return fy
