"""M10: statements agree with the journal, scoping, permissions and every output format."""

import csv
import io
import json
from datetime import date
from decimal import Decimal

import pytest
from django.test import Client
from django.utils import timezone
from openpyxl import load_workbook

from modules.identity.models import Role
from modules.masters.models import Area
from modules.organisation import services as org

pytestmark = pytest.mark.django_db

_counter = iter(range(10**6))
TODAY = timezone.localdate()


def call(client: Client, method: str, url: str, payload=None):
    kwargs: dict = {"content_type": "application/json"}
    if payload is not None:
        kwargs["data"] = json.dumps(payload)
    if method in ("post", "put"):
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"m10-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    if not resp.streaming and resp.content and "json" in resp.get("Content-Type", ""):
        return resp, json.loads(resp.content)
    return resp, None


def ok(client, method, url, payload=None):
    resp, body = call(client, method, url, payload)
    assert resp.status_code in (200, 201), body
    return body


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
    return _client(django_user_model, "treas10", "treasurer", [scs[0]])


@pytest.fixture
def accountant(django_user_model, scs):
    return _client(django_user_model, "acct10", "accountant", [scs[0]])


@pytest.fixture
def viewer(django_user_model, scs):
    return _client(django_user_model, "view10", "viewer", [scs[0]])


def _head(c, code, name, kind="income", parent=None):
    payload = {"code": code, "name": name, "kind": kind}
    if parent:
        payload["parent_id"] = parent["id"]
    return ok(c, "post", "/account-heads", payload)


def _voucher(c, sc, head, amount, kind="income", **over):
    payload = {
        "sub_committee_id": str(sc.public_id),
        "voucher_date": TODAY.isoformat(),
        "head_id": head["id"],
        "amount": amount,
        "mode": "cash",
        "party_name": "Collection box",
        **over,
    }
    return ok(c, "post", f"/vouchers?type={kind}", payload)


@pytest.fixture
def books(admin, scs, fy):
    """Masjid: cash opening 10,000; bank opening 50,000; income 1,500.50 (cash) and
    2,000 (bank); expense 700 (bank); a cancelled 999 income; an income edited from 300 to
    450. Madrassa: income 5,000 (cash)."""
    msj, mdr = scs
    inc = _head(admin, "INC", "Income")
    friday = _head(admin, "INC-01", "Friday collection", parent=inc)
    rent = _head(admin, "INC-02", "Shop rent", parent=inc)
    exp = _head(admin, "EXP", "Expenses", kind="expense")
    power = _head(admin, "EXP-01", "Electricity", kind="expense", parent=exp)
    ok(
        admin,
        "put",
        "/accounts/openings/cash",
        {
            "sub_committee_id": str(msj.public_id),
            "amount": "10000",
            "opening_date": fy.start_date.isoformat(),
        },
    )
    bank = ok(
        admin,
        "post",
        "/masters/bank-accounts",
        {
            "sub_committee_id": str(msj.public_id),
            "bank_name": "Kerala Gramin Bank",
            "ifsc": "KLGB0040123",
            "account_no": "40123100000123",
            "opening_balance": "50000",
            "opening_date": fy.start_date.isoformat(),
        },
    )
    _voucher(admin, msj, friday, "1500.50")
    _voucher(admin, msj, rent, "2000", mode="bank", bank_account_id=bank["id"], reference_no="UTR1")
    _voucher(admin, msj, power, "700", kind="expense", mode="bank", bank_account_id=bank["id"])
    cancelled = _voucher(admin, msj, friday, "999")
    ok(admin, "post", f"/vouchers/{cancelled['id']}/cancel", {"reason": "Entered twice"})
    edited = _voucher(admin, msj, friday, "300")
    ok(admin, "patch", f"/vouchers/{edited['id']}", {"version": edited["version"], "amount": "450"})
    _voucher(admin, mdr, friday, "5000")
    return {"inc": inc, "friday": friday, "exp": exp, "power": power, "bank": bank}


def _range(fy):
    return f"date_from={fy.start_date.isoformat()}&date_to={TODAY.isoformat()}"


def _money(v) -> Decimal:
    return Decimal(v) if v is not None else Decimal(0)


