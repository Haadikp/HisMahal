"""M3 masters: CRUD, duplicates, in-use protection, education links, bank account privacy."""

import json
from datetime import date

import pytest
from django.db import connection
from django.test import Client

from core.models import AuditEvent
from modules.identity.models import Role
from modules.masters.models import Area, BankAccount
from modules.organisation import services as org

pytestmark = pytest.mark.django_db

_counter = iter(range(10**6))


def call(client: Client, method: str, url: str, payload=None):
    kwargs = {"content_type": "application/json"}
    if payload is not None:
        kwargs["data"] = json.dumps(payload)
    if method == "post":
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"m3-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    return resp, (json.loads(resp.content) if resp.content else None)


@pytest.fixture
def admin(admin_user_obj):
    c = Client()
    c.force_login(admin_user_obj)
    return c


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
def fy(admin_user_obj):
    # Opening balances post to the books, so their date must be in a financial year.
    return org.create_financial_year(date(2026, 4, 1), user=admin_user_obj)


def _client_with_role(django_user_model, username, role_code, scs=()):
    user = django_user_model.objects.create_user(username=username, password="x" * 14)
    user.role = Role.objects.get(code=role_code)
    user.save()
    user.sub_committees.set(scs)
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def viewer(django_user_model, scs):
    return _client_with_role(django_user_model, "viewer1", "viewer", [scs[0]])


@pytest.fixture
def accountant(django_user_model, scs):
    return _client_with_role(django_user_model, "acct1", "accountant", [scs[0]])


@pytest.fixture
def treasurer(django_user_model, scs):
    return _client_with_role(django_user_model, "treas1", "treasurer", [scs[0]])


class TestSimpleMasters:
    def test_designation_crud_and_audit(self, admin):
        resp, body = call(admin, "post", "/masters/designations", {"name": "  President  "})
        assert resp.status_code == 201, body
        assert body["name"] == "President"
        pid = body["id"]
        resp, body = call(
            admin,
            "patch",
            f"/masters/designations/{pid}",
            {"version": body["version"], "name_ml": "പ്രസിഡന്റ്"},
        )
        assert resp.status_code == 200, body
        assert body["name_ml"] == "പ്രസിഡന്റ്"
        assert body["version"] == 2
        resp, body = call(admin, "get", "/masters/designations?q=pres")
        assert body["total"] == 1
        assert AuditEvent.objects.filter(table="designations", action="update").exists()

    def test_duplicate_name_is_case_insensitive(self, admin):
        call(admin, "post", "/masters/designations", {"name": "Secretary"})
        resp, body = call(admin, "post", "/masters/designations", {"name": "secretary"})
        assert resp.status_code == 409
        assert body["error"]["code"] == "duplicate"

    def test_stale_version(self, admin):
        _, body = call(admin, "post", "/masters/areas", {"name": "Kottakkal", "ward_no": 5})
        pid, v = body["id"], body["version"]
        call(admin, "patch", f"/masters/areas/{pid}", {"version": v, "ward_no": 6})
        resp, body = call(admin, "patch", f"/masters/areas/{pid}", {"version": v, "ward_no": 7})
        assert resp.status_code == 409
        assert body["error"]["code"] == "stale_version"

    def test_validation(self, admin):
        resp, _ = call(admin, "post", "/masters/areas", {"name": "<b>x</b>"})
        assert resp.status_code == 422
        resp, _ = call(admin, "post", "/masters/areas", {"name": "Ward", "ward_no": 0})
        assert resp.status_code == 422
        resp, _ = call(admin, "post", "/masters/areas", {"name": "Ward", "extra": 1})
        assert resp.status_code == 422

    def test_delete_restore_and_name_reuse(self, admin):
        _, body = call(admin, "post", "/masters/areas", {"name": "Tirur"})
        pid = body["id"]
        resp, _ = call(admin, "delete", f"/masters/areas/{pid}")
        assert resp.status_code == 204
        _, body = call(admin, "get", "/masters/areas")
        assert body["total"] == 0
        _, body = call(admin, "get", "/masters/areas?include_deleted=true")
        assert body["total"] == 1
        # The name is free again once deleted, so restoring the old row now clashes.
        call(admin, "post", "/masters/areas", {"name": "TIRUR"})
        resp, body = call(admin, "post", f"/masters/areas/{pid}/restore")
        assert resp.status_code == 409
        assert Area.all_objects.get(public_id=pid).is_deleted

    def test_viewer_has_no_masters_access(self, viewer):
        resp, _ = call(viewer, "get", "/masters/designations")
        assert resp.status_code == 403

    def test_accountant_reads_but_cannot_write(self, accountant, admin):
        viewer = accountant
        call(admin, "post", "/masters/designations", {"name": "Treasurer"})
        resp, body = call(viewer, "get", "/masters/designations")
        assert resp.status_code == 200
        assert body["total"] == 1
        resp, _ = call(viewer, "post", "/masters/designations", {"name": "X"})
        assert resp.status_code == 403
        pid = body["items"][0]["id"]
        resp, _ = call(viewer, "delete", f"/masters/designations/{pid}")
        assert resp.status_code == 403

    def test_anonymous_is_rejected(self):
        resp, _ = call(Client(), "get", "/masters/areas")
        assert resp.status_code == 401


