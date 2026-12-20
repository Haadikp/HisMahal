"""M7: heads, double-entry posting, BR-1 to BR-7, opening balances, attachments, PDF."""

import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import Sum
from django.test import Client
from django.utils import timezone

from core.models import AuditEvent
from modules.accounts.models import JournalEntry, JournalLine, LedgerAccount, Voucher
from modules.identity.models import Role
from modules.organisation import services as org

pytestmark = pytest.mark.django_db

_counter = iter(range(10**6))
TODAY = timezone.localdate()


def call(client: Client, method: str, url: str, payload=None, **extra):
    kwargs = {"content_type": "application/json", **extra}
    if payload is not None:
        kwargs["data"] = json.dumps(payload)
    if method == "post" and "HTTP_IDEMPOTENCY_KEY" not in kwargs:
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"m7-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    if resp.content and "json" in resp.get("Content-Type", ""):
        return resp, json.loads(resp.content)
    return resp, None


@pytest.fixture
def fy(admin_user_obj):
    start = date(TODAY.year if TODAY.month >= 4 else TODAY.year - 1, 4, 1)
    return org.create_financial_year(start, user=admin_user_obj)


@pytest.fixture
def scs(admin_user_obj, fy):
    a = org.create_subcommittee(
        {"name": "Juma Masjid", "kind": "masjid", "code": "MSJ"}, user=admin_user_obj
    )
    b = org.create_subcommittee(
        {"name": "Madrassa", "kind": "madrassa", "code": "MDR"}, user=admin_user_obj
    )
    return a, b


@pytest.fixture
def admin(admin_user_obj):
    c = Client()
    c.force_login(admin_user_obj)
    return c


def _client(django_user_model, username, role_code, scs=()):
    user = django_user_model.objects.create_user(username=username, password="x" * 14)
    user.role = Role.objects.get(code=role_code)
    user.save()
    user.sub_committees.set(scs)
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def treasurer(django_user_model, scs):
    return _client(django_user_model, "treas7", "treasurer", [scs[0]])


@pytest.fixture
def accountant(django_user_model, scs):
    return _client(django_user_model, "acct7", "accountant", [scs[0]])


def _head(c, code, name, kind="income", parent=None, sc=None):
    payload = {"code": code, "name": name, "kind": kind}
    if parent:
        payload["parent_id"] = parent["id"]
    if sc:
        payload["sub_committee_id"] = str(sc.public_id)
    resp, body = call(c, "post", "/account-heads", payload)
    assert resp.status_code == 201, body
    return body


@pytest.fixture
def heads(admin):
    inc = _head(admin, "INC", "Income")
    friday = _head(admin, "INC-01", "Friday collection", parent=inc)
    exp = _head(admin, "EXP", "Expenses", kind="expense")
    power = _head(admin, "EXP-01", "Electricity", kind="expense", parent=exp)
    return {"inc": inc, "friday": friday, "exp": exp, "power": power}


@pytest.fixture
def bank(admin, scs):
    resp, body = call(
        admin,
        "post",
        "/masters/bank-accounts",
        {
            "sub_committee_id": str(scs[0].public_id),
            "bank_name": "Kerala Gramin Bank",
            "ifsc": "KLGB0040123",
            "account_no": "40123100000123",
        },
    )
    assert resp.status_code == 201, body
    return body


def _voucher(c, sc, head, kind="income", **over):
    payload = {
        "sub_committee_id": str(sc.public_id),
        "voucher_date": TODAY.isoformat(),
        "head_id": head["id"],
        "amount": "1500.50",
        "mode": "cash",
        "party_name": "Friday collection box",
        **over,
    }
    return call(c, "post", f"/vouchers?type={kind}", payload)


def _balance(ledger_filter) -> Decimal:
    agg = JournalLine.objects.filter(**ledger_filter).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (agg["d"] or Decimal(0)) - (agg["c"] or Decimal(0))


def _assert_books_balance():
    agg = JournalLine.objects.aggregate(d=Sum("debit"), c=Sum("credit"))
    assert agg["d"] == agg["c"]


