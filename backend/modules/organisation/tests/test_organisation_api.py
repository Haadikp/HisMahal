import json
from datetime import date

import pytest
from django.db import DatabaseError, connection, transaction
from django.test import Client

from core.models import AuditEvent, NotificationOutbox
from core.scoping import Scope, use_scope
from modules.organisation import services
from modules.organisation.models import FinancialYear, PeriodLock, SubCommittee

pytestmark = pytest.mark.django_db

_counter = iter(range(10**6))


def call(client: Client, method: str, url: str, payload=None):
    kwargs = {"content_type": "application/json"}
    if payload is not None:
        kwargs["data"] = json.dumps(payload)
    if method == "post":
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"test-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    return resp, (json.loads(resp.content) if resp.content else None)


@pytest.fixture
def admin(admin_user_obj):
    admin_user_obj.email = "root@example.org"
    admin_user_obj.save()
    c = Client()
    c.force_login(admin_user_obj)
    return c


@pytest.fixture
def staff(user):
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def masjid(admin_user_obj):
    return services.create_subcommittee(
        {"name": "Juma Masjid", "kind": "masjid", "code": "MSJ"}, user=admin_user_obj
    )


@pytest.fixture
def fy(admin_user_obj):
    return services.create_financial_year(date(2026, 4, 1), user=admin_user_obj)


class TestMahalProfile:
    def test_read_and_update(self, admin):
        resp, body = call(admin, "get", "/settings/mahal")
        assert resp.status_code == 200
        resp, body = call(
            admin,
            "patch",
            "/settings/mahal",
            {
                "version": body["version"],
                "name": "Valiya Juma Masjid Mahal",
                "name_ml": "വലിയ ജുമാ മസ്ജിദ് മഹല്ല്",
                "phone": "98470 12345",
                "pin_code": "676505",
                "email": "office@example.org",
                "fy_start_month": 4,
            },
        )
        assert resp.status_code == 200, body
        assert body["phone"] == "+919847012345"
        assert AuditEvent.objects.filter(table="mahal_profile", action="update").exists()

    def test_stale_version_conflict(self, admin):
        _, body = call(admin, "get", "/settings/mahal")
        payload = {"version": body["version"], "name": "A"}
        assert call(admin, "patch", "/settings/mahal", payload)[0].status_code == 200
        assert call(admin, "patch", "/settings/mahal", payload)[0].status_code == 409

    @pytest.mark.parametrize(
        ("field", "value"),
        [("pin_code", "06790"), ("phone", "12345"), ("email", "a@b"), ("fy_start_month", 13)],
    )
    def test_invalid_fields(self, admin, field, value):
        _, body = call(admin, "get", "/settings/mahal")
        resp, err = call(
            admin,
            "patch",
            "/settings/mahal",
            {"version": body["version"], "name": "A", field: value},
        )
        assert resp.status_code == 422
        assert field in err["error"]["fields"]

    def test_non_admin_cannot_edit(self, staff):
        resp, _ = call(staff, "patch", "/settings/mahal", {"version": 1, "name": "X"})
        assert resp.status_code == 403