class TestEducation:
    def test_three_linked_levels(self, admin):
        _, lvl = call(admin, "post", "/masters/education/levels", {"name": "Degree", "order": 3})
        _, cat = call(
            admin, "post", f"/masters/education/levels/{lvl['id']}/categories", {"name": "B.Tech"}
        )
        assert cat["level_id"] == lvl["id"]
        _, spec = call(
            admin,
            "post",
            f"/masters/education/categories/{cat['id']}/specs",
            {"name": "Computer Science"},
        )
        assert spec["category_id"] == cat["id"]
        resp, body = call(admin, "get", f"/masters/education/levels/{lvl['id']}/categories")
        assert [c["name"] for c in body] == ["B.Tech"]
        # Same category name under another level is fine; under the same level it is not.
        _, lvl2 = call(admin, "post", "/masters/education/levels", {"name": "Diploma"})
        resp, _ = call(
            admin, "post", f"/masters/education/levels/{lvl2['id']}/categories", {"name": "B.Tech"}
        )
        assert resp.status_code == 201
        resp, _ = call(
            admin, "post", f"/masters/education/levels/{lvl['id']}/categories", {"name": "b.tech"}
        )
        assert resp.status_code == 409

    def test_parent_in_use_cannot_be_deleted(self, admin):
        _, lvl = call(admin, "post", "/masters/education/levels", {"name": "Plus Two"})
        _, cat = call(
            admin, "post", f"/masters/education/levels/{lvl['id']}/categories", {"name": "Science"}
        )
        resp, body = call(admin, "delete", f"/masters/education/levels/{lvl['id']}")
        assert resp.status_code == 409
        assert body["error"]["code"] == "in_use"
        assert "1 education categories" in body["error"]["message"]
        resp, _ = call(admin, "delete", f"/masters/education/categories/{cat['id']}")
        assert resp.status_code == 204
        resp, _ = call(admin, "delete", f"/masters/education/levels/{lvl['id']}")
        assert resp.status_code == 204

    def test_update_and_restore_spec(self, admin):
        _, lvl = call(admin, "post", "/masters/education/levels", {"name": "PG"})
        _, cat = call(
            admin, "post", f"/masters/education/levels/{lvl['id']}/categories", {"name": "MSc"}
        )
        _, spec = call(
            admin, "post", f"/masters/education/categories/{cat['id']}/specs", {"name": "Maths"}
        )
        resp, body = call(
            admin,
            "patch",
            f"/masters/education/specs/{spec['id']}",
            {"version": spec["version"], "order": 2},
        )
        assert resp.status_code == 200, body
        assert body["order"] == 2
        assert body["category_id"] == cat["id"]
        call(admin, "delete", f"/masters/education/specs/{spec['id']}")
        resp, body = call(admin, "post", f"/masters/education/specs/{spec['id']}/restore")
        assert resp.status_code == 200
        assert body["is_deleted"] is False

    def test_unknown_kind_is_404(self, admin):
        resp = admin.delete(
            "/api/v1/masters/education/widgets/00000000-0000-0000-0000-000000000000"
        )
        assert resp.status_code == 404


def _bank(sc, **over):
    return {
        "sub_committee_id": str(sc.public_id),
        "bank_name": "State Bank of India",
        "branch": "Malappuram",
        "ifsc": "sbin0001234",
        "account_no": "3012 3456 7890",
        "opening_balance": "15000.50",
        "opening_date": "2026-04-01",
        **over,
    }