def _row(body, col, text):
    return next(r for r in body["rows"] if text in str(r[col]))


class TestStatements:
    def test_income_expenditure(self, admin, books, scs, fy):
        msj = scs[0].public_id
        body = ok(admin, "get", f"/reports/income-expenditure?{_range(fy)}&sub_committee_id={msj}")
        # Cancelled voucher is gone, the edit counts at its new amount.
        assert _money(_row(body, "head", "Friday collection")["amount"]) == Decimal("1950.50")
        assert _money(_row(body, "head", "Total income")["amount"]) == Decimal("3950.50")
        assert _money(_row(body, "head", "Total expenditure")["amount"]) == Decimal("700.00")
        assert body["totals"]["head"] == "Surplus"
        assert body["totals"]["amount"] == "3250.50"

    def test_all_subcommittees_by_default(self, admin, books, fy):
        body = ok(admin, "get", f"/reports/income-expenditure?{_range(fy)}")
        assert _money(_row(body, "head", "Total income")["amount"]) == Decimal("8950.50")
        assert body["subtitle"].startswith("All sub-committees")

    def test_receipts_payments_agree(self, admin, books, scs, fy):
        msj = scs[0].public_id
        body = ok(admin, "get", f"/reports/receipts-payments?{_range(fy)}&sub_committee_id={msj}")
        assert body["totals"]["receipts"] == body["totals"]["payments"]
        assert body["notes"] == []
        # Openings fall on the first day, inside the period: shown apart from receipts.
        assert any("entered in this period" in r["particulars"] for r in body["rows"])
        cash = [r for r in body["rows"] if "Cash in hand" in r["particulars"]]
        assert _money(cash[-1]["payments"]) == Decimal("10000") + Decimal("1950.50")
        bank = [r for r in body["rows"] if "XXXX0123" in r["particulars"]]
        assert _money(bank[-1]["payments"]) == Decimal("51300.00")

    def test_trial_balance_balances(self, admin, books):
        body = ok(admin, "get", "/reports/trial-balance")
        assert body["totals"]["debit"] == body["totals"]["credit"]
        assert Decimal(body["totals"]["debit"]) > 0

    def test_cash_book_running_balance(self, admin, books, scs, fy):
        msj = scs[0].public_id
        body = ok(admin, "get", f"/reports/cash-book?{_range(fy)}&sub_committee_id={msj}")
        rows = body["rows"]
        assert rows[0]["particulars"] == "Opening balance"
        bal = _money(rows[0]["balance"])
        for r in rows[1:]:
            bal += _money(r["in"]) - _money(r["out"])
            assert _money(r["balance"]) == bal
        assert body["totals"]["balance"] == "11950.50"
        assert any(r["particulars"].startswith("Reversal:") for r in rows)

    def test_cash_book_needs_subcommittee(self, admin, books, fy):
        resp, body = call(admin, "get", f"/reports/cash-book?{_range(fy)}")
        assert resp.status_code == 422
        assert "sub_committee_id" in body["error"]["fields"]

    def test_bank_book(self, admin, books, fy):
        bank = books["bank"]["id"]
        body = ok(admin, "get", f"/reports/bank-book?{_range(fy)}&bank_account_id={bank}")
        assert body["totals"]["balance"] == "51300.00"

    def test_head_ledger_includes_sub_heads(self, admin, books, fy):
        body = ok(admin, "get", f"/reports/head-ledger?{_range(fy)}&head_id={books['inc']['id']}")
        assert body["totals"]["balance"] == "8950.50"
        assert body["columns"][3]["label"] == "Income (₹)"
        exp = ok(admin, "get", f"/reports/head-ledger?{_range(fy)}&head_id={books['power']['id']}")
        assert exp["totals"]["balance"] == "700.00"

    def test_committee_statement(self, admin, books, fy):
        body = ok(admin, "get", f"/reports/committee-statement?{_range(fy)}")
        names = {r["sub_committee"]: r for r in body["rows"]}
        assert names["Madrassa"]["net"] == "5000.00"
        assert body["totals"]["income"] == "8950.50"

    def test_consolidated(self, admin, books, fy):
        body = ok(admin, "get", f"/dashboard/consolidated?fy={fy.public_id}")
        total = body["totals"]
        assert total["cy_i"] == "8950.50"
        assert total["cy_e"] == "700.00"
        assert total["cm_i"] == "8950.50"  # every voucher is dated today
        assert total["py_i"] == "0.00"

    def test_bad_range(self, admin, books):
        resp, body = call(
            admin, "get", "/reports/income-expenditure?date_from=2026-05-01&date_to=2026-04-01"
        )
        assert resp.status_code == 422
        assert "date_to" in body["error"]["fields"]

    def test_unknown_report(self, admin, books):
        resp, _ = call(admin, "get", "/reports/salaries")
        assert resp.status_code == 404


