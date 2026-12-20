"""Per-request context (request id, actor, IP) shared with audit and logging.

Uses contextvars so it is safe with threads and async code.
"""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestContext:
    request_id: str = ""
    user_id: int | None = None
    ip: str | None = None


_EMPTY = RequestContext()
_current: ContextVar[RequestContext] = ContextVar("mm_request_context", default=_EMPTY)


def get_context() -> RequestContext:
    return _current.get()


def set_context(ctx: RequestContext):  # returns a reset token
    return _current.set(ctx)


def reset_context(token) -> None:
    _current.reset(token)
