"""Permission checks: menu item x action, enforced on the server for every protected endpoint.

The resolver is pluggable (settings.PERMISSION_RESOLVER). Until M2 provides role-based
permissions from the database, only superusers may do anything.
"""

from django.conf import settings
from django.utils.module_loading import import_string

from core.errors import Forbidden, NotAuthenticated

ACTIONS = ("view", "add", "edit", "delete", "export", "approve")


def default_permission_resolver(user, menu: str, action: str) -> bool:
    return bool(getattr(user, "is_superuser", False))


def has_perm(user, menu: str, action: str) -> bool:
    if action not in ACTIONS:
        raise ValueError(f"Unknown action {action!r}")
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    resolver = import_string(settings.PERMISSION_RESOLVER)
    return bool(resolver(user, menu, action))


def require(request, menu: str, action: str) -> None:
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False):
        raise NotAuthenticated()
    if not has_perm(user, menu, action):
        raise Forbidden()


def require_any(request, *checks: tuple[str, str]) -> None:
    """Pass if any one (menu, action) is allowed, e.g. a family form needs the area list."""
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False):
        raise NotAuthenticated()
    if not any(has_perm(user, menu, action) for menu, action in checks):
        raise Forbidden()
