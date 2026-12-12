"""Session bookkeeping: timestamps used for idle/absolute timeouts, the user's session list,
and revoking sessions (log out other devices, password change, deactivation)."""

import time
from datetime import timedelta
from importlib import import_module

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver
from django.utils import timezone

from core.middleware import client_ip

from .models import UserSession

AUTH_AT = "mm_auth_at"
SEEN_AT = "mm_seen_at"
MFA_SETUP_PENDING = "mm_mfa_setup_pending"
PENDING_UID = "mm_pending_uid"
PENDING_AT = "mm_pending_at"
PENDING_TRIES = "mm_pending_tries"


def _store():
    return import_module(settings.SESSION_ENGINE).SessionStore


@receiver(user_logged_in)
def _on_login(sender, request, user, **kwargs) -> None:
    if request is None or not hasattr(request, "session"):
        return
    now = int(time.time())
    request.session[AUTH_AT] = now
    request.session[SEEN_AT] = now
    if request.session.session_key is None:
        request.session.save()
    UserSession.objects.update_or_create(
        session_key=request.session.session_key,
        defaults={
            "user": user,
            "ip": client_ip(request),
            "user_agent": request.META.get("HTTP_USER_AGENT", "")[:300],
            "revoked_at": None,
        },
    )


@receiver(user_logged_out)
def _on_logout(sender, request, user, **kwargs) -> None:
    key = getattr(getattr(request, "session", None), "session_key", None)
    if key:
        UserSession.objects.filter(session_key=key, revoked_at=None).update(
            revoked_at=timezone.now()
        )


def touch(session_key: str) -> None:
    UserSession.objects.filter(session_key=session_key).update(last_seen_at=timezone.now())


def active_sessions(user):
    cutoff = timezone.now() - timedelta(seconds=settings.SESSION_IDLE_TIMEOUT_SECONDS)
    return UserSession.objects.filter(
        user=user, revoked_at=None, last_seen_at__gte=cutoff
    ).order_by("-last_seen_at")


def revoke(user, *, except_key: str | None = None) -> int:
    """End the user's sessions (all, or all but one). Returns how many were ended."""
    store = _store()
    rows = UserSession.objects.filter(user=user, revoked_at=None)
    if except_key:
        rows = rows.exclude(session_key=except_key)
    count = 0
    for row in rows:
        store(session_key=row.session_key).delete()
        count += 1
    rows.update(revoked_at=timezone.now())
    return count
