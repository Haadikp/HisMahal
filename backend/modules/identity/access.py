"""Role-based permission and sub-committee scope resolvers (plugged into core via settings).

Permissions are loaded once per request and cached on the user object, so a page that makes
several checks costs one query.
"""

from core.permissions import ACTIONS
from core.scoping import Scope

from .models import RolePermission

_CACHE_ATTR = "_mm_perm_cache"


def permission_map(user) -> dict[str, set[str]]:
    """{menu code: {actions}} for an active, non-superuser user with a role."""
    cached = getattr(user, _CACHE_ATTR, None)
    if cached is not None:
        return cached
    grid: dict[str, set[str]] = {}
    if getattr(user, "role_id", None):
        rows = RolePermission.objects.filter(
            role_id=user.role_id,
            role__is_deleted=False,
            menu__is_deleted=False,
            menu__is_active=True,
        ).select_related("menu")
        for row in rows:
            actions = set(row.actions())
            if actions:
                grid[row.menu.code] = actions
    setattr(user, _CACHE_ATTR, grid)
    return grid


def clear_cache(user) -> None:
    if hasattr(user, _CACHE_ATTR):
        delattr(user, _CACHE_ATTR)


def user_has_perm(user, menu: str, action: str) -> bool:
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    if user.is_superuser:
        return True
    return action in permission_map(user).get(menu, set())


def all_permissions(user) -> dict[str, list[str]]:
    """What the user may do, for the SPA (it only hides buttons; the server still checks)."""
    if user.is_superuser:
        from .models import Menu

        codes = Menu.objects.filter(is_active=True).values_list("code", flat=True)
        return {code: list(ACTIONS) for code in codes}
    return {code: sorted(acts, key=ACTIONS.index) for code, acts in permission_map(user).items()}


def has_field_group(user, group: str) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    role = getattr(user, "role", None)
    return bool(role and not role.is_deleted and group in (role.field_groups or []))


def scope_for_user(user) -> Scope:
    """Superusers and roles flagged 'all sub-committees' see everything; others only the
    sub-committees assigned to them; a user with none assigned sees no sub-committee data."""
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return Scope.none()
    if user.is_superuser:
        return Scope.everything()
    role = user.role if user.role_id else None
    if role is not None and not role.is_deleted and role.all_subcommittees:
        return Scope.everything()
    ids = user.sub_committees.filter(is_deleted=False).values_list("id", flat=True)
    return Scope.of(ids)
