"""User, role, menu and two-step-login management. API views stay thin and call these."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from core import audit
from core.crypto import encrypt
from core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from core.permissions import ACTIONS
from modules.organisation.models import SubCommittee

from . import access, auth, sessions, totp
from .models import FIELD_GROUPS, ROUTES, Menu, MfaDevice, RecoveryCode, Role, RolePermission

User = get_user_model()
SUPER_ADMIN = "super_admin"
USER_AUDIT_FIELDS = [
    "username",
    "full_name",
    "email",
    "phone",
    "language",
    "role_id",
    "is_active",
    "is_superuser",
    "must_reset_password",
]

# ---------------------------------------------------------------- privilege guard


def _role_grid(role: Role) -> dict[str, set[str]]:
    return {
        p.menu.code: set(p.actions())
        for p in role.permissions.select_related("menu").all()
        if p.actions()
    }


def _ensure_within_actor(actor, grid: dict[str, set[str]], *, all_sc: bool, groups) -> None:
    """A non-superuser can never hand out more than they hold themselves."""
    if actor.is_superuser:
        return
    mine = access.permission_map(actor)
    for menu, actions in grid.items():
        if not actions <= mine.get(menu, set()):
            raise Forbidden("You cannot grant permissions you do not have yourself.")
    if all_sc and not access.scope_for_user(actor).all:
        raise Forbidden("You cannot grant access to all sub-committees.")
    if not set(groups or []) <= {g for g in FIELD_GROUPS if access.has_field_group(actor, g)}:
        raise Forbidden("You cannot grant field groups you do not have yourself.")


def _other_active_superusers(exclude_pk: int) -> int:
    return User.objects.filter(is_superuser=True, is_active=True).exclude(pk=exclude_pk).count()


# ---------------------------------------------------------------- users


def _resolve_role(role_id, actor) -> Role:
    role = Role.objects.filter(public_id=role_id).first()
    if role is None:
        raise ValidationFailed(fields={"role_id": ["Choose a valid role."]})
    if role.code == SUPER_ADMIN and not actor.is_superuser:
        raise Forbidden("Only a Super Admin can give the Super Admin role.")
    _ensure_within_actor(
        actor, _role_grid(role), all_sc=role.all_subcommittees, groups=role.field_groups
    )
    return role


def _resolve_subcommittees(ids) -> list[SubCommittee]:
    ids = list(dict.fromkeys(ids or []))
    found = list(SubCommittee.objects.filter(public_id__in=ids))
    if len(found) != len(ids):
        raise ValidationFailed(fields={"sub_committee_ids": ["One or more were not found."]})
    return found


def _check_unique(username: str | None, email: str | None, exclude_pk: int | None = None) -> None:
    errors: dict[str, list[str]] = {}
    qs = User.objects.exclude(pk=exclude_pk) if exclude_pk else User.objects.all()
    if username and qs.filter(username__iexact=username).exists():
        errors["username"] = ["This username is already taken."]
    if email and qs.filter(email__iexact=email).exists():
        errors["email"] = ["Another user already has this email."]
    if errors:
        raise Conflict("Please fix the highlighted fields.", code="duplicate", fields=errors)


def _apply_role(user, role: Role) -> None:
    user.role = role
    user.is_superuser = role.code == SUPER_ADMIN
    user.is_staff = user.is_superuser  # staff only opens the API docs page


@transaction.atomic
def create_user(data: dict, *, actor):
    _check_unique(data["username"], data.get("email"))
    role = _resolve_role(data["role_id"], actor)
    scs = _resolve_subcommittees(data.get("sub_committee_ids"))
    user = User(
        username=data["username"],
        full_name=data["full_name"],
        email=data.get("email") or "",
        phone=data.get("phone") or "",
        language=data.get("language") or "en",
        must_reset_password=data.get("must_reset_password", True),
    )
    _apply_role(user, role)
    auth.check_new_password(data["password"], user)
    user.set_password(data["password"])
    user.password_changed_at = timezone.now()
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError as exc:
        raise Conflict("This username or email is already in use.", code="duplicate") from exc
    user.sub_committees.set(scs)
    audit.record(
        "create",
        table="users",
        record_id=user.public_id,
        new={
            **audit.snapshot(user, USER_AUDIT_FIELDS),
            "sub_committees": [s.code for s in scs],
        },
    )
    return user


def _guard_target(user, actor) -> None:
    if user.is_superuser and not actor.is_superuser:
        raise Forbidden("Only a Super Admin can change a Super Admin account.")


@transaction.atomic
def update_user(user, data: dict, *, actor, expected_version: int):
    _guard_target(user, actor)
    is_self = user.pk == actor.pk
    if is_self and ({"role_id", "sub_committee_ids"} & data.keys()):
        raise Forbidden("You cannot change your own role or sub-committees.")
    old = audit.snapshot(user, USER_AUDIT_FIELDS)
    old_scs = sorted(user.sub_committees.values_list("code", flat=True))
    _check_unique(None, data.get("email"), exclude_pk=user.pk)
    for field in ("full_name", "email", "phone", "language"):
        if field in data:
            setattr(user, field, data[field] or "")
    if "role_id" in data:
        role = _resolve_role(data["role_id"], actor)
        if (
            user.is_superuser
            and role.code != SUPER_ADMIN
            and _other_active_superusers(user.pk) == 0
        ):
            raise Conflict("At least one active Super Admin must remain.", code="last_super_admin")
        _apply_role(user, role)
    fields = [*USER_AUDIT_FIELDS, "role_id"]
    try:
        with transaction.atomic():
            _save_user_versioned(user, expected_version, fields)
    except IntegrityError as exc:
        raise Conflict("This email is already in use.", code="duplicate") from exc
    new_scs = old_scs
    if "sub_committee_ids" in data:
        scs = _resolve_subcommittees(data["sub_committee_ids"])
        user.sub_committees.set(scs)
        new_scs = sorted(s.code for s in scs)
    old_d, new_d = audit.diff(
        {**old, "sub_committees": old_scs},
        {**audit.snapshot(user, USER_AUDIT_FIELDS), "sub_committees": new_scs},
    )
    if new_d:
        audit.record("update", table="users", record_id=user.public_id, old=old_d, new=new_d)
    return user


def _save_user_versioned(user, expected_version: int, fields: list[str]) -> None:
    values = {name: getattr(user, name) for name in dict.fromkeys(fields)}
    values["version"] = expected_version + 1
    values["updated_at"] = timezone.now()
    if User.objects.filter(pk=user.pk, version=expected_version).update(**values) == 0:
        raise Conflict(
            "This record was changed by someone else. Reload it and try again.",
            code="stale_version",
        )
    user.version = expected_version + 1


@transaction.atomic
def set_active(user, active: bool, *, actor):
    _guard_target(user, actor)
    if user.pk == actor.pk:
        raise Forbidden("You cannot change your own active status.")
    if user.is_active == active:
        return user
    if not active and user.is_superuser and _other_active_superusers(user.pk) == 0:
        raise Conflict("At least one active Super Admin must remain.", code="last_super_admin")
    user.is_active = active
    user.save(update_fields=["is_active", "updated_at"])
    if not active:
        sessions.revoke(user)
    audit.record("update", table="users", record_id=user.public_id, new={"is_active": active})
    return user


@transaction.atomic
def admin_reset_password(user, password: str, *, actor):
    """Give a temporary password; the user must choose a new one at next sign-in."""
    _guard_target(user, actor)
    auth.check_new_password(password, user)
    user.set_password(password)
    user.must_reset_password = True
    user.password_changed_at = timezone.now()
    user.save(update_fields=["password", "must_reset_password", "password_changed_at"])
    sessions.revoke(user)
    audit.record(
        "update",
        table="users",
        record_id=user.public_id,
        new=dict(must_reset_password=True),  # noqa: C408 (literal looks like a password to Bandit)
        note="temporary password set by admin",
    )
    return user


@transaction.atomic
def admin_reset_mfa(user, *, actor):
    _guard_target(user, actor)
    MfaDevice.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()
    sessions.revoke(user)
    audit.record("update", table="users", record_id=user.public_id, note="two-step login reset")
    return user


# ---------------------------------------------------------------- own profile


@transaction.atomic
def update_me(user, data: dict, *, expected_version: int):
    old = audit.snapshot(user, ["full_name", "phone", "language"])
    for key, value in data.items():
        setattr(user, key, value or "")
    _save_user_versioned(user, expected_version, list(data.keys()))
    old_d, new_d = audit.diff(old, audit.snapshot(user, ["full_name", "phone", "language"]))
    if new_d:
        audit.record("update", table="users", record_id=user.public_id, old=old_d, new=new_d)
    return user


def change_own_password(request, current: str, new: str) -> None:
    user = request.user
    if not user.check_password(current):
        raise ValidationFailed(fields={"current_password": ["The current password is incorrect."]})
    auth.set_password(user, new, keep_session_key=request.session.session_key)
    # Keep this browser signed in after the password hash changed.
    from django.contrib.auth import update_session_auth_hash

    update_session_auth_hash(request, user)


@transaction.atomic
def start_mfa_setup(user) -> tuple[str, str]:
    if auth.confirmed_device(user) is not None:
        raise Conflict("Two-step login is already set up.", code="mfa_already_enabled")
    secret = totp.new_secret()
    MfaDevice.objects.update_or_create(
        user=user,
        defaults={"secret_encrypted": encrypt(secret), "confirmed_at": None, "last_used_step": 0},
    )
    from django.conf import settings

    account = user.email or user.username
    return secret, totp.provisioning_uri(secret, account, settings.MFA_ISSUER)


@transaction.atomic
def confirm_mfa_setup(request, code: str) -> list[str]:
    from core.crypto import decrypt

    user = request.user
    device = MfaDevice.objects.select_for_update().filter(user=user).first()
    if device is None or device.confirmed_at is not None:
        raise Conflict("Start two-step login setup first.", code="mfa_not_started")
    step = totp.verify(decrypt(device.secret_encrypted), code, last_used_step=0)
    if not step:
        raise ValidationFailed(fields={"code": ["The code is incorrect. Check the phone's time."]})
    device.confirmed_at = timezone.now()
    device.last_used_step = step
    device.save(update_fields=["confirmed_at", "last_used_step", "updated_at"])
    codes = auth.new_recovery_codes(user)
    request.session.pop(sessions.MFA_SETUP_PENDING, None)
    sessions.revoke(user, except_key=request.session.session_key)
    audit.record("update", table="users", record_id=user.public_id, note="two-step login enabled")
    return codes


def _require_password(user, password: str) -> None:
    if not user.check_password(password):
        raise ValidationFailed(fields={"password": ["The password is incorrect."]})


def regenerate_recovery_codes(user, password: str) -> list[str]:
    _require_password(user, password)
    if auth.confirmed_device(user) is None:
        raise Conflict("Two-step login is not set up.", code="mfa_not_enabled")
    codes = auth.new_recovery_codes(user)
    audit.record("update", table="users", record_id=user.public_id, note="recovery codes renewed")
    return codes


@transaction.atomic
def disable_own_mfa(user, password: str) -> None:
    _require_password(user, password)
    if auth.mfa_required(user):
        raise Forbidden("Your role requires two-step login, so it cannot be turned off.")
    MfaDevice.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()
    audit.record("update", table="users", record_id=user.public_id, note="two-step login off")


# ---------------------------------------------------------------- roles


def _check_editable_role(role: Role, actor) -> None:
    if role.is_system:
        raise Forbidden("The Super Admin role cannot be changed.")
    if not actor.is_superuser and actor.role_id == role.pk:
        raise Forbidden("You cannot change the role you hold.")


def _validate_groups(groups) -> list[str]:
    groups = list(dict.fromkeys(groups or []))
    unknown = [g for g in groups if g not in FIELD_GROUPS]
    if unknown:
        raise ValidationFailed(fields={"field_groups": [f"Unknown: {', '.join(unknown)}"]})
    return groups


@transaction.atomic
def create_role(data: dict, *, actor) -> Role:
    data["field_groups"] = _validate_groups(data.get("field_groups"))
    clone_from = data.pop("clone_from", None)
    source = None
    grid: dict[str, set[str]] = {}
    if clone_from:
        source = Role.objects.filter(public_id=clone_from).first()
        if source is None:
            raise ValidationFailed(fields={"clone_from": ["Role not found."]})
        grid = _role_grid(source)
    _ensure_within_actor(
        actor, grid, all_sc=data.get("all_subcommittees", False), groups=data["field_groups"]
    )
    code = _role_code(data["name"])
    try:
        with transaction.atomic():
            role = Role.objects.create(**data, code=code, created_by=actor, updated_by=actor)
    except IntegrityError as exc:
        raise Conflict("A role with this name already exists.", code="duplicate") from exc
    if source is not None:
        RolePermission.objects.bulk_create(
            [
                RolePermission(
                    role=role,
                    menu=p.menu,
                    **{f"can_{a}": getattr(p, f"can_{a}") for a in ACTIONS},
                )
                for p in source.permissions.select_related("menu")
            ]
        )
    audit.record_model_change("create", role)
    return role


def _role_code(name: str) -> str:
    import re
    import secrets

    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:28] or "role"
    if not Role.all_objects.filter(code=base).exists():
        return base
    return f"{base}_{secrets.token_hex(3)}"


@transaction.atomic
def update_role(role: Role, data: dict, *, actor, expected_version: int) -> Role:
    _check_editable_role(role, actor)
    if "field_groups" in data:
        data["field_groups"] = _validate_groups(data["field_groups"])
    _ensure_within_actor(
        actor,
        {},
        all_sc=data.get("all_subcommittees", False),
        groups=data.get("field_groups", []),
    )
    old = audit.snapshot(role, data.keys())
    for key, value in data.items():
        setattr(role, key, value)
    role.updated_by = actor
    try:
        with transaction.atomic():
            role.save_versioned(expected_version, [*data.keys(), "updated_by_id"])
    except IntegrityError as exc:
        raise Conflict("A role with this name already exists.", code="duplicate") from exc
    audit.record("update", table="roles", record_id=role.public_id, old=old, new=data)
    return role


@transaction.atomic
def delete_role(role: Role, *, actor) -> None:
    _check_editable_role(role, actor)
    if User.objects.filter(role=role).exists():
        raise Conflict("Move the users of this role to another role first.", code="role_in_use")
    role.soft_delete(actor)
    audit.record("delete", table="roles", record_id=role.public_id)


@transaction.atomic
def set_role_permissions(role: Role, grid: dict[str, list[str]], *, actor) -> Role:
    _check_editable_role(role, actor)
    menus = {m.code: m for m in Menu.objects.filter(code__in=grid.keys())}
    unknown = sorted(set(grid) - set(menus))
    if unknown:
        raise ValidationFailed(fields={"permissions": [f"Unknown menu: {', '.join(unknown)}"]})
    clean: dict[str, set[str]] = {}
    for code, actions in grid.items():
        bad = set(actions) - set(ACTIONS)
        if bad:
            raise ValidationFailed(fields={"permissions": [f"Unknown action for {code}."]})
        if actions:
            clean[code] = set(actions)
    _ensure_within_actor(actor, clean, all_sc=False, groups=[])
    old = {k: sorted(v) for k, v in _role_grid(role).items()}
    RolePermission.objects.filter(role=role).delete()
    RolePermission.objects.bulk_create(
        [
            RolePermission(role=role, menu=menus[code], **{f"can_{a}": True for a in actions})
            for code, actions in clean.items()
        ]
    )
    Role.objects.filter(pk=role.pk).update(version=role.version + 1, updated_by=actor)
    role.refresh_from_db()
    new = {k: sorted(v) for k, v in clean.items()}
    audit.record("update", table="role_permissions", record_id=role.public_id, old=old, new=new)
    return role


def role_grid(role: Role) -> dict[str, list[str]]:
    return {k: sorted(v, key=ACTIONS.index) for k, v in _role_grid(role).items()}


# ---------------------------------------------------------------- menus


def _check_parent(parent_id, *, self_pk: int | None = None) -> Menu | None:
    if parent_id is None:
        return None
    parent = Menu.objects.filter(public_id=parent_id).first()
    if parent is None:
        raise ValidationFailed(fields={"parent_id": ["Parent menu not found."]})
    if parent.parent_id is not None or parent.route:
        raise ValidationFailed(fields={"parent_id": ["Only a top-level group can hold sub menus."]})
    if self_pk is not None and parent.pk == self_pk:
        raise ValidationFailed(fields={"parent_id": ["A menu cannot be its own parent."]})
    return parent


def _check_route(route: str) -> None:
    if route not in ROUTES:
        raise ValidationFailed(fields={"route": ["Choose a page from the list."]})


@transaction.atomic
def create_menu(data: dict, *, actor) -> Menu:
    _check_route(data.get("route", ""))
    data["parent"] = _check_parent(data.pop("parent_id", None))
    try:
        with transaction.atomic():
            menu = Menu.objects.create(**data, created_by=actor, updated_by=actor)
    except IntegrityError as exc:
        raise Conflict("A menu with this code already exists.", code="duplicate") from exc
    audit.record_model_change("create", menu)
    return menu


@transaction.atomic
def update_menu(menu: Menu, data: dict, *, actor, expected_version: int) -> Menu:
    if "route" in data:
        _check_route(data["route"])
        if menu.is_system and data["route"] != menu.route:
            raise Forbidden("The page of a built-in menu cannot be changed.")
    if "parent_id" in data:
        parent = _check_parent(data.pop("parent_id"), self_pk=menu.pk)
        if parent is not None and menu.children.filter(is_deleted=False).exists():
            raise ValidationFailed(fields={"parent_id": ["A group with sub menus stays on top."]})
        data["parent_id"] = parent.pk if parent else None
    old = audit.snapshot(menu, data.keys())
    for key, value in data.items():
        setattr(menu, key, value)
    menu.updated_by = actor
    menu.save_versioned(expected_version, [*data.keys(), "updated_by_id"])
    audit.record("update", table="menus", record_id=menu.public_id, old=old, new=data)
    return menu


@transaction.atomic
def delete_menu(menu: Menu, *, actor) -> None:
    if menu.is_system:
        raise Forbidden("Built-in menus can be hidden but not deleted.")
    if menu.children.filter(is_deleted=False).exists():
        raise Conflict("Delete or move its sub menus first.", code="menu_has_children")
    menu.soft_delete(actor)
    audit.record("delete", table="menus", record_id=menu.public_id)


def visible_menu(user) -> list[dict]:
    """The sidebar tree for this user: only active items they may view, and groups that
    still have at least one visible item."""
    perms = None if user.is_superuser else access.permission_map(user)
    items = list(Menu.objects.filter(is_active=True).order_by("order", "id"))

    def node(m: Menu) -> dict:
        return {
            "code": m.code,
            "label_en": m.label_en,
            "label_ml": m.label_ml,
            "route": m.route,
            "icon": m.icon,
            "children": [],
        }

    def allowed(m: Menu) -> bool:
        return m.code == "profile" or perms is None or "view" in perms.get(m.code, set())

    tops = [m for m in items if m.parent_id is None]
    out = []
    for top in tops:
        n = node(top)
        if top.route:
            if allowed(top):
                out.append(n)
            continue
        n["children"] = [node(c) for c in items if c.parent_id == top.pk and allowed(c)]
        if n["children"]:
            out.append(n)
    return out


def get_by_public_id(model, public_id):
    obj = model.objects.filter(public_id=public_id).first()
    if obj is None:
        raise NotFound()
    return obj
