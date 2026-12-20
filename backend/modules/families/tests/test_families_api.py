"""M4: families, members, head rules (BR-8), duplicates, search, consent, data requests."""

import json
from datetime import date, timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.test import Client

from core.models import AuditEvent
from modules.families.models import Member
from modules.identity.models import Role
from modules.masters.models import Area, EducationCategory, EducationLevel, EducationSpec

pytestmark = pytest.mark.django_db

_counter = iter(range(10**6))


def call(client: Client, method: str, url: str, payload=None):
    kwargs = {"content_type": "application/json"}
    if payload is not None:
        kwargs["data"] = json.dumps(payload)
    if method == "post":
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"m4-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    ctype = resp.get("Content-Type", "")
    if resp.content and "json" in ctype and not resp.streaming:
        return resp, json.loads(resp.content)
    return resp, None


@pytest.fixture
def admin(admin_user_obj):
    c = Client()
    c.force_login(admin_user_obj)
    return c


@pytest.fixture
def area(admin_user_obj):
    return Area.objects.create(name="Kottakkal", ward_no=4)


@pytest.fixture
def spec():
    lvl = EducationLevel.objects.create(name="Degree")
    cat = EducationCategory.objects.create(name="B.Com", level=lvl)
    return EducationSpec.objects.create(name="Finance", category=cat)


def _client(django_user_model, username, role_code):
    user = django_user_model.objects.create_user(username=username, password="x" * 14)
    user.role = Role.objects.get(code=role_code)
    user.save()
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def accountant(django_user_model):
    return _client(django_user_model, "acct4", "accountant")


@pytest.fixture
def treasurer(django_user_model):
    return _client(django_user_model, "treas4", "treasurer")


def _family(area, **over):
    head = {"name": "Muhammed Ali K", "gender": "male", "dob": "1970-05-10", "phone": "9847012345"}
    head.update(over.pop("head", {}))
    return {
        "house_name": "Puthanpurayil",
        "house_no": "12/345",
        "area_id": str(area.public_id),
        "ward_no": 4,
        "address": "Near Juma Masjid, Kottakkal",
        "pin_code": "676503",
        "phone": "",
        "head": head,
        **over,
    }


def _create(c, area, **over):
    resp, body = call(c, "post", "/families", _family(area, **over))
    assert resp.status_code == 201, body
    return body


def _add(c, fam, **over):
    payload = {"name": "Fathima", "gender": "female", "relation": "spouse", "dob": "1975-01-01"}
    payload.update(over)
    resp, body = call(c, "post", f"/families/{fam['id']}/members", payload)
    assert resp.status_code == 201, body
    return body


