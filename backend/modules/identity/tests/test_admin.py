"""Users, roles, menus and the permission/scope resolvers (FR-2.7 to FR-2.9)."""

import pytest
from django.test import Client

from core.models import AuditEvent
from core.permissions import has_perm
from modules.identity import access
from modules.identity.models import Menu, Role
from modules.organisation import services as org

from .conftest import STRONG, call, login, make_user, role

pytestmark = pytest.mark.django_db


@pytest.fixture
def root(django_user_model):
    user = make_user(django_user_model, "root9", "super_admin")
    c = Client()
    c.force_login(user)
    return c, user


@pytest.fixture
def scs(admin_user_obj):
    a = org.create_subcommittee(
        {"name": "Juma Masjid", "kind": "masjid", "code": "MSJ"}, user=admin_user_obj
    )
    b = org.create_subcommittee(
        {"name": "Madrassa", "kind": "madrassa", "code": "MDR"}, user=admin_user_obj
    )
    return a, b


def _new_user(c, **over):
    payload = {
        "username": "clerk1",
        "full_name": "Fathima K",
        "email": "clerk1@example.org",
        "phone": "9847012345",
        "role_id": str(role("accountant").public_id),
        "password": STRONG,
        **over,
    }
    return call(c, "post", "/users", payload)


# ---------------------------------------------------------------- seed + resolvers


def test_seeded_roles_and_menus():
    assert set(Role.objects.values_list("code", flat=True)) >= {
        "super_admin",
        "mahal_admin",
        "treasurer",
        "accountant",
        "viewer",
    }
    assert Role.objects.get(code="super_admin").is_system
    assert Menu.objects.filter(is_system=True).count() >= 20
    parent = Menu.objects.get(code="designations").parent
    assert parent is not None
    assert parent.code == "masters"


def test_permission_resolver_follows_role(django_user_model):
    t = make_user(django_user_model, "treas1", "treasurer")
    assert has_perm(t, "income", "approve")
    assert not has_perm(t, "income", "delete")
    assert not has_perm(t, "users", "view")
    v = make_user(django_user_model, "view1", "viewer")
    assert has_perm(v, "reports", "view")
    assert not has_perm(v, "families", "view")
    nobody = make_user(django_user_model, "norole")
    assert not has_perm(nobody, "dashboard", "view")


def test_deactivated_menu_removes_permission(django_user_model):
    t = make_user(django_user_model, "treas2", "treasurer")
    Menu.objects.filter(code="income").update(is_active=False)
    assert not has_perm(t, "income", "view")


def test_scope_resolver(django_user_model, scs):
    a, _b = scs
    admin = make_user(django_user_model, "madm", "mahal_admin")
    assert access.scope_for_user(admin).all
    t = make_user(django_user_model, "treas3", "treasurer")
    assert access.scope_for_user(t).ids == frozenset()
    t.sub_committees.set([a])
    assert access.scope_for_user(t).ids == frozenset({a.pk})
    org.delete_subcommittee(a, user=admin)
    assert access.scope_for_user(t).ids == frozenset()


def test_treasurer_sees_only_assigned_subcommittees(django_user_model, scs):
    a, b = scs
    t = make_user(django_user_model, "treas4", "treasurer")
    t.sub_committees.set([b])
    c = Client()
    login(c, "treas4")
    body = call(c, "get", "/sub-committees")[1]
    assert [i["code"] for i in body["items"]] == ["MDR"]
    assert call(c, "get", f"/sub-committees/{a.public_id}")[0].status_code == 404
    assert (
        call(c, "post", "/sub-committees", {"name": "X", "kind": "other", "code": "XX"})[
            0
        ].status_code
        == 403
    )


def test_mahal_admin_cannot_close_year(django_user_model):
    from datetime import date

    admin = make_user(django_user_model, "madm2", "mahal_admin")
    fy_old = org.create_financial_year(date(2025, 4, 1), user=admin)
    org.create_financial_year(date(2026, 4, 1), user=admin)
    current = org.year_for_date(date(2026, 5, 1))
    assert current is not None
    org.set_current_year(current, user=admin)
    c = Client()
    c.force_login(admin)
    resp, _ = call(c, "post", f"/financial-years/{fy_old.public_id}/close")
    assert resp.status_code == 403