class TestHeads:
    def test_tree_rules(self, admin, heads, scs):
        assert heads["friday"]["level"] == 2
        l3 = _head(admin, "INC-01-A", "Main masjid box", parent=heads["friday"])
        assert l3["level"] == 3
        resp, body = call(
            admin,
            "post",
            "/account-heads",
            {"code": "X4", "name": "Too deep", "kind": "income", "parent_id": l3["id"]},
        )
        assert resp.status_code == 422
        resp, body = call(
            admin,
            "post",
            "/account-heads",
            {
                "code": "X5",
                "name": "Wrong kind",
                "kind": "expense",
                "parent_id": heads["inc"]["id"],
            },
        )
        assert resp.status_code == 422
        assert "kind" in body["error"]["fields"]

    def test_code_unique_per_subcommittee_case_insensitive(self, admin, heads, scs):
        resp, _body = call(
            admin, "post", "/account-heads", {"code": "inc-01", "name": "Dup", "kind": "income"}
        )
        assert resp.status_code == 409
        # The same code is fine for a sub-committee's own head.
        _head(admin, "INC-01", "Madrassa fees", sc=scs[1])

    def test_scope_hides_other_subcommittee_heads(self, admin, treasurer, heads, scs):
        _head(admin, "MDR-1", "Madrassa fees", sc=scs[1])
        _head(admin, "MSJ-1", "Masjid rent", sc=scs[0])
        _resp, body = call(treasurer, "get", "/account-heads")
        codes = {h["code"] for h in body}
        assert "MSJ-1" in codes
        assert "INC" in codes
        assert "MDR-1" not in codes

    def test_treasurer_cannot_add_global_head(self, treasurer, scs):
        resp, body = call(
            treasurer, "post", "/account-heads", {"code": "G1", "name": "Global", "kind": "income"}
        )
        assert resp.status_code == 422
        resp, body = call(
            treasurer,
            "post",
            "/account-heads",
            {
                "code": "S1",
                "name": "Mine",
                "kind": "income",
                "sub_committee_id": str(scs[0].public_id),
            },
        )
        assert resp.status_code == 201, body

    def test_head_with_entries_cannot_be_deleted_or_get_children(self, admin, heads, scs):
        _voucher(admin, scs[0], heads["friday"])
        resp, _ = call(admin, "delete", f"/account-heads/{heads['friday']['id']}")
        assert resp.status_code == 409
        resp, _body = call(
            admin,
            "post",
            "/account-heads",
            {"code": "X9", "name": "Child", "kind": "income", "parent_id": heads["friday"]["id"]},
        )
        assert resp.status_code == 422

    def test_postable_lists_only_leaves(self, admin, heads):
        _, body = call(admin, "get", "/account-heads?kind=income&postable=true")
        assert [h["code"] for h in body] == ["INC-01"]