class TestScope:
    def test_treasurer_sees_only_own_subcommittee(self, treasurer, books, fy):
        body = ok(treasurer, "get", f"/reports/committee-statement?{_range(fy)}")
        assert [r["sub_committee"] for r in body["rows"]] == ["Juma Masjid"]
        dash = ok(treasurer, "get", "/dashboard/consolidated")
        assert [r["sub_committee"] for r in dash["rows"]] == ["Juma Masjid"]
        tb = ok(treasurer, "get", "/reports/trial-balance")
        assert tb["totals"]["debit"] == tb["totals"]["credit"]

    def test_treasurer_cannot_ask_for_other_subcommittee(self, treasurer, books, scs, fy):
        mdr = scs[1].public_id
        resp, _body = call(
            treasurer, "get", f"/reports/income-expenditure?{_range(fy)}&sub_committee_id={mdr}"
        )
        assert resp.status_code == 422

    def test_bank_book_of_other_subcommittee_is_hidden(self, django_user_model, books, scs, fy):
        other = _client(django_user_model, "treas10b", "treasurer", [scs[1]])
        bank = books["bank"]["id"]
        resp, _ = call(other, "get", f"/reports/bank-book?{_range(fy)}&bank_account_id={bank}")
        assert resp.status_code == 404


class TestFormats:
    def test_csv(self, admin, books, fy):
        resp, _ = call(admin, "get", f"/reports/committee-statement?{_range(fy)}&format=csv")
        assert resp.status_code == 200
        text = b"".join(resp.streaming_content).decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        assert rows[0][0] == "Sub-committee"
        assert rows[-1][0] == "Total"
        assert rows[-1][1] == "8,950.50"

    def test_xlsx(self, admin, books, fy):
        resp, _ = call(admin, "get", f"/reports/income-expenditure?{_range(fy)}&format=xlsx")
        assert resp.status_code == 200
        ws = load_workbook(io.BytesIO(resp.content)).active
        values = [c for row in ws.iter_rows(values_only=True) for c in row if c is not None]
        assert "Income and expenditure statement" in values
        assert 8950.5 in values

    def test_pdf(self, admin, books, fy):
        resp, _ = call(admin, "get", f"/reports/receipts-payments?{_range(fy)}&format=pdf")
        assert resp.status_code == 200
        assert resp.content.startswith(b"%PDF")
        assert resp["Content-Disposition"].startswith("attachment")


class TestPermissions:
    def test_viewer_can_view_not_export(self, viewer, books, fy):
        ok(viewer, "get", f"/reports/income-expenditure?{_range(fy)}")
        resp, _ = call(viewer, "get", f"/reports/income-expenditure?{_range(fy)}&format=csv")
        assert resp.status_code == 403
        resp, _ = call(viewer, "get", "/dashboard/consolidated?format=pdf")
        assert resp.status_code == 403

    def test_viewer_cannot_list_families(self, viewer, books):
        resp, _ = call(viewer, "get", "/reports/family-list")
        assert resp.status_code == 403