class TestFamilies:
    def test_create_with_head_and_auto_number(self, admin, area):
        body = _create(admin, area)
        assert body["family_no"] == "F00001"
        assert body["head_name"] == "Muhammed Ali K"
        assert body["members"][0]["relation"] == "head"
        assert body["members"][0]["phone"] == "+919847012345"
        second = _create(
            admin, area, house_name="Thekkethil", head={"name": "Abdul Rahman", "phone": ""}
        )
        assert second["family_no"] == "F00002"

    def test_validation(self, admin, area):
        bad = _family(area, pin_code="06790", head={"name": "<script>", "dob": "2999-01-01"})
        resp, body = call(admin, "post", "/families", bad)
        assert resp.status_code == 422
        fields = body["error"]["fields"]
        assert "pin_code" in fields
        assert any(k.endswith("name") for k in fields)
        resp, body = call(admin, "post", "/families", {**_family(area), "is_deleted": True})
        assert resp.status_code == 422

    def test_duplicate_warning_then_confirm(self, admin, area):
        _create(admin, area)
        # Same head phone.
        resp, body = call(admin, "post", "/families", _family(area, house_name="Other House"))
        assert resp.status_code == 409
        assert body["error"]["code"] == "possible_duplicate"
        assert "F00001" in body["error"]["message"]
        # Same head name + house name, different phone.
        resp, body = call(
            admin,
            "post",
            "/families",
            _family(area, head={"phone": "9000000001", "name": "muhammed ali k"}),
        )
        assert resp.status_code == 409
        resp, body = call(admin, "get", "/families/check-duplicates?phone=98470%2012345")
        assert [m["family_no"] for m in body] == ["F00001"]
        resp, body = call(admin, "post", "/families", _family(area, confirm_duplicate=True))
        assert resp.status_code == 201

    def test_list_filters_and_search(self, admin, area):
        _create(admin, area)
        other = Area.objects.create(name="Tirur")
        _create(admin, other, house_name="Kunnath", head={"name": "Basheer P", "phone": ""})
        _, body = call(admin, "get", f"/families?area_id={area.public_id}")
        assert [f["house_name"] for f in body["items"]] == ["Puthanpurayil"]
        _, body = call(admin, "get", "/families?q=basheer")
        assert [f["family_no"] for f in body["items"]] == ["F00002"]
        assert body["items"][0]["member_count"] == 1

    def test_update_stale_and_audit_has_no_personal_values(self, admin, area):
        fam = _create(admin, area)
        resp, body = call(
            admin,
            "patch",
            f"/families/{fam['id']}",
            {"version": fam["version"], "phone": "9847099999"},
        )
        assert resp.status_code == 200, body
        resp, body = call(
            admin, "patch", f"/families/{fam['id']}", {"version": fam["version"], "notes": "x"}
        )
        assert resp.status_code == 409
        ev = AuditEvent.objects.filter(table="families", action="update").latest("at")
        assert ev.new_values == {"phone": "(changed)"}
        dump = json.dumps(list(AuditEvent.objects.values("old_values", "new_values")))
        assert "9847099999" not in dump
        assert "Muhammed" not in dump

    def test_delete_and_restore_bring_members_back(self, admin, area):
        fam = _create(admin, area)
        early = _add(admin, fam, name="Old Entry", relation="other")
        call(admin, "delete", f"/members/{early['id']}")
        _add(admin, fam)
        resp, _ = call(admin, "delete", f"/families/{fam['id']}")
        assert resp.status_code == 204
        _, body = call(admin, "get", "/families")
        assert body["total"] == 0
        resp, body = call(admin, "post", f"/families/{fam['id']}/restore")
        assert resp.status_code == 200
        names = sorted(m["name"] for m in body["members"])
        assert names == ["Fathima", "Muhammed Ali K"]  # the one deleted earlier stays deleted

    def test_treasurer_reads_only(self, treasurer, admin, area):
        fam = _create(admin, area)
        resp, _ = call(treasurer, "get", f"/families/{fam['id']}")
        assert resp.status_code == 200
        resp, _ = call(treasurer, "post", "/families", _family(area, house_name="X"))
        assert resp.status_code == 403
        resp, _ = call(treasurer, "patch", f"/families/{fam['id']}", {"version": 1, "notes": "x"})
        assert resp.status_code == 403