class TestVouchers:
    def test_income_posts_balanced_journal_and_number(self, admin, heads, scs, fy):
        resp, v = _voucher(admin, scs[0], heads["friday"])
        assert resp.status_code == 201, v
        assert v["voucher_no"] == f"MSJ/{fy.label}/INC/0001"
        assert v["amount_in_words"] == "Rupees One Thousand Five Hundred and Fifty Paise Only"
        entry = JournalEntry.objects.get(voucher__public_id=v["id"])
        lines = {
            ln.ledger_account.type: (ln.debit, ln.credit)
            for ln in entry.lines.select_related("ledger_account")
        }
        assert lines == {"cash": (Decimal("1500.50"), 0), "head": (0, Decimal("1500.50"))}
        resp, v2 = _voucher(admin, scs[0], heads["friday"])
        assert v2["voucher_no"].endswith("/0002")
        resp, v3 = _voucher(admin, scs[1], heads["friday"])
        assert v3["voucher_no"] == f"MDR/{fy.label}/INC/0001"

    def test_expense_by_bank_credits_bank(self, admin, heads, scs, bank):
        resp, v = _voucher(
            admin,
            scs[0],
            heads["power"],
            kind="expense",
            mode="cheque",
            bank_account_id=bank["id"],
            reference_no="000123",
            amount="2300",
        )
        assert resp.status_code == 201, v
        assert v["bank_account"]["masked_number"] == "XXXX0123"
        assert _balance({"ledger_account__bank_account__public_id": bank["id"]}) == Decimal("-2300")
        _assert_books_balance()

    def test_rules_on_create(self, admin, heads, scs, bank):
        # Non-cash needs a bank account (FR-7.2).
        resp, body = _voucher(admin, scs[0], heads["friday"], mode="upi")
        assert "bank_account_id" in body["error"]["fields"]
        # BR-6: bank of another sub-committee.
        resp, body = _voucher(
            admin, scs[1], heads["friday"], mode="bank", bank_account_id=bank["id"]
        )
        assert "bank_account_id" in body["error"]["fields"]
        # BR-5: head of another sub-committee.
        other = _head(admin, "MDR-9", "Fees", sc=scs[1])
        resp, body = _voucher(admin, scs[0], other)
        assert "head_id" in body["error"]["fields"]
        # Parent heads take no postings; kinds must match.
        resp, body = _voucher(admin, scs[0], heads["inc"])
        assert "head_id" in body["error"]["fields"]
        resp, body = _voucher(admin, scs[0], heads["power"])
        assert "head_id" in body["error"]["fields"]
        # Amount and date rules.
        for amount in ("0", "-50", "10.005", "10000000000"):
            resp, body = _voucher(admin, scs[0], heads["friday"], amount=amount)
            assert resp.status_code == 422, amount
        resp, body = _voucher(
            admin, scs[0], heads["friday"], voucher_date=(TODAY + timedelta(days=1)).isoformat()
        )
        assert "voucher_date" in body["error"]["fields"]
        resp, body = _voucher(admin, scs[0], heads["friday"], voucher_date="2001-01-01")
        assert "voucher_date" in body["error"]["fields"]
        assert Voucher.objects.count() == 0

    def test_locked_month_blocks_create_edit_and_db(self, admin, admin_user_obj, heads, scs):
        resp, v = _voucher(admin, scs[0], heads["friday"])
        org.lock_period(scs[0], TODAY, user=admin_user_obj)
        resp, body = _voucher(admin, scs[0], heads["friday"])
        assert resp.status_code == 422
        assert "locked" in body["error"]["fields"]["voucher_date"][0]
        resp, body = call(
            admin, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "amount": "99"}
        )
        assert resp.status_code == 422
        # Narration is not a posting field, so it can still be corrected (BR-7).
        resp, body = call(
            admin, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "narration": "Box 2"}
        )
        assert resp.status_code == 200, body
        # The database refuses even if application code is bypassed (BR-2).
        with pytest.raises(IntegrityError), transaction.atomic():
            Voucher.objects.filter(public_id=v["id"]).update(amount=Decimal("1"))

    def test_edit_reverses_and_reposts_keeping_number(self, admin, heads, scs):
        _, v = _voucher(admin, scs[0], heads["friday"])
        resp, body = call(
            admin, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "amount": "2000"}
        )
        assert resp.status_code == 200, body
        assert body["voucher_no"] == v["voucher_no"]
        assert body["version"] == v["version"] + 1
        entries = JournalEntry.objects.filter(voucher__public_id=v["id"]).order_by("id")
        assert [e.source for e in entries] == ["voucher", "reversal", "voucher"]
        cash = {"ledger_account__type": "cash", "sub_committee": scs[0]}
        assert _balance(cash) == Decimal("2000")
        ev = AuditEvent.objects.filter(table="vouchers", action="update").latest("at")
        assert ev.old_values == {"amount": "1500.50"}
        # Stale copy is refused.
        resp, body = call(
            admin, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "amount": "1"}
        )
        assert resp.status_code == 409

    def test_optional_amount_lock_after_days(self, admin, treasurer, admin_user_obj, heads, scs):
        # FR-7.4: off by default, so an old voucher's amount can still be changed.
        _, v = _voucher(treasurer, scs[0], heads["friday"])
        Voucher.objects.filter(public_id=v["id"]).update(
            created_at=timezone.now() - timedelta(days=8)
        )
        resp, v = call(
            treasurer, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "amount": "1600"}
        )
        assert resp.status_code == 200, v
        # Turn the rule on: 7 days.
        profile = org.get_profile()
        org.update_profile(
            {"amount_lock_days": 7}, user=admin_user_obj, expected_version=profile.version
        )
        resp, body = call(
            treasurer, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "amount": "1700"}
        )
        assert resp.status_code == 422, body
        assert "locked 7 days" in body["error"]["fields"]["amount"][0]
        # Other fields are still editable, and an unchanged amount is not refused.
        resp, v = call(
            treasurer,
            "patch",
            f"/vouchers/{v['id']}",
            {"version": v["version"], "amount": v["amount"], "narration": "Box 3"},
        )
        assert resp.status_code == 200, v
        # A new voucher is not locked yet.
        _, fresh = _voucher(treasurer, scs[0], heads["friday"])
        resp, body = call(
            treasurer,
            "patch",
            f"/vouchers/{fresh['id']}",
            {"version": fresh["version"], "amount": "10"},
        )
        assert resp.status_code == 200, body
        # A Super Admin may still correct the old one.
        resp, body = call(
            admin, "patch", f"/vouchers/{v['id']}", {"version": v["version"], "amount": "1700"}
        )
        assert resp.status_code == 200, body

    def test_cancel_reverses_and_keeps_number(self, admin, heads, scs):
        _, v = _voucher(admin, scs[0], heads["friday"])
        resp, body = call(admin, "post", f"/vouchers/{v['id']}/cancel", {"reason": "Entered twice"})
        assert resp.status_code == 200, body
        assert body["status"] == "cancelled"
        assert _balance({"ledger_account__type": "cash"}) == 0
        resp, body = call(admin, "post", f"/vouchers/{v['id']}/cancel", {"reason": "Again please"})
        assert resp.status_code == 409
        resp, body = call(admin, "patch", f"/vouchers/{v['id']}", {"version": 99, "narration": "x"})
        assert resp.status_code in (409,)
        # Next voucher does not reuse the number (BR-4).
        _, v2 = _voucher(admin, scs[0], heads["friday"])
        assert v2["voucher_no"].endswith("/0002")

    def test_cancel_after_lock_is_dated_today(self, admin, admin_user_obj, heads, scs, fy):
        # Voucher in an earlier month that is then locked; reversal must go to the current month.
        first = max(fy.start_date, TODAY.replace(day=1) - timedelta(days=1)).replace(day=1)
        if first.month == TODAY.month:
            pytest.skip("Financial year started this month")
        _, v = _voucher(admin, scs[0], heads["friday"], voucher_date=first.isoformat())
        org.lock_period(scs[0], first, user=admin_user_obj)
        resp, body = call(
            admin, "post", f"/vouchers/{v['id']}/cancel", {"reason": "Wrong head used"}
        )
        assert resp.status_code == 200, body
        rev = JournalEntry.objects.get(voucher__public_id=v["id"], source="reversal")
        assert rev.entry_date == TODAY

    def test_accountant_cannot_cancel(self, admin, accountant, heads, scs):
        _, v = _voucher(admin, scs[0], heads["friday"])
        resp, _ = call(
            accountant, "post", f"/vouchers/{v['id']}/cancel", {"reason": "Mistake made"}
        )
        assert resp.status_code == 403

    def test_scope_idor_returns_404(self, admin, treasurer, heads, scs):
        _, theirs = _voucher(admin, scs[1], heads["friday"])
        resp, _ = call(treasurer, "get", f"/vouchers/{theirs['id']}")
        assert resp.status_code == 404
        resp, _body = _voucher(treasurer, scs[1], heads["friday"])
        assert resp.status_code == 422
        _, mine = _voucher(treasurer, scs[0], heads["friday"])
        _, listing = call(treasurer, "get", "/vouchers?type=income")
        assert [i["id"] for i in listing["items"]] == [mine["id"]]

    def test_double_submit_creates_one_voucher(self, admin, heads, scs):
        key = "same-key-0001"
        payload = {
            "sub_committee_id": str(scs[0].public_id),
            "voucher_date": TODAY.isoformat(),
            "head_id": heads["friday"]["id"],
            "amount": "100",
            "mode": "cash",
        }
        r1, b1 = call(admin, "post", "/vouchers?type=income", payload, HTTP_IDEMPOTENCY_KEY=key)
        _r2, b2 = call(admin, "post", "/vouchers?type=income", payload, HTTP_IDEMPOTENCY_KEY=key)
        assert r1.status_code == 201
        assert b2["id"] == b1["id"]
        assert Voucher.objects.count() == 1

    def test_filters(self, admin, heads, scs):
        _voucher(admin, scs[0], heads["friday"], party_name="Abdul Kareem")
        _voucher(admin, scs[1], heads["friday"], party_name="Basheer")
        _, body = call(admin, "get", f"/vouchers?type=income&sub_committee_id={scs[1].public_id}")
        assert [i["party_name"] for i in body["items"]] == ["Basheer"]
        _, body = call(admin, "get", "/vouchers?type=income&q=kareem")
        assert body["total"] == 1
        _, body = call(admin, "get", f"/vouchers?type=income&head_id={heads['inc']['id']}")
        assert body["total"] == 2
        _, body = call(admin, "get", "/vouchers?type=expense")
        assert body["total"] == 0


