"""HTTP API for M2: sign-in, own profile, users, roles and menus."""

import base64
from typing import Any
from uuid import UUID

import segno
from django.contrib.auth import get_user_model, logout
from django.db.models import Count, Q
from django.http import HttpRequest
from ninja import Query, Router, Status
from ninja.pagination import paginate
from ninja.utils import check_csrf

from core import audit
from core.errors import Forbidden, NotFound
from core.pagination import PagePagination
from core.permissions import require

from . import access, auth, services, sessions
from .models import FIELD_GROUPS, ROUTES, Menu, Role, UserSession
from .schemas import (
    FieldGroupOut,
    LoginIn,
    MeIn,
    MenuIn,
    MenuNodeOut,
    MenuOut,
    MenuUpdateIn,
    MeOut,
    MessageOut,
    MfaIn,
    MfaSetupOut,
    PasswordChangeIn,
    PasswordIn,
    PermissionGridIn,
    RecoveryCodesOut,
    ResetConfirmIn,
    ResetRequestIn,
    RoleDetailOut,
    RoleIn,
    RoleOut,
    RoleUpdateIn,
    RouteOut,
    SessionOut,
    StepOut,
    TempPasswordIn,
    UserCreateIn,
    UserFilters,
    UserOut,
    UserUpdateIn,
)

User = get_user_model()
router = Router(tags=["identity"])


def _csrf(request: HttpRequest) -> None:
    """Endpoints open to signed-out visitors still need the CSRF token (login CSRF)."""
    if check_csrf(request) is not None:
        raise Forbidden("CSRF check failed. Reload the page and try again.", code="csrf_failed")


# ---------------------------------------------------------------- sign-in


@router.post("/auth/login", auth=None, response=StepOut)
def login_view(request: HttpRequest, payload: LoginIn):
    _csrf(request)
    return {"next": auth.password_login(request, payload.username, payload.password)}


@router.post("/auth/mfa", auth=None, response=StepOut)
def mfa_view(request: HttpRequest, payload: MfaIn):
    _csrf(request)
    return {"next": auth.mfa_login(request, payload.code)}


@router.post("/auth/logout", auth=None, response={204: None})
def logout_view(request: HttpRequest):
    _csrf(request)
    if request.user.is_authenticated:
        audit.record("logout", table="users", record_id=request.user.public_id)
    logout(request)
    return Status(204, None)


@router.post("/auth/password-reset", auth=None, response={202: MessageOut})
def reset_request(request: HttpRequest, payload: ResetRequestIn):
    _csrf(request)
    auth.request_password_reset(request, payload.email)
    return Status(
        202,
        {"message": "If an account uses this email, a reset link has been sent to it."},
    )


@router.post("/auth/password-reset/confirm", auth=None, response=MessageOut)
def reset_confirm(request: HttpRequest, payload: ResetConfirmIn):
    _csrf(request)
    auth.confirm_password_reset(str(payload.uid), payload.token, payload.new_password)
    return {"message": "Your password has been changed. You can sign in now."}


# ---------------------------------------------------------------- me


def _signed_in(request: HttpRequest) -> Any:
    """request.user on endpoints that require a session (the auth layer guarantees it)."""
    return request.user


def _me(request: HttpRequest) -> dict:
    user = _signed_in(request)
    role = user.role if user.role_id else None
    return {
        "id": user.public_id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "language": user.language,
        "is_superuser": user.is_superuser,
        "role": role,
        "must_reset_password": user.must_reset_password,
        "mfa_enabled": auth.confirmed_device(user) is not None,
        "mfa_required": auth.mfa_required(user),
        "mfa_setup_pending": bool(request.session.get(sessions.MFA_SETUP_PENDING)),
        "permissions": access.all_permissions(user),
        "field_groups": [g for g in FIELD_GROUPS if access.has_field_group(user, g)],
        "version": user.version,
    }


@router.get("/me", response=MeOut)
def me(request: HttpRequest):
    return _me(request)


@router.patch("/me", response=MeOut)
def update_me(request: HttpRequest, payload: MeIn):
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    services.update_me(request.user, data, expected_version=payload.version)
    return _me(request)


@router.get("/me/menu", response=list[MenuNodeOut])
def my_menu(request: HttpRequest):
    return services.visible_menu(request.user)


@router.post("/me/password", response={204: None})
def change_password(request: HttpRequest, payload: PasswordChangeIn):
    services.change_own_password(request, payload.current_password, payload.new_password)
    return Status(204, None)