class TestSubCommittees:
    def test_create_list_update_delete_restore(self, admin):
        resp, sc = call(
            admin,
            "post",
            "/sub-committees",
            {"name": "Nusrathul Islam Madrassa", "kind": "madrassa", "code": "mdr"},
        )
        assert resp.status_code == 201, sc
        assert sc["code"] == "MDR"
        resp, page = call(admin, "get", "/sub-committees?q=madrassa")
        assert page["total"] == 1
        resp, updated = call(
            admin,
            "patch",
            f"/sub-committees/{sc['id']}",
            {
                "name": "Nusrathul Islam Madrassa",
                "kind": "madrassa",
                "code": "MDR",
                "is_active": False,
                "version": sc["version"],
            },
        )
        assert resp.status_code == 200
        assert updated["is_active"] is False
        assert call(admin, "delete", f"/sub-committees/{sc['id']}")[0].status_code == 204
        assert call(admin, "get", f"/sub-committees/{sc['id']}")[0].status_code == 404
        assert call(admin, "post", f"/sub-committees/{sc['id']}/restore")[0].status_code == 200

    def test_duplicate_name_case_insensitive_and_code(self, admin, masjid):
        resp, _ = call(
            admin,
            "post",
            "/sub-committees",
            {"name": "juma masjid", "kind": "masjid", "code": "JMA"},
        )
        assert resp.status_code == 409
        resp, _ = call(
            admin, "post", "/sub-committees", {"name": "Other", "kind": "masjid", "code": "MSJ"}
        )
        assert resp.status_code == 409

    @pytest.mark.parametrize(
        "payload",
        [
            {"name": "", "kind": "masjid", "code": "AB"},
            {"name": "12345", "kind": "masjid", "code": "AB"},
            {"name": "<script>alert(1)</script>", "kind": "masjid", "code": "AB"},
            {"name": "A" * 200, "kind": "masjid", "code": "AB"},
            {"name": "Valid", "kind": "temple", "code": "AB"},
            {"name": "Valid", "kind": "masjid", "code": "A1"},
            {"name": "Valid", "kind": "masjid", "code": "AB", "id": 5},
        ],
    )
    def test_invalid_input_rejected(self, admin, payload):
        assert call(admin, "post", "/sub-committees", payload)[0].status_code == 422

    def test_malayalam_name_allowed(self, admin):
        resp, body = call(
            admin, "post", "/sub-committees", {"name": "ജുമാ മസ്ജിദ്", "kind": "masjid", "code": "JMM"}
        )
        assert resp.status_code == 201, body

    def test_permission_required(self, staff, masjid):
        assert call(staff, "get", "/sub-committees")[0].status_code == 403
        assert (
            call(staff, "post", "/sub-committees", {"name": "X", "kind": "masjid", "code": "XX"})[
                0
            ].status_code
            == 403
        )

    def test_unauthenticated(self, client):
        assert call(client, "get", "/sub-committees")[0].status_code == 401

    def test_in_use_check_blocks_delete(self, admin, masjid):
        services.register_subcommittee_usage_check(lambda sc: "it has vouchers")
        try:
            resp, body = call(admin, "delete", f"/sub-committees/{masjid.public_id}")
        finally:
            services._usage_checks.pop()
        assert resp.status_code == 409
        assert "vouchers" in body["error"]["message"]


class TestScopeAndRls:
    def test_out_of_scope_subcommittee_is_404(self, admin, masjid, settings):
        other = services.create_subcommittee(
            {"name": "School", "kind": "school", "code": "SCH"}, user=None
        )
        settings.SCOPE_RESOLVER = "modules.organisation.tests.test_organisation_api.only_first"
        _ONLY_IDS[:] = [masjid.pk]
        assert call(admin, "get", f"/sub-committees/{masjid.public_id}")[0].status_code == 200
        assert call(admin, "get", f"/sub-committees/{other.public_id}")[0].status_code == 404
        _, page = call(admin, "get", "/sub-committees")
        assert [r["code"] for r in page["items"]] == ["MSJ"]

    def test_database_rls_hides_other_subcommittees(self, masjid):
        SubCommittee.objects.create(name="School", kind="school", code="SCH")
        with use_scope(Scope.of([masjid.pk])):
            # Even an unscoped ORM query cannot see the other row: PostgreSQL filters it.
            assert list(SubCommittee.objects.values_list("code", flat=True)) == ["MSJ"]
        with use_scope(Scope.none()):
            assert SubCommittee.objects.count() == 0
        assert SubCommittee.objects.count() == 2

    def test_database_rls_blocks_writes_outside_scope(self, masjid, admin_user_obj):
        other = SubCommittee.objects.create(name="School", kind="school", code="SCH")
        FinancialYear.objects.create(
            label="2026-27", start_date=date(2026, 4, 1), end_date=date(2027, 3, 31)
        )
        with use_scope(Scope.of([masjid.pk])), pytest.raises(DatabaseError), transaction.atomic():
            PeriodLock.objects.create(
                sub_committee=other, month=date(2026, 4, 1), locked_by=admin_user_obj
            )


_ONLY_IDS: list[int] = []


def only_first(user):
    return Scope.of(_ONLY_IDS)


class TestFinancialYears:
    def test_create_sets_label_and_current(self, admin):
        resp, body = call(admin, "post", "/financial-years", {"start_date": "2026-04-01"})
        assert resp.status_code == 201, body
        assert body["label"] == "2026-27"
        assert body["end_date"] == "2027-03-31"
        assert body["is_current"] is True

    def test_wrong_start_month_rejected(self, admin):
        resp, body = call(admin, "post", "/financial-years", {"start_date": "2026-01-01"})
        assert resp.status_code == 422
        assert "start_date" in body["error"]["fields"]

    def test_duplicate_year_rejected(self, admin, fy):
        assert (
            call(admin, "post", "/financial-years", {"start_date": "2026-04-01"})[0].status_code
            == 409
        )

    def test_overlap_blocked_by_database(self, fy):
        with pytest.raises(DatabaseError), transaction.atomic():
            FinancialYear.objects.create(
                label="X", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31)
            )

    def test_switch_current_and_close(self, admin, fy):
        _, nxt = call(admin, "post", "/financial-years", {"start_date": "2027-04-01"})
        assert nxt["is_current"] is False
        resp, _ = call(admin, "post", f"/financial-years/{fy.public_id}/close")
        assert resp.status_code == 422  # cannot close the current year
        call(admin, "post", f"/financial-years/{nxt['id']}/set-current")
        resp, closed = call(admin, "post", f"/financial-years/{fy.public_id}/close")
        assert resp.status_code == 200
        assert closed["is_closed"] is True
        assert FinancialYear.objects.filter(is_current=True).count() == 1