class TestDatabaseGuards:
    def test_unbalanced_journal_is_refused_at_commit(self, admin, heads, scs):
        _voucher(admin, scs[0], heads["friday"])
        la = LedgerAccount.objects.get(type="cash", sub_committee=scs[0])
        with pytest.raises(DatabaseError, match="MM_UNBALANCED"), transaction.atomic():
            e = JournalEntry.objects.create(
                sub_committee=scs[0], entry_date=TODAY, source="opening"
            )
            JournalLine.objects.create(
                entry=e, ledger_account=la, sub_committee=scs[0], entry_date=TODAY, debit=5
            )
            with connection.cursor() as cur:
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")

    def test_journal_is_append_only_and_vouchers_not_deletable(self, admin, heads, scs):
        _, v = _voucher(admin, scs[0], heads["friday"])
        with pytest.raises(DatabaseError, match="MM_APPEND_ONLY"), transaction.atomic():
            JournalLine.objects.all().update(debit=1)
        with (
            pytest.raises(DatabaseError, match="MM_APPEND_ONLY"),
            transaction.atomic(),
            connection.cursor() as cur,
        ):
            cur.execute("DELETE FROM journal_lines")
        with (
            pytest.raises(DatabaseError, match="MM_APPEND_ONLY"),
            transaction.atomic(),
            connection.cursor() as cur,
        ):
            cur.execute("DELETE FROM vouchers")
        with pytest.raises(IntegrityError, match="MM_VOUCHER_FIXED"), transaction.atomic():
            Voucher.objects.filter(public_id=v["id"]).update(voucher_no="X/1")

    def test_line_must_use_own_subcommittee_ledger(self, admin, heads, scs):
        _voucher(admin, scs[0], heads["friday"])
        _voucher(admin, scs[1], heads["friday"])
        other_cash = LedgerAccount.objects.get(type="cash", sub_committee=scs[1])
        with pytest.raises(IntegrityError, match="MM_LEDGER_SCOPE"), transaction.atomic():
            e = JournalEntry.objects.create(
                sub_committee=scs[0], entry_date=TODAY, source="opening"
            )
            JournalLine.objects.create(
                entry=e, ledger_account=other_cash, sub_committee=scs[0], entry_date=TODAY, debit=5
            )

    def test_rls_on_vouchers_and_lines(self, admin, heads, scs):
        _voucher(admin, scs[0], heads["friday"])
        _voucher(admin, scs[1], heads["friday"])
        with connection.cursor() as cur:
            cur.execute("SELECT set_config('app.subcommittees', %s, true)", [str(scs[0].pk)])
            cur.execute("SELECT count(*) FROM vouchers")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT count(*) FROM journal_lines")
            assert cur.fetchone()[0] == 2
            cur.execute("SELECT set_config('app.subcommittees', '', true)")


