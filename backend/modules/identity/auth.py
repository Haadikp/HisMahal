"""Sign-in, two-step login, lockout and password reset (FR-2.1 to FR-2.6).

Error messages never reveal whether an account exists. Attempt counters live in the cache.
"""

import hashlib
import secrets
import time

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core import audit
from core.crypto import decrypt, keyed_hash
from core.errors import NotAuthenticated, RateLimited, ValidationFailed
from core.middleware import client_ip

from . import sessions, totp
from .models import MfaDevice, RecoveryCode

BACKEND = "django.contrib.auth.backends.ModelBackend"
PENDING_TTL_SECONDS = 5 * 60
PENDING_MAX_TRIES = 5
RESET_REQUESTS_PER_IP_PER_HOUR = 10
GENERIC_LOGIN_ERROR = "The username or password is incorrect."

User = get_user_model()


# ---------------------------------------------------------------- counters


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:32]


def _incr(key: str, ttl: int) -> int:
    if cache.add(key, 1, ttl):
        return 1
    try:
        return cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, ttl)
        return 1


def _account_key(identifier: str) -> str:
    return f"login:fail:acct:{_digest(identifier.strip().lower())}"


def _ip_key(ip: str | None) -> str:
    return f"login:fail:ip:{_digest(ip or 'unknown')}"


def _lock_key(identifier: str) -> str:
    return f"login:lock:{_digest(identifier.strip().lower())}"


def _check_limits(identifier: str, ip: str | None) -> None:
    if (cache.get(_ip_key(ip)) or 0) >= settings.LOGIN_MAX_FAILURES_PER_IP:
        raise RateLimited(
            "Too many failed sign-in attempts from this network. Try again in 15 minutes.",
            headers={"Retry-After": str(settings.LOGIN_FAILURE_WINDOW_SECONDS)},
        )
    if cache.get(_lock_key(identifier)):
        raise RateLimited(
            "Too many failed attempts for this account. Try again in 15 minutes.",
            code="account_locked",
            headers={"Retry-After": str(settings.LOGIN_LOCKOUT_SECONDS)},
        )


def _record_failure(identifier: str, ip: str | None, user) -> None:
    window = settings.LOGIN_FAILURE_WINDOW_SECONDS
    _incr(_ip_key(ip), window)
    # Counted per typed name, so unknown names lock the same way (no account enumeration).
    if _incr(_account_key(identifier), window) >= settings.LOGIN_MAX_FAILURES_PER_ACCOUNT:
        cache.set(_lock_key(identifier), 1, settings.LOGIN_LOCKOUT_SECONDS)
        cache.delete(_account_key(identifier))
    audit.record(
        "login_failed",
        table="users",
        record_id=user.public_id if user else "",
        actor_id=user.pk if user else None,
    )


def _clear_failures(identifier: str) -> None:
    cache.delete_many([_account_key(identifier), _lock_key(identifier)])


# ---------------------------------------------------------------- login


def find_user(identifier: str):
    identifier = identifier.strip()
    if not identifier:
        return None
    field = "email__iexact" if "@" in identifier else "username__iexact"
    return User.objects.filter(**{field: identifier}).select_related("role").first()


def mfa_required(user) -> bool:
    if user.is_superuser:
        return True
    role = user.role if user.role_id else None
    return bool(role and not role.is_deleted and role.mfa_required)


def confirmed_device(user) -> MfaDevice | None:
    return MfaDevice.objects.filter(user=user, confirmed_at__isnull=False).first()


def _complete_login(request, user) -> str:
    login(request, user, backend=BACKEND)
    audit.record("login", table="users", record_id=user.public_id, actor_id=user.pk)
    if user.must_reset_password:
        return "password_change_required"
    if mfa_required(user) and confirmed_device(user) is None:
        request.session[sessions.MFA_SETUP_PENDING] = True
        return "mfa_setup_required"
    return "ok"


def password_login(request, identifier: str, password: str) -> str:
    """Returns the next step: ok, mfa_required, mfa_setup_required, password_change_required."""
    ip = client_ip(request)
    _check_limits(identifier, ip)
    user = find_user(identifier)
    if user is None:
        # Spend the same hashing time as a real check so timing does not reveal accounts.
        User().set_password(password)
        _record_failure(identifier, ip, None)
        raise NotAuthenticated(GENERIC_LOGIN_ERROR, code="invalid_credentials")
    if not user.check_password(password) or not user.is_active:
        _record_failure(identifier, ip, user)
        raise NotAuthenticated(GENERIC_LOGIN_ERROR, code="invalid_credentials")
    _clear_failures(identifier)

    if confirmed_device(user) is not None:
        request.session.cycle_key()  # new session id before the half-signed-in state
        request.session[sessions.PENDING_UID] = user.pk
        request.session[sessions.PENDING_AT] = int(time.time())
        request.session[sessions.PENDING_TRIES] = 0
        return "mfa_required"
    return _complete_login(request, user)


