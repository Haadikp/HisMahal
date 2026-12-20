"""Session guard: idle and absolute timeouts, plus gates that hold a signed-in user on the
password-change or two-step-setup screen until they finish it."""

import time

from django.conf import settings
from django.contrib.auth import logout

from core.errors import error_response

from . import sessions

TOUCH_EVERY_SECONDS = 60

# While a gate is active, only these API paths work (exact path or prefix ending in "/").
GATE_ALLOWED = (
    "/api/v1/me",
    "/api/v1/me/password",
    "/api/v1/me/mfa/",
    "/api/v1/auth/",
    "/api/v1/csrf",
)


def _allowed_during_gate(path: str) -> bool:
    for allowed in GATE_ALLOWED:
        if allowed.endswith("/") and path.startswith(allowed):
            return True
        if path == allowed:
            return True
    return False


class SessionGuardMiddleware:
    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return self.get_response(request)

        session = request.session
        now = int(time.time())
        auth_at = session.get(sessions.AUTH_AT)
        seen_at = session.get(sessions.SEEN_AT)
        expired = (
            auth_at is None
            or seen_at is None
            or now - seen_at > settings.SESSION_IDLE_TIMEOUT_SECONDS
            or now - auth_at > settings.SESSION_COOKIE_AGE
        )
        if expired:
            logout(request)
            if request.path.startswith("/api/"):
                return error_response(
                    401, "session_expired", "Your session has ended. Please sign in again."
                )
            return self.get_response(request)

        if now - seen_at >= TOUCH_EVERY_SECONDS:
            session[sessions.SEEN_AT] = now
            sessions.touch(session.session_key)

        if request.path.startswith("/api/") and not _allowed_during_gate(request.path):
            if user.must_reset_password:
                return error_response(
                    403,
                    "password_change_required",
                    "Please set a new password before continuing.",
                )
            if session.get(sessions.MFA_SETUP_PENDING):
                return error_response(
                    403, "mfa_setup_required", "Please set up two-step login before continuing."
                )
        return self.get_response(request)