class TestBankAccounts:
    def test_number_is_encrypted_and_masked(self, admin, scs):
        resp, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        assert resp.status_code == 201, body
        assert body["masked_number"] == "XXXX7890"
        assert body["ifsc"] == "SBIN0001234"
        assert "account_no" not in body
        acc = BankAccount.objects.get(public_id=body["id"])
        assert "301234567890" not in acc.account_no_encrypted
        # No plain number in the audit trail either.
        events = AuditEvent.objects.filter(table="bank_accounts")
        assert all("301234567890" not in json.dumps(e.new_values or {}) for e in events)

    def test_reveal_is_audited_and_needs_edit(self, admin, treasurer, scs):
        _, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        url = f"/masters/bank-accounts/{body['id']}/account-number"
        resp, out = call(admin, "get", url)
        assert out == {"account_no": "301234567890"}
        assert AuditEvent.objects.filter(table="bank_accounts", note="number viewed").exists()
        resp, _ = call(treasurer, "get", url)
        assert resp.status_code == 403

    def test_duplicate_account(self, admin, scs):
        call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        resp, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[1]))
        assert resp.status_code == 409
        assert body["error"]["fields"] == {"account_no": ["Already registered."]}

    def test_validation(self, admin, scs):
        resp, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[0], ifsc="SBIN1234"))
        assert resp.status_code == 422
        assert "ifsc" in body["error"]["fields"]
        resp, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[0], account_no="12a"))
        assert resp.status_code == 422
        assert "account_no" in body["error"]["fields"]
        resp, body = call(
            admin, "post", "/masters/bank-accounts", _bank(scs[0], opening_balance="-1")
        )
        assert resp.status_code == 422
        resp, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[0], opening_date=None))
        assert resp.status_code == 422
        assert "opening_date" in body["error"]["fields"]

    def test_scope_hides_other_subcommittees(self, admin, treasurer, scs):
        _, mine = call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        _, theirs = call(
            admin, "post", "/masters/bank-accounts", _bank(scs[1], account_no="99998888777")
        )
        resp, body = call(treasurer, "get", "/masters/bank-accounts")
        assert resp.status_code == 200
        items = body["items"]
        assert [i["id"] for i in items] == [mine["id"]]
        resp, _ = call(treasurer, "get", f"/masters/bank-accounts/{theirs['id']}")
        assert resp.status_code == 404

    def test_cannot_create_for_out_of_scope_subcommittee(self, django_user_model, scs):
        user = django_user_model.objects.create_user(username="bankclerk", password="x" * 14)
        role = Role.objects.create(code="bank_clerk", name="Bank clerk")
        from modules.identity.models import Menu, RolePermission

        RolePermission.objects.create(
            role=role, menu=Menu.objects.get(code="banks"), can_view=True, can_add=True
        )
        user.role = role
        user.save()
        user.sub_committees.set([scs[0]])
        c = Client()
        c.force_login(user)
        resp, body = call(c, "post", "/masters/bank-accounts", _bank(scs[1]))
        assert resp.status_code == 422
        assert "sub_committee_id" in body["error"]["fields"]
        resp, _ = call(c, "post", "/masters/bank-accounts", _bank(scs[0]))
        assert resp.status_code == 201

    def test_update_number_and_ifsc_rehashes(self, admin, scs):
        _, body = call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        resp, body = call(
            admin,
            "patch",
            f"/masters/bank-accounts/{body['id']}",
            {"version": body["version"], "account_no": "111122223333", "ifsc": "FDRL0001111"},
        )
        assert resp.status_code == 200, body
        assert body["masked_number"] == "XXXX3333"
        # The old number is now free to register again.
        resp, _ = call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        assert resp.status_code == 201

    def test_rls_blocks_rows_outside_db_scope(self, admin, scs):
        call(admin, "post", "/masters/bank-accounts", _bank(scs[0]))
        call(admin, "post", "/masters/bank-accounts", _bank(scs[1], account_no="99998888777"))
        with connection.cursor() as cur:
            cur.execute("SELECT set_config('app.subcommittees', %s, true)", [str(scs[1].pk)])
            cur.execute("SELECT count(*) FROM bank_accounts")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT set_config('app.subcommittees', 'none', true)")
            cur.execute("SELECT count(*) FROM bank_accounts")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT set_config('app.subcommittees', '', true)")