def _clear_pending(session) -> None:
    for key in (sessions.PENDING_UID, sessions.PENDING_AT, sessions.PENDING_TRIES):
        session.pop(key, None)


def check_second_factor(user, code: str) -> bool:
    """TOTP code (with replay protection) or an unused recovery code."""
    device = confirmed_device(user)
    if device is None:
        return False
    cleaned = code.strip()
    if cleaned.replace(" ", "").isdigit():
        with transaction.atomic():
            device = MfaDevice.objects.select_for_update().get(pk=device.pk)
            step = totp.verify(
                decrypt(device.secret_encrypted), cleaned, last_used_step=device.last_used_step
            )
            if step:
                device.last_used_step = step
                device.save(update_fields=["last_used_step", "updated_at"])
                return True
        return False
    return use_recovery_code(user, cleaned)


def mfa_login(request, code: str) -> str:
    session = request.session
    uid = session.get(sessions.PENDING_UID)
    started = session.get(sessions.PENDING_AT) or 0
    if uid is None or time.time() - started > PENDING_TTL_SECONDS:
        _clear_pending(session)
        raise NotAuthenticated("Your sign-in has expired. Please start again.", code="mfa_expired")
    user = User.objects.filter(pk=uid, is_active=True).select_related("role").first()
    if user is None:
        _clear_pending(session)
        raise NotAuthenticated("Your sign-in has expired. Please start again.", code="mfa_expired")
    if not check_second_factor(user, code):
        tries = int(session.get(sessions.PENDING_TRIES) or 0) + 1
        audit.record("login_failed", table="users", record_id=user.public_id, note="second step")
        if tries >= PENDING_MAX_TRIES:
            _clear_pending(session)
            raise NotAuthenticated(
                "Too many wrong codes. Please sign in again.", code="mfa_too_many"
            )
        session[sessions.PENDING_TRIES] = tries
        raise NotAuthenticated("The code is incorrect.", code="invalid_code")
    _clear_pending(session)
    return _complete_login(request, user)


# ---------------------------------------------------------------- recovery codes

_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def _normalise_code(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch.isalnum())


def new_recovery_codes(user, count: int = 10) -> list[str]:
    codes = []
    for _ in range(count):
        raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    with transaction.atomic():
        RecoveryCode.objects.filter(user=user).delete()
        RecoveryCode.objects.bulk_create(
            [RecoveryCode(user=user, code_hash=keyed_hash(_normalise_code(c))) for c in codes]
        )
    return codes


def use_recovery_code(user, code: str) -> bool:
    digest = keyed_hash(_normalise_code(code))
    used = RecoveryCode.objects.filter(user=user, code_hash=digest, used_at=None).update(
        used_at=timezone.now()
    )
    if used:
        audit.record("other", table="users", record_id=user.public_id, note="recovery code used")
    return bool(used)


# ---------------------------------------------------------------- passwords


def check_new_password(password: str, user) -> None:
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise ValidationFailed(fields={"new_password": list(exc.messages)}) from exc


def set_password(user, password: str, *, keep_session_key: str | None = None) -> None:
    check_new_password(password, user)
    user.set_password(password)
    user.must_reset_password = False
    user.password_changed_at = timezone.now()
    user.save(update_fields=["password", "must_reset_password", "password_changed_at"])
    sessions.revoke(user, except_key=keep_session_key)
    audit.record("update", table="users", record_id=user.public_id, note="password changed")


def request_password_reset(request, email: str) -> None:
    """Queues a reset email if an active account has this address. Always looks the same."""
    ip_key = f"reset:ip:{_digest(client_ip(request) or 'unknown')}"
    if _incr(ip_key, 3600) > RESET_REQUESTS_PER_IP_PER_HOUR:
        raise RateLimited("Too many reset requests. Try again later.")
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if user is None or not user.has_usable_password():
        return
    from .tasks import send_password_reset_email

    user_id = user.pk
    transaction.on_commit(lambda: send_password_reset_email.delay(user_id))
    audit.record("other", table="users", record_id=user.public_id, note="password reset requested")


def confirm_password_reset(uid: str, token: str, new_password: str) -> None:
    invalid = ValidationFailed(
        "This reset link is invalid or has expired. Request a new one.", code="invalid_token"
    )
    try:
        user = User.objects.filter(public_id=uid, is_active=True).first()
    except ValidationError:
        user = None
    if user is None or not default_token_generator.check_token(user, token):
        raise invalid
    set_password(user, new_password)