@router.post("/me/mfa/setup", response=MfaSetupOut)
def mfa_setup(request: HttpRequest):
    secret, uri = services.start_mfa_setup(request.user)
    svg = segno.make(uri, error="m").svg_inline(scale=4, border=2)
    data_uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": data_uri}


@router.post("/me/mfa/confirm", response=RecoveryCodesOut)
def mfa_confirm(request: HttpRequest, payload: MfaIn):
    return {"recovery_codes": services.confirm_mfa_setup(request, payload.code)}


@router.post("/me/mfa/recovery-codes", response=RecoveryCodesOut)
def mfa_new_codes(request: HttpRequest, payload: PasswordIn):
    return {"recovery_codes": services.regenerate_recovery_codes(request.user, payload.password)}


@router.post("/me/mfa/disable", response={204: None})
def mfa_disable(request: HttpRequest, payload: PasswordIn):
    services.disable_own_mfa(request.user, payload.password)
    return Status(204, None)


@router.get("/me/sessions", response=list[SessionOut])
def my_sessions(request: HttpRequest):
    current = request.session.session_key
    return [
        {
            "id": s.pk,
            "ip": s.ip,
            "user_agent": s.user_agent,
            "created_at": s.created_at,
            "last_seen_at": s.last_seen_at,
            "current": s.session_key == current,
        }
        for s in sessions.active_sessions(request.user)
    ]


@router.post("/me/sessions/revoke-others", response=MessageOut)
def revoke_other_sessions(request: HttpRequest):
    count = sessions.revoke(request.user, except_key=request.session.session_key)
    audit.record(
        "logout", table="users", record_id=_signed_in(request).public_id, note="other sessions"
    )
    return {"message": f"Signed out of {count} other session(s)."}


@router.delete("/me/sessions/{session_id}", response={204: None})
def revoke_session(request: HttpRequest, session_id: int):
    row = UserSession.objects.filter(
        pk=session_id, user=_signed_in(request), revoked_at=None
    ).first()
    if row is None or row.session_key == request.session.session_key:
        raise NotFound()
    from django.utils import timezone

    sessions._store()(session_key=row.session_key).delete()
    UserSession.objects.filter(pk=row.pk).update(revoked_at=timezone.now())
    return Status(204, None)


# ---------------------------------------------------------------- users


def _users_qs():
    return User.objects.select_related("role", "mfa_device").prefetch_related("sub_committees")


def _get_user(public_id: UUID):
    user = _users_qs().filter(public_id=public_id).first()
    if user is None:
        raise NotFound()
    return user


@router.get("/users", response=list[UserOut])
@paginate(PagePagination)
def list_users(request: HttpRequest, filters: Query[UserFilters]):
    require(request, "users", "view")
    qs = _users_qs()
    if filters.q:
        qs = qs.filter(
            Q(username__icontains=filters.q)
            | Q(full_name__icontains=filters.q)
            | Q(email__icontains=filters.q)
        )
    if filters.role:
        qs = qs.filter(role__public_id=filters.role)
    if filters.active is not None:
        qs = qs.filter(is_active=filters.active)
    return qs.order_by("username")


@router.post("/users", response={201: UserOut})
def create_user(request: HttpRequest, payload: UserCreateIn):
    require(request, "users", "add")
    data = payload.dict()
    data["email"] = str(data["email"]) if data["email"] else ""
    user = services.create_user(data, actor=request.user)
    return Status(201, _get_user(user.public_id))


@router.get("/users/{public_id}", response=UserOut)
def get_user(request: HttpRequest, public_id: UUID):
    require(request, "users", "view")
    return _get_user(public_id)


@router.patch("/users/{public_id}", response=UserOut)
def update_user(request: HttpRequest, public_id: UUID, payload: UserUpdateIn):
    require(request, "users", "edit")
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    if "email" in data:
        data["email"] = str(data["email"]) if data["email"] else ""
    services.update_user(
        _get_user(public_id), data, actor=request.user, expected_version=payload.version
    )
    return _get_user(public_id)


@router.post("/users/{public_id}/activate", response=UserOut)
def activate_user(request: HttpRequest, public_id: UUID):
    require(request, "users", "edit")
    services.set_active(_get_user(public_id), True, actor=request.user)
    return _get_user(public_id)


@router.post("/users/{public_id}/deactivate", response=UserOut)
def deactivate_user(request: HttpRequest, public_id: UUID):
    require(request, "users", "delete")
    services.set_active(_get_user(public_id), False, actor=request.user)
    return _get_user(public_id)