class TestPeriodLocks:
    def test_lock_then_period_is_closed_in_app_and_db(self, admin, masjid, fy):
        resp, lock = call(
            admin,
            "post",
            "/period-locks",
            {
                "sub_committee_id": str(masjid.public_id),
                "month": "2026-05-17",
                "reason": "May closed",
            },
        )
        assert resp.status_code == 201, lock
        assert lock["month"] == "2026-05-01"
        assert "locked" in (services.period_problem(masjid.pk, date(2026, 5, 20)) or "")
        assert services.period_problem(masjid.pk, date(2026, 6, 1)) is None
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
            cur.execute("SELECT mm_assert_period_open(%s, %s)", [masjid.pk, date(2026, 5, 20)])
        with connection.cursor() as cur:
            cur.execute("SELECT mm_assert_period_open(%s, %s)", [masjid.pk, date(2026, 6, 1)])

    def test_date_outside_any_year_is_closed(self, masjid, fy):
        assert "not in any financial year" in (
            services.period_problem(masjid.pk, date(2030, 1, 1)) or ""
        )
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
            cur.execute("SELECT mm_assert_period_open(%s, %s)", [masjid.pk, date(2030, 1, 1)])

    def test_double_lock_conflict_and_future_month_rejected(self, admin, masjid, fy):
        payload = {"sub_committee_id": str(masjid.public_id), "month": "2026-04-01"}
        assert call(admin, "post", "/period-locks", payload)[0].status_code == 201
        assert call(admin, "post", "/period-locks", payload)[0].status_code == 409
        assert (
            call(
                admin,
                "post",
                "/period-locks",
                {"sub_committee_id": str(masjid.public_id), "month": "2027-03-01"},
            )[0].status_code
            == 422
        )

    def test_unlock_needs_reason_audits_and_alerts(self, admin, admin_user_obj, masjid, fy):
        admin_user_obj.is_staff = True
        admin_user_obj.save()
        _, lock = call(
            admin,
            "post",
            "/period-locks",
            {"sub_committee_id": str(masjid.public_id), "month": "2026-04-01"},
        )
        resp, _ = call(admin, "post", f"/period-locks/{lock['id']}/unlock", {"reason": "short"})
        assert resp.status_code == 422
        resp, _ = call(
            admin,
            "post",
            f"/period-locks/{lock['id']}/unlock",
            {"reason": "Correcting a wrongly entered receipt"},
        )
        assert resp.status_code == 204
        assert not PeriodLock.objects.exists()
        assert AuditEvent.objects.filter(action="unlock").exists()
        assert NotificationOutbox.objects.filter(template="period_unlocked").count() == 1

    def test_only_super_admin_can_unlock(self, masjid, fy, user, admin_user_obj):
        lock = services.lock_period(masjid, date(2026, 4, 1), user=admin_user_obj)
        from core.errors import Forbidden

        with pytest.raises(Forbidden):
            services.unlock_period(lock, user=user, reason="Trying to unlock as staff")


class TestNumbering:
    def test_list_and_update_pattern(self, admin):
        _, rows = call(admin, "get", "/numbering-formats")
        income = next(r for r in rows if r["doc_type"] == "income")
        assert income["example"] == "MSJ/2026-27/INC/0001"
        resp, body = call(
            admin, "put", "/numbering-formats/income", {"pattern": "{SC}-{FY}-I-{SEQ:5}"}
        )
        assert resp.status_code == 200
        assert body["example"] == "MSJ-2026-27-I-00001"
        resp, _ = call(admin, "put", "/numbering-formats/income", {"pattern": "{SC}-{FOO}"})
        assert resp.status_code == 422

    def test_next_document_number(self, masjid, fy):
        with transaction.atomic():
            first = services.next_document_number("income", sub_committee=masjid, fy=fy)
            second = services.next_document_number("income", sub_committee=masjid, fy=fy)
        assert (first, second) == ("MSJ/2026-27/INC/0001", "MSJ/2026-27/INC/0002")