class TestOpeningBalances:
    def test_bank_opening_posts_and_changes_by_reversal(self, admin, scs, fy):
        resp, acc = call(
            admin,
            "post",
            "/masters/bank-accounts",
            {
                "sub_committee_id": str(scs[0].public_id),
                "bank_name": "SBI",
                "ifsc": "SBIN0001234",
                "account_no": "301234567890",
                "opening_balance": "50000",
                "opening_date": fy.start_date.isoformat(),
            },
        )
        assert resp.status_code == 201, acc
        bank_filter = {"ledger_account__bank_account__public_id": acc["id"]}
        assert _balance(bank_filter) == Decimal("50000")
        resp, acc = call(
            admin,
            "patch",
            f"/masters/bank-accounts/{acc['id']}",
            {"version": acc["version"], "opening_balance": "45000"},
        )
        assert resp.status_code == 200, acc
        assert _balance(bank_filter) == Decimal("45000")
        _assert_books_balance()

    def test_cash_opening(self, admin, scs, fy):
        payload = {
            "sub_committee_id": str(scs[0].public_id),
            "amount": "1200",
            "opening_date": fy.start_date.isoformat(),
        }
        resp, body = call(admin, "put", "/accounts/openings/cash", payload)
        assert resp.status_code == 200, body
        assert body["amount"] == "1200.00"
        resp, body = call(admin, "put", "/accounts/openings/cash", {**payload, "amount": "0"})
        assert body["amount"] == "0"
        assert _balance({"ledger_account__type": "cash"}) == 0
        _, rows = call(admin, "get", "/accounts/openings")
        assert {r["kind"] for r in rows} == {"cash"}

    def test_opening_date_must_be_in_open_year(self, admin, scs):
        payload = {
            "sub_committee_id": str(scs[0].public_id),
            "amount": "10",
            "opening_date": "2001-04-01",
        }
        resp, _body = call(admin, "put", "/accounts/openings/cash", payload)
        assert resp.status_code == 422