class TestPeopleLists:
    @pytest.fixture
    def family(self, admin, books):
        area = Area.objects.create(name="Kottakkal East")
        ok(
            admin,
            "post",
            "/families",
            {
                "house_name": "Puthanpurayil",
                "area_id": str(area.public_id),
                "ward_no": 4,
                "phone": "",
                "head": {
                    "name": "Muhammed Ali K",
                    "gender": "male",
                    "dob": "1970-05-10",
                    "phone": "9847012345",
                },
            },
        )
        return area

    def test_admin_sees_contact(self, admin, family):
        body = ok(admin, "get", "/reports/member-list")
        assert body["rows"][0]["phone"] == "+919847012345"
        fam = ok(admin, "get", f"/reports/family-list?area_id={family.public_id}")
        assert fam["rows"][0]["head_name"] == "Muhammed Ali K"
        assert fam["rows"][0]["area"] == "Kottakkal East"

    def test_accountant_sees_masked_phone_and_cannot_export(self, accountant, family):
        body = ok(accountant, "get", "/reports/member-list")
        assert body["rows"][0]["phone"].endswith("2345")
        assert "98470" not in body["rows"][0]["phone"]
        resp, _ = call(accountant, "get", "/reports/member-list?format=csv")
        assert resp.status_code == 403

    def test_member_list_age_gender_filters(self, admin, family):
        # The head was born in 1970.
        body = ok(admin, "get", "/reports/member-list?age_min=40&gender=male")
        assert [r["name"] for r in body["rows"]] == ["Muhammed Ali K"]
        assert "education" in [c["key"] for c in body["columns"]]
        body = ok(admin, "get", "/reports/member-list?age_max=30")
        assert body["rows"] == []
        resp, _ = call(admin, "get", "/reports/member-list?age_min=50&age_max=20")
        assert resp.status_code == 422
        resp, _ = call(admin, "get", "/reports/member-list?gender=x")
        assert resp.status_code == 422

    def test_bad_status(self, admin, family):
        resp, _body = call(admin, "get", "/reports/family-list?status=gone")
        assert resp.status_code == 422


class TestBackgroundJobs:
    def test_large_download_runs_in_background(
        self, admin, books, fy, monkeypatch, django_capture_on_commit_callbacks, settings, tmp_path
    ):
        settings.FILE_STORAGE_ROOT = tmp_path
        monkeypatch.setattr("modules.reports.api.MAX_SYNC_ROWS", 1)
        with django_capture_on_commit_callbacks(execute=True):
            resp, body = call(admin, "get", f"/reports/committee-statement?{_range(fy)}&format=csv")
        assert resp.status_code == 202
        assert body["status"] == "queued"
        job = ok(admin, "get", f"/report-jobs/{body['id']}")
        assert job["status"] == "done"
        assert job["row_count"] == 2
        resp, _ = call(admin, "get", f"/report-jobs/{body['id']}/download")
        assert resp.status_code == 200
        text = b"".join(resp.streaming_content).decode("utf-8-sig")
        assert "Madrassa" in text
        assert text.splitlines()[-1].startswith("Total")

    def test_job_is_private_to_its_user(
        self, admin, treasurer, books, fy, monkeypatch, django_capture_on_commit_callbacks
    ):
        monkeypatch.setattr("modules.reports.api.MAX_SYNC_ROWS", 0)
        with django_capture_on_commit_callbacks(execute=False):
            _resp, body = call(admin, "get", "/reports/trial-balance?format=xlsx")
        resp, _ = call(treasurer, "get", f"/report-jobs/{body['id']}")
        assert resp.status_code == 404
        resp, _ = call(admin, "get", f"/report-jobs/{body['id']}/download")
        assert resp.status_code == 404  # still queued

    def test_pdf_has_a_row_limit(self, admin, books, fy, monkeypatch):
        monkeypatch.setattr("modules.reports.table.MAX_PDF_ROWS", 1)
        resp, body = call(admin, "get", f"/reports/committee-statement?{_range(fy)}&format=pdf")
        assert resp.status_code == 413
        assert "Excel or CSV" in body["error"]["message"]


def test_screen_shows_at_most_1000_rows():
    from modules.reports.table import Column, Table

    t = Table(
        title="Big",
        columns=[Column("n", "N", "int")],
        rows=[{"n": i} for i in range(1500)],
        strong_rows={5, 1200},
    )
    out = t.as_json()
    assert len(out["rows"]) == 1000
    assert out["row_count"] == 1500
    assert out["strong_rows"] == [5]
    assert "first 1000 of 1500" in out["notes"][-1]