def test_my_menu_is_filtered(django_user_model):
    make_user(django_user_model, "view2", "viewer")
    c = Client()
    login(c, "view2")
    tree = call(c, "get", "/me/menu")[1]
    codes = [n["code"] for n in tree]
    assert codes == ["dashboard", "mahal", "reports", "profile"]
    mahal = next(n for n in tree if n["code"] == "mahal")
    assert [ch["code"] for ch in mahal["children"]] == ["sub_committees"]
    assert mahal["children"][0]["label_ml"]


# ---------------------------------------------------------------- users


def test_create_and_update_user(root, scs):
    c, _ = root
    resp, body = _new_user(c, sub_committee_ids=[str(scs[0].public_id)])
    assert resp.status_code == 201, body
    assert body["must_reset_password"]
    assert body["phone"] == "+919847012345"
    assert [s["code"] for s in body["sub_committees"]] == ["MSJ"]
    audit = AuditEvent.objects.filter(table="users", action="create").last()
    assert audit is not None
    assert audit.new_values is not None
    assert audit.new_values["role_id"]
    # No password (plain or hashed) ever reaches the audit log.
    all_audit = str(list(AuditEvent.objects.values_list("old_values", "new_values")))
    assert STRONG not in all_audit
    assert "md5$" not in all_audit

    dup = _new_user(c, email="other@example.org")
    assert dup[0].status_code == 409
    assert "username" in dup[1]["error"]["fields"]

    resp, upd = call(
        c,
        "patch",
        f"/users/{body['id']}",
        {
            "version": body["version"],
            "role_id": str(role("treasurer").public_id),
            "sub_committee_ids": [str(s.public_id) for s in scs],
        },
    )
    assert resp.status_code == 200, upd
    assert upd["role"]["code"] == "treasurer"
    assert len(upd["sub_committees"]) == 2
    stale = call(
        c, "patch", f"/users/{body['id']}", {"version": body["version"], "full_name": "X Y"}
    )
    assert stale[0].status_code == 409

    listing = call(c, "get", "/users?q=clerk")[1]
    assert listing["total"] == 1


def test_user_validation(root):
    c, _ = root
    assert _new_user(c, username="a b")[0].status_code == 422
    assert _new_user(c, password="short")[0].status_code == 422
    assert _new_user(c, role_id="00000000-0000-0000-0000-000000000000")[0].status_code == 422
    assert _new_user(c, is_superuser=True)[0].status_code == 422


def test_non_admin_cannot_manage_users(django_user_model):
    make_user(django_user_model, "acct2", "accountant")
    c = Client()
    login(c, "acct2")
    assert call(c, "get", "/users")[0].status_code == 403
    assert _new_user(c)[0].status_code == 403


def test_delegated_user_manager_cannot_escalate(django_user_model):
    """A non-superuser holding the users permission cannot grant more than they have."""
    limited = Role.objects.create(code="hr", name="HR", all_subcommittees=False)
    from modules.identity.models import RolePermission

    users_menu = Menu.objects.get(code="users")
    RolePermission.objects.create(
        role=limited, menu=users_menu, can_view=True, can_add=True, can_edit=True
    )
    hr = make_user(django_user_model, "hr1")
    hr.role = limited
    hr.save()
    c = Client()
    c.force_login(hr)
    resp, body = _new_user(c, role_id=str(role("mahal_admin").public_id))
    assert resp.status_code == 403
    resp, body = _new_user(c, role_id=str(role("super_admin").public_id))
    assert resp.status_code == 403
    resp, body = _new_user(c, role_id=str(limited.public_id))
    assert resp.status_code == 201, body
    # Cannot change their own role either.
    me = call(c, "get", f"/users/{hr.public_id}")[1]
    resp, _ = call(
        c,
        "patch",
        f"/users/{hr.public_id}",
        {"version": me["version"], "role_id": str(limited.public_id)},
    )
    assert resp.status_code == 403