@router.post("/users/{public_id}/reset-password", response=UserOut)
def reset_user_password(request: HttpRequest, public_id: UUID, payload: TempPasswordIn):
    require(request, "users", "edit")
    services.admin_reset_password(_get_user(public_id), payload.password, actor=request.user)
    return _get_user(public_id)


@router.post("/users/{public_id}/reset-mfa", response=UserOut)
def reset_user_mfa(request: HttpRequest, public_id: UUID):
    require(request, "users", "edit")
    services.admin_reset_mfa(_get_user(public_id), actor=request.user)
    return _get_user(public_id)


# ---------------------------------------------------------------- roles


def _roles_qs():
    return Role.objects.annotate(user_count=Count("users", filter=Q(users__is_active=True)))


def _get_role(public_id: UUID) -> Role:
    role = _roles_qs().filter(public_id=public_id).first()
    if role is None:
        raise NotFound()
    return role


def _role_detail(role: Role) -> dict:
    out = RoleOut.from_orm(role).dict()
    out["public_id"] = out.pop("id")
    out["permissions"] = services.role_grid(role)
    return out


@router.get("/roles", response=list[RoleOut])
def list_roles(request: HttpRequest):
    # Anyone who manages users needs the role list for the user form.
    if not (access.user_has_perm(request.user, "users", "view")):
        require(request, "roles", "view")
    return list(_roles_qs().order_by("name"))


@router.get("/roles/field-groups", response=list[FieldGroupOut])
def list_field_groups(request: HttpRequest):
    require(request, "roles", "view")
    return [{"code": k, "label": v} for k, v in FIELD_GROUPS.items()]


@router.post("/roles", response={201: RoleDetailOut})
def create_role(request: HttpRequest, payload: RoleIn):
    require(request, "roles", "add")
    role = services.create_role(payload.dict(), actor=request.user)
    return Status(201, _role_detail(_get_role(role.public_id)))


@router.get("/roles/{public_id}", response=RoleDetailOut)
def get_role(request: HttpRequest, public_id: UUID):
    require(request, "roles", "view")
    return _role_detail(_get_role(public_id))


@router.patch("/roles/{public_id}", response=RoleDetailOut)
def update_role(request: HttpRequest, public_id: UUID, payload: RoleUpdateIn):
    require(request, "roles", "edit")
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    role = _get_role(public_id)
    services.update_role(role, data, actor=request.user, expected_version=payload.version)
    return _role_detail(_get_role(public_id))


@router.put("/roles/{public_id}/permissions", response=RoleDetailOut)
def set_role_permissions(request: HttpRequest, public_id: UUID, payload: PermissionGridIn):
    require(request, "roles", "edit")
    services.set_role_permissions(_get_role(public_id), payload.permissions, actor=request.user)
    return _role_detail(_get_role(public_id))


@router.delete("/roles/{public_id}", response={204: None})
def delete_role(request: HttpRequest, public_id: UUID):
    require(request, "roles", "delete")
    services.delete_role(_get_role(public_id), actor=request.user)
    return Status(204, None)


# ---------------------------------------------------------------- menus


def _get_menu(public_id: UUID) -> Menu:
    menu = Menu.objects.select_related("parent").filter(public_id=public_id).first()
    if menu is None:
        raise NotFound()
    return menu


@router.get("/menus", response=list[MenuOut])
def list_menus(request: HttpRequest):
    # Role editors need the menu list for the permission grid.
    if not access.user_has_perm(request.user, "roles", "view"):
        require(request, "menus", "view")
    return list(Menu.objects.select_related("parent").order_by("order", "id"))


@router.get("/menus/routes", response=list[RouteOut])
def list_routes(request: HttpRequest):
    require(request, "menus", "view")
    return [{"route": k, "label": v} for k, v in ROUTES.items()]


@router.post("/menus", response={201: MenuOut})
def create_menu(request: HttpRequest, payload: MenuIn):
    require(request, "menus", "add")
    menu = services.create_menu(payload.dict(), actor=request.user)
    return Status(201, _get_menu(menu.public_id))


@router.patch("/menus/{public_id}", response=MenuOut)
def update_menu(request: HttpRequest, public_id: UUID, payload: MenuUpdateIn):
    require(request, "menus", "edit")
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    services.update_menu(
        _get_menu(public_id), data, actor=request.user, expected_version=payload.version
    )
    return _get_menu(public_id)


@router.delete("/menus/{public_id}", response={204: None})
def delete_menu(request: HttpRequest, public_id: UUID):
    require(request, "menus", "delete")
    services.delete_menu(_get_menu(public_id), actor=request.user)
    return Status(204, None)
