"""Sub-committee data isolation.

Every query on sub-committee data must go through `ScopedQuerySet.for_scope()`. The scope for
the current request is resolved once by `ScopeMiddleware`. With no scope set, scoped queries
fail closed (raise) instead of returning everything. The same scope is also sent to PostgreSQL
(`app.subcommittees`) so row-level security policies can enforce it as a second layer.
"""

import contextlib
from contextvars import ContextVar
from dataclasses import dataclass, field

from django.conf import settings
from django.db import connection, models
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class Scope:
    all: bool = False
    ids: frozenset[int] = field(default_factory=frozenset)

    @classmethod
    def everything(cls) -> "Scope":
        return cls(all=True)

    @classmethod
    def none(cls) -> "Scope":
        return cls()

    @classmethod
    def of(cls, ids) -> "Scope":
        return cls(ids=frozenset(int(i) for i in ids))

    def allows(self, sub_committee_id: int | None) -> bool:
        return self.all or (sub_committee_id is not None and sub_committee_id in self.ids)

    def as_db_setting(self) -> str:
        if self.all:
            return "*"
        return ",".join(str(i) for i in sorted(self.ids)) or "none"


_scope: ContextVar[Scope | None] = ContextVar("mm_scope", default=None)


class ScopeNotSet(RuntimeError):
    pass


def get_scope() -> Scope:
    scope = _scope.get()
    if scope is None:
        raise ScopeNotSet("No sub-committee scope set for this request or task.")
    return scope


def set_scope(scope: Scope | None):
    return _scope.set(scope)


def reset_scope(token) -> None:
    _scope.reset(token)


class use_scope:  # noqa: N801 - used as a context manager, reads like a statement
    """Run a block (e.g. a Celery task) with an explicit scope."""

    def __init__(self, scope: Scope) -> None:
        self.scope = scope

    def __enter__(self) -> Scope:
        self._token = set_scope(self.scope)
        _apply_db_scope(self.scope)
        return self.scope

    def __exit__(self, *exc) -> None:
        reset_scope(self._token)
        _apply_db_scope(None)


class ScopedQuerySet(models.QuerySet):
    scope_field = "sub_committee_id"

    def for_scope(self, scope: Scope | None = None):
        scope = scope or get_scope()
        if scope.all:
            return self
        return self.filter(**{f"{self.scope_field}__in": scope.ids})


def default_scope_resolver(user) -> Scope:
    """Placeholder until M2: superusers see everything, everyone else nothing."""
    if getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False):
        return Scope.everything()
    return Scope.none()


def resolve_scope(user) -> Scope:
    resolver = import_string(settings.SCOPE_RESOLVER)
    return resolver(user)


def _apply_db_scope(scope: Scope | None) -> None:
    """Send the scope to PostgreSQL for row-level security.

    Values: "*" (all), "none" (no sub-committee), "1,4" (those ids), or "" when no request is
    active (migrations, shell, scheduled jobs), which RLS policies treat as a trusted context.
    """
    if connection.vendor != "postgresql":
        return
    value = scope.as_db_setting() if scope is not None else ""
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('app.subcommittees', %s, false)", [value])


class ScopeMiddleware:
    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        needs_db = request.path.startswith("/api/")
        scope = resolve_scope(getattr(request, "user", None))
        token = set_scope(scope)
        try:
            if needs_db:
                _apply_db_scope(scope)
            return self.get_response(request)
        finally:
            reset_scope(token)
            if needs_db:
                # Never let cleanup mask the real response.
                with contextlib.suppress(Exception):
                    _apply_db_scope(None)