class TestMembersAndHead:
    def test_contact_is_masked_without_field_group(self, accountant, admin, area):
        fam = _create(admin, area)
        _, body = call(accountant, "get", f"/families/{fam['id']}")
        assert body["members"][0]["phone"] == "XXXXXX2345"
        _, body = call(admin, "get", f"/families/{fam['id']}")
        assert body["members"][0]["phone"] == "+919847012345"

    def test_cannot_add_second_head(self, admin, area):
        fam = _create(admin, area)
        resp, _ = call(
            admin,
            "post",
            f"/families/{fam['id']}/members",
            {"name": "Ali", "gender": "male", "relation": "head"},
        )
        assert resp.status_code == 422
        family = Member.objects.get(public_id=fam["members"][0]["id"]).family
        with pytest.raises(IntegrityError), transaction.atomic():
            Member.objects.create(
                family=family, name="X", gender="male", relation="head", is_head=True
            )

    def test_head_cannot_be_deceased_or_deleted(self, admin, area):
        fam = _create(admin, area)
        head = fam["members"][0]
        resp, body = call(
            admin,
            "patch",
            f"/members/{head['id']}",
            {"version": head["version"], "status": "deceased", "status_date": "2026-01-01"},
        )
        assert resp.status_code == 422
        assert "status" in body["error"]["fields"]
        resp, body = call(admin, "delete", f"/members/{head['id']}")
        assert resp.status_code == 409
        assert body["error"]["code"] == "is_head"

    def test_change_head_updates_relations(self, admin, area):
        fam = _create(admin, area)
        wife = _add(admin, fam)
        son = _add(admin, fam, name="Shameer", gender="male", relation="son", dob="1995-03-03")
        old_head = fam["members"][0]
        resp, body = call(
            admin,
            "post",
            f"/families/{fam['id']}/change-head",
            {
                "member_id": son["id"],
                "old_head_relation": "father",
                "relations": {wife["id"]: "mother"},
            },
        )
        assert resp.status_code == 200, body
        rel = {m["id"]: (m["relation"], m["is_head"]) for m in body["members"]}
        assert rel[son["id"]] == ("head", True)
        assert rel[old_head["id"]] == ("father", False)
        assert rel[wife["id"]] == ("mother", False)
        assert body["head_name"] == "Shameer"
        # Now the old head may be marked deceased.
        old = next(m for m in body["members"] if m["id"] == old_head["id"])
        resp, body = call(
            admin,
            "patch",
            f"/members/{old['id']}",
            {"version": old["version"], "status": "deceased", "status_date": "2026-06-01"},
        )
        assert resp.status_code == 200, body

    def test_deceased_member_cannot_become_head(self, admin, area):
        fam = _create(admin, area)
        wife = _add(admin, fam)
        call(
            admin,
            "patch",
            f"/members/{wife['id']}",
            {"version": 1, "status": "deceased", "status_date": "2026-02-01"},
        )
        resp, _ = call(
            admin,
            "post",
            f"/families/{fam['id']}/change-head",
            {"member_id": wife["id"], "old_head_relation": "spouse"},
        )
        assert resp.status_code == 422

    def test_status_needs_date_and_education_is_resolved(self, admin, area, spec):
        fam = _create(admin, area)
        son = _add(
            admin,
            fam,
            name="Rashid",
            gender="male",
            relation="son",
            education_spec_id=str(spec.public_id),
        )
        assert son["education"]["level"] == "Degree"
        assert son["education"]["category"] == "B.Com"
        resp, body = call(
            admin, "patch", f"/members/{son['id']}", {"version": 1, "status": "migrated"}
        )
        assert resp.status_code == 422
        assert "status_date" in body["error"]["fields"]