def _png() -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "green").save(buf, format="PNG")
    return buf.getvalue()


PNG = _png()


class TestAttachmentsAndPdf:
    def test_upload_limit_and_download(self, admin, heads, scs, tmp_path, settings):
        settings.FILE_STORAGE_ROOT = tmp_path
        _, v = _voucher(admin, scs[0], heads["friday"])
        url = f"/api/v1/vouchers/{v['id']}/files"
        for i in range(5):
            resp = admin.post(
                url,
                {"file": SimpleUploadedFile(f"r{i}.png", PNG, "image/png")},
                HTTP_IDEMPOTENCY_KEY=f"file-key-{i:08d}",
            )
            assert resp.status_code == 201, resp.content
        resp = admin.post(
            url,
            {"file": SimpleUploadedFile("r6.png", PNG, "image/png")},
            HTTP_IDEMPOTENCY_KEY="file-key-00000006",
        )
        assert resp.status_code == 422
        _, body = call(admin, "get", f"/vouchers/{v['id']}")
        fid = body["attachments"][0]["id"]
        resp = admin.get(f"{url}/{fid}")
        assert resp.status_code == 200
        assert resp["Content-Disposition"].startswith("attachment")

    def test_pdf(self, admin, heads, scs):
        _, v = _voucher(admin, scs[0], heads["friday"], amount="123456.75")
        resp = admin.get(f"/api/v1/vouchers/{v['id']}/pdf")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/pdf"
        assert resp.content.startswith(b"%PDF")