def test_last_super_admin_is_protected(root, django_user_model):
    c, me = root
    # Only `me` and `other` are active Super Admins in this test.
    django_user_model.objects.filter(is_superuser=True).exclude(pk=me.pk).update(is_active=False)
    other = make_user(django_user_model, "root8", "super_admin")
    assert call(c, "post", f"/users/{me.public_id}/deactivate")[0].status_code == 403  # self

    # While two are active, one can be demoted...
    body = call(c, "get", f"/users/{other.public_id}")[1]
    resp, upd = call(
        c,
        "patch",
        f"/users/{other.public_id}",
        {"version": body["version"], "role_id": str(role("mahal_admin").public_id)},
    )
    assert resp.status_code == 200
    assert upd["is_superuser"] is False

    # ...but the last one cannot be demoted or deactivated by anyone.
    other.refresh_from_db()
    other.role, other.is_superuser = role("super_admin"), True
    other.save()
    django_user_model.objects.filter(pk=me.pk).update(is_active=False)
    c2 = Client()
    c2.force_login(other)
    me_row = call(c2, "get", f"/users/{me.public_id}")[1]
    assert me_row["is_active"] is False
    body = call(c2, "get", f"/users/{other.public_id}")[1]
    resp, _ = call(
        c2,
        "patch",
        f"/users/{other.public_id}",
        {"version": body["version"], "role_id": str(role("viewer").public_id)},
    )
    assert resp.status_code == 403  # own role
    from core.errors import Conflict
    from modules.identity import services

    with pytest.raises(Conflict, match="At least one active Super Admin") as exc:
        services.set_active(other, False, actor=me)
    assert exc.value.code == "last_super_admin"


def test_deactivate_revokes_sessions_and_reset_password(root, django_user_model):
    c, _ = root
    target = make_user(django_user_model, "victim1", "viewer")
    tc = Client()
    login(tc, "victim1")
    assert call(c, "post", f"/users/{target.public_id}/deactivate")[0].status_code == 200
    assert call(tc, "get", "/me")[0].status_code == 401
    assert login(Client(), "victim1")[0].status_code == 401
    assert call(c, "post", f"/users/{target.public_id}/activate")[1]["is_active"] is True

    resp, body = call(
        c, "post", f"/users/{target.public_id}/reset-password", {"password": "temporary pass 1234"}
    )
    assert resp.status_code == 200
    assert body["must_reset_password"] is True
    assert login(Client(), "victim1", "temporary pass 1234")[1] == {
        "next": "password_change_required"
    }


def test_admin_resets_mfa(root, django_user_model):
    from .conftest import enable_mfa

    c, _ = root
    target = make_user(django_user_model, "lostphone", "viewer")
    tc = Client()
    login(tc, "lostphone")
    enable_mfa(tc, target)
    body = call(c, "post", f"/users/{target.public_id}/reset-mfa")[1]
    assert body["mfa_enabled"] is False
    assert login(Client(), "lostphone")[1] == {"next": "ok"}


def test_only_super_admin_edits_super_admin(django_user_model):
    boss = make_user(django_user_model, "root7", "super_admin")
    hr_role = Role.objects.get(code="mahal_admin")
    from modules.identity.models import RolePermission

    RolePermission.objects.create(
        role=hr_role,
        menu=Menu.objects.get(code="users"),
        can_view=True,
        can_edit=True,
        can_delete=True,
    )
    madm = make_user(django_user_model, "madm3", "mahal_admin")
    c = Client()
    c.force_login(madm)
    assert call(c, "post", f"/users/{boss.public_id}/deactivate")[0].status_code == 403
    assert call(c, "post", f"/users/{boss.public_id}/reset-mfa")[0].status_code == 403


# ---------------------------------------------------------------- roles