class TestMemberSearch:
    def test_search_by_name_family_no_house_area_phone(self, admin, accountant, area, spec):
        fam = _create(admin, area)
        _add(admin, fam, name="Ayisha", phone="9744455566", education_spec_id=str(spec.public_id))
        for q, expected in [
            ("ayish", {"Ayisha"}),
            ("F00001", {"Ayisha", "Muhammed Ali K"}),
            ("puthan", {"Ayisha", "Muhammed Ali K"}),
            ("kottakkal", {"Ayisha", "Muhammed Ali K"}),
            ("55566", {"Ayisha"}),
        ]:
            resp, body = call(accountant, "get", f"/members?q={q}")
            assert resp.status_code == 200
            assert {m["name"] for m in body["items"]} == expected, q
        _, body = call(accountant, "get", "/members?q=ayish")
        assert body["items"][0]["phone"] == "XXXXXX5566"

    def test_filters_age_gender_education(self, admin, area, spec):
        fam = _create(admin, area)
        today = date.today()
        kid_dob = today.replace(year=today.year - 10) - timedelta(days=1)
        _add(admin, fam, name="Kid", gender="male", relation="son", dob=kid_dob.isoformat())
        _add(
            admin,
            fam,
            name="Grad",
            gender="female",
            relation="daughter",
            dob="2000-01-01",
            education_spec_id=str(spec.public_id),
        )
        _, body = call(admin, "get", "/members?age_max=10")
        assert [m["name"] for m in body["items"]] == ["Kid"]
        _, body = call(admin, "get", "/members?age_min=11&gender=female")
        assert {m["name"] for m in body["items"]} == {"Fathima", "Grad"} - {"Fathima"}
        _, body = call(admin, "get", f"/members?education_level_id={spec.category.level.public_id}")
        assert [m["name"] for m in body["items"]] == ["Grad"]

    def test_trigram_index_is_usable(self, admin, area):
        with connection.cursor() as cur:
            cur.execute("SET enable_seqscan = off")
            cur.execute(
                "EXPLAIN SELECT id FROM members WHERE UPPER(name::text) LIKE UPPER('%ayi%')"
            )
            plan = " ".join(r[0] for r in cur.fetchall())
            cur.execute("SET enable_seqscan = on")
        assert "member_name_trgm" in plan

    def test_csv_export_is_formula_safe_and_audited(self, admin, accountant, area):
        fam = _create(admin, area)
        _add(admin, fam, name="Ali", relation="son", gender="male")
        Member.objects.filter(name="Ali").update(occupation="x", name="=cmd")
        resp = admin.get("/api/v1/members/export.csv")
        assert resp.status_code == 200
        text = b"".join(resp.streaming_content).decode("utf-8-sig")
        assert "'=cmd" in text
        assert AuditEvent.objects.filter(table="members", action="export").exists()
        resp = accountant.get("/api/v1/members/export.csv")
        assert resp.status_code == 403

    def test_excel_export_and_column_choice(self, admin, area):
        fam = _create(admin, area)
        _add(admin, fam, name="Ali", relation="son", gender="male")
        # Names cannot start with "=" through the API; plant one to check the formula guard.
        Member.objects.filter(name="Ali").update(name="=Ali")
        resp = admin.get("/api/v1/members/export.xlsx?columns=name,age")
        assert resp.status_code == 200
        assert resp["Content-Type"].startswith("application/vnd.openxmlformats")
        from io import BytesIO

        from openpyxl import load_workbook

        ws = load_workbook(BytesIO(resp.content)).active
        rows = [[c.value for c in r] for r in ws.iter_rows()]
        assert rows[0] == ["Name", "Age"]
        assert "'=Ali" in [r[0] for r in rows[1:]]
        # Column choice also applies to CSV; unknown keys are ignored.
        resp = admin.get("/api/v1/families/export.csv?columns=family_no,nope")
        text = b"".join(resp.streaming_content).decode("utf-8-sig")
        assert text.splitlines()[0] == "Family no"
        resp = admin.get("/api/v1/families/export.xlsx")
        assert resp.status_code == 200


class TestConsent:
    def test_guardian_consent_for_minor(self, admin, area):
        fam = _create(admin, area)
        kid = _add(admin, fam, name="Kid", gender="male", relation="son", dob="2018-01-01")
        head = fam["members"][0]
        payload = {
            "given_by_id": head["id"],
            "given_at": "2026-12-01",
            "covers": [head["id"], kid["id"]],
            "guardian_for": [kid["id"]],
        }
        resp, body = call(admin, "post", f"/families/{fam['id']}/consents", payload)
        assert resp.status_code == 201, body
        assert [g["name"] for g in body["guardian_for"]] == ["Kid"]
        resp, body = call(
            admin, "post", f"/consents/{body['id']}/withdraw", {"note": "Asked by phone"}
        )
        assert resp.status_code == 200
        assert body["withdrawn_at"] is not None

    def test_minor_cannot_consent_and_adult_needs_own(self, admin, area):
        fam = _create(admin, area)
        kid = _add(admin, fam, name="Kid", gender="male", relation="son", dob="2018-01-01")
        wife = _add(admin, fam)
        head = fam["members"][0]
        resp, _ = call(
            admin,
            "post",
            f"/families/{fam['id']}/consents",
            {"given_by_id": kid["id"], "given_at": "2026-12-01", "covers": [kid["id"]]},
        )
        assert resp.status_code == 422
        resp, body = call(
            admin,
            "post",
            f"/families/{fam['id']}/consents",
            {
                "given_by_id": head["id"],
                "given_at": "2026-12-01",
                "covers": [wife["id"]],
                "guardian_for": [wife["id"]],
            },
        )
        assert resp.status_code == 422
        assert "guardian_for" in body["error"]["fields"]


class TestDataRequests:
    def test_erase_needs_approval_and_anonymises(self, admin, area, django_user_model):
        fam = _create(admin, area)
        wife = _add(admin, fam, phone="9744455566", email="Fathima@Example.org")
        mahal_admin = _client(django_user_model, "madmin", "mahal_admin")
        # Mahal Admin may record a request but not approve it.
        user = django_user_model.objects.get(username="madmin")
        user.role.mfa_required = False
        user.role.save()
        resp, req = call(
            mahal_admin,
            "post",
            "/data-requests",
            {"member_id": wife["id"], "kind": "erase", "reason": "Member asked in writing"},
        )
        assert resp.status_code == 201, req
        resp, _ = call(mahal_admin, "post", f"/data-requests/{req['id']}/approve", {"note": ""})
        assert resp.status_code == 403
        resp, body = call(
            admin, "post", f"/data-requests/{req['id']}/approve", {"note": "Verified"}
        )
        assert resp.status_code == 200, body
        assert body["status"] == "done"
        m = Member.objects.get(public_id=wife["id"])
        assert (m.name, m.phone, m.email, m.dob, m.is_anonymised) == (
            "Erased member",
            "",
            "",
            None,
            True,
        )
        dump = json.dumps(list(AuditEvent.objects.values("old_values", "new_values", "note")))
        assert "9744455566" not in dump
        assert "Fathima" not in dump
        resp, body = call(
            admin, "patch", f"/members/{wife['id']}", {"version": m.version, "name": "Back"}
        )
        assert resp.status_code == 409

    def test_head_cannot_be_erased(self, admin, area):
        fam = _create(admin, area)
        resp, _ = call(
            admin,
            "post",
            "/data-requests",
            {"member_id": fam["members"][0]["id"], "kind": "erase", "reason": "asked"},
        )
        assert resp.status_code == 409

    def test_export_bundle_after_approval(self, admin, area):
        fam = _create(admin, area)
        head = fam["members"][0]
        _, req = call(
            admin,
            "post",
            "/data-requests",
            {"member_id": head["id"], "kind": "export", "reason": "Wants a copy"},
        )
        resp = admin.get(f"/api/v1/data-requests/{req['id']}/export")
        assert resp.status_code == 404
        resp, _ = call(
            admin,
            "post",
            "/data-requests",
            {"member_id": head["id"], "kind": "export", "reason": "Again"},
        )
        assert resp.status_code == 409
        call(admin, "post", f"/data-requests/{req['id']}/approve", {"note": ""})
        resp = admin.get(f"/api/v1/data-requests/{req['id']}/export")
        assert resp.status_code == 200
        bundle = json.loads(resp.content)
        assert bundle["member"]["name"] == "Muhammed Ali K"
        resp = admin.get(f"/api/v1/data-requests/{req['id']}/export?format=pdf")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/pdf"
        assert resp.content.startswith(b"%PDF")
        assert bundle["family"]["family_no"] == "F00001"
        _, listing = call(admin, "get", "/data-requests?status=done")
        assert listing["total"] == 1

    def test_history_lists_family_and_member_events(self, admin, area):
        fam = _create(admin, area)
        _add(admin, fam)
        _, rows = call(admin, "get", f"/families/{fam['id']}/history")
        assert {r["table"] for r in rows} == {"families", "members"}