def test_role_crud_and_grid(root):
    c, _ = root
    resp, body = call(
        c,
        "post",
        "/roles",
        {
            "name": "Auditor",
            "description": "Reads books",
            "clone_from": str(role("viewer").public_id),
        },
    )
    assert resp.status_code == 201, body
    assert body["permissions"]["reports"] == ["view"]
    rid = body["id"]
    resp, body = call(
        c,
        "put",
        f"/roles/{rid}/permissions",
        {"permissions": {"reports": ["view", "export"], "income": ["view"]}},
    )
    assert resp.status_code == 200
    assert body["permissions"]["reports"] == ["view", "export"]
    assert "dashboard" not in body["permissions"]
    bad = call(c, "put", f"/roles/{rid}/permissions", {"permissions": {"nope": ["view"]}})
    assert bad[0].status_code == 422
    bad = call(c, "put", f"/roles/{rid}/permissions", {"permissions": {"reports": ["fly"]}})
    assert bad[0].status_code == 422
    resp, body = call(
        c, "patch", f"/roles/{rid}", {"version": body["version"], "field_groups": ["aid_data"]}
    )
    assert resp.status_code == 200
    assert body["field_groups"] == ["aid_data"]
    resp, _ = call(
        c, "patch", f"/roles/{rid}", {"version": body["version"], "field_groups": ["secret_stuff"]}
    )
    assert resp.status_code == 422
    assert call(c, "post", "/roles", {"name": "auditor"})[0].status_code == 409
    assert call(c, "delete", f"/roles/{rid}")[0].status_code == 204
    assert AuditEvent.objects.filter(table="role_permissions").exists()


def test_system_role_is_locked_and_role_in_use(root, django_user_model):
    c, _ = root
    sa = role("super_admin")
    assert (
        call(c, "put", f"/roles/{sa.public_id}/permissions", {"permissions": {}})[0].status_code
        == 403
    )
    assert call(c, "delete", f"/roles/{sa.public_id}")[0].status_code == 403
    make_user(django_user_model, "v5", "viewer")
    resp, body = call(c, "delete", f"/roles/{role('viewer').public_id}")
    assert resp.status_code == 409
    assert body["error"]["code"] == "role_in_use"
    roles = call(c, "get", "/roles")[1]
    assert next(r for r in roles if r["code"] == "viewer")["user_count"] == 1


# ---------------------------------------------------------------- menus


def test_menu_management(root):
    c, _ = root
    masters = Menu.objects.get(code="masters")
    resp, body = call(
        c,
        "post",
        "/menus",
        {
            "code": "bank_list",
            "parent_id": str(masters.public_id),
            "label_en": "Bank list",
            "route": "/masters/banks",
        },
    )
    assert resp.status_code == 201, body
    assert (
        call(
            c,
            "post",
            "/menus",
            {"code": "evil", "label_en": "Evil", "route": "https://evil.example"},
        )[0].status_code
        == 422
    )
    assert (
        call(c, "post", "/menus", {"code": "bank_list", "label_en": "Dup", "route": "/reports"})[
            0
        ].status_code
        == 409
    )
    nested = call(
        c,
        "post",
        "/menus",
        {"code": "deep", "parent_id": body["id"], "label_en": "Deep", "route": "/reports"},
    )
    assert nested[0].status_code == 422
    resp, upd = call(
        c,
        "patch",
        f"/menus/{body['id']}",
        {"version": body["version"], "label_ml": "ബാങ്ക് ലിസ്റ്റ്", "is_active": False},
    )
    assert resp.status_code == 200
    assert upd["is_active"] is False
    assert call(c, "delete", f"/menus/{body['id']}")[0].status_code == 204

    income = Menu.objects.get(code="income")
    assert call(c, "delete", f"/menus/{income.public_id}")[0].status_code == 403
    resp, _ = call(
        c, "patch", f"/menus/{income.public_id}", {"version": income.version, "route": "/reports"}
    )
    assert resp.status_code == 403
    assert len(call(c, "get", "/menus/routes")[1]) > 10


def test_superuser_permissions_list_everything(root):
    c, _ = root
    me = call(c, "get", "/me")[1]
    assert me["is_superuser"]
    assert me["permissions"]["users"][0] == "view"
    assert set(me["field_groups"]) == {"member_contact", "aid_data"}


def test_createsuperuser_gets_super_admin_role(django_user_model):
    user = django_user_model.objects.create_superuser(username="first1", password=STRONG)
    assert user.role is not None
    assert user.role.code == "super_admin"
