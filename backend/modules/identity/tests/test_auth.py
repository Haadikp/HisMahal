"""Sign-in, lockout, two-step login, sessions and password reset (FR-2.1 to FR-2.6)."""

import time

import pytest
from django.core import mail
from django.test import Client, override_settings

from core.models import AuditEvent
from modules.identity import sessions, totp
from modules.identity.models import RecoveryCode, UserSession

from .conftest import STRONG, call, code_for, enable_mfa, login, make_user, reset_link_parts

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- TOTP


def test_totp_matches_rfc6238_vectors():
    # RFC 6238 Appendix B, SHA-1 secret "12345678901234567890", last 6 of the 8-digit values.
    key = b"12345678901234567890"
    vectors = {59: "287082", 1111111109: "081804", 1111111111: "050471", 1234567890: "005924"}
    for t, expected in vectors.items():
        assert totp.code_at(key, t // 30) == expected


def test_totp_verify_window_and_replay():
    secret = totp.new_secret()
    key = totp._key(secret)
    now = 1_700_000_000.0
    step = totp.current_step(now)
    assert totp.verify(secret, totp.code_at(key, step), last_used_step=0, now=now) == step
    assert totp.verify(secret, totp.code_at(key, step - 1), last_used_step=0, now=now) == step - 1
    assert totp.verify(secret, totp.code_at(key, step - 2), last_used_step=0, now=now) == 0
    assert totp.verify(secret, totp.code_at(key, step), last_used_step=step, now=now) == 0
    assert totp.verify(secret, "12345", last_used_step=0, now=now) == 0
    assert totp.provisioning_uri(secret, "a@b.c", "Mahal").startswith("otpauth://totp/Mahal%3A")


# ---------------------------------------------------------------- password sign-in


def test_login_by_username_or_email_and_logout(django_user_model):
    user = make_user(django_user_model, "accts1", "accountant")
    c = Client()
    resp, body = login(c, "ACCTS1")
    assert resp.status_code == 200
    assert body == {"next": "ok"}
    resp, me = call(c, "get", "/me")
    assert me["username"] == "accts1"
    assert me["role"]["code"] == "accountant"
    assert me["permissions"]["income"] == ["view", "add", "edit"]
    assert UserSession.objects.filter(user=user, revoked_at=None).count() == 1
    assert AuditEvent.objects.filter(action="login", actor=user).exists()

    resp, _ = call(c, "post", "/auth/logout")
    assert resp.status_code == 204
    assert call(c, "get", "/me")[0].status_code == 401
    assert UserSession.objects.filter(user=user, revoked_at=None).count() == 0

    c2 = Client()
    assert login(c2, "accts1@example.org")[1] == {"next": "ok"}


def test_wrong_password_and_unknown_user_look_the_same(django_user_model):
    make_user(django_user_model, "known1", "viewer")
    r1, b1 = login(Client(), "known1", "wrong password here")
    r2, b2 = login(Client(), "nobody99", "wrong password here")
    assert r1.status_code == r2.status_code == 401
    assert b1["error"]["message"] == b2["error"]["message"]
    assert b1["error"]["code"] == b2["error"]["code"] == "invalid_credentials"


def test_inactive_user_cannot_sign_in(django_user_model):
    make_user(django_user_model, "gone1", "viewer", is_active=False)
    assert login(Client(), "gone1")[0].status_code == 401


def test_account_lockout_after_five_failures(django_user_model):
    make_user(django_user_model, "lock1", "viewer")
    c = Client()
    for _ in range(5):
        assert login(c, "lock1", "wrong password here")[0].status_code == 401
    resp, body = login(c, "lock1")  # right password, still locked
    assert resp.status_code == 429
    assert body["error"]["code"] == "account_locked"
    assert resp["Retry-After"] == "900"


def test_ip_throttle_after_twenty_failures(django_user_model):
    make_user(django_user_model, "ipuser", "viewer")
    c = Client()
    for i in range(20):
        login(c, f"someone{i}", "wrong password here")
    resp, body = login(c, "ipuser")
    assert resp.status_code == 429
    assert body["error"]["code"] == "rate_limited"


def test_login_requires_csrf_token(django_user_model):
    make_user(django_user_model, "csrf1", "viewer")
    c = Client(enforce_csrf_checks=True)
    resp, body = login(c, "csrf1")
    assert resp.status_code == 403
    assert body["error"]["code"] == "csrf_failed"
    token = call(c, "get", "/csrf")[1]["csrf_token"]
    resp, body = login(c, "csrf1", HTTP_X_CSRFTOKEN=token)
    assert resp.status_code == 200, body


def test_login_rejects_unknown_fields(django_user_model):
    resp, _ = call(
        Client(), "post", "/auth/login", {"username": "a", "password": "b", "is_superuser": True}
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------- two-step login


def test_admin_must_set_up_mfa_then_uses_it(django_user_model):
    admin = make_user(django_user_model, "boss1", "mahal_admin")
    c = Client()
    assert login(c, "boss1")[1] == {"next": "mfa_setup_required"}
    resp, body = call(c, "get", "/sub-committees")
    assert resp.status_code == 403
    assert body["error"]["code"] == "mfa_setup_required"
    assert call(c, "get", "/me")[1]["mfa_setup_pending"] is True

    codes = enable_mfa(c, admin)
    assert len(codes) == 10
    assert RecoveryCode.objects.filter(user=admin).count() == 10
    assert call(c, "get", "/sub-committees")[0].status_code == 200

    # Next sign-in asks for a code; the session is not signed in until it is given.
    c2 = Client()
    assert login(c2, "boss1")[1] == {"next": "mfa_required"}
    assert call(c2, "get", "/me")[0].status_code == 401
    resp, body = call(c2, "post", "/auth/mfa", {"code": "000000"})
    assert resp.status_code == 401
    assert body["error"]["code"] == "invalid_code"
    good = code_for(admin, offset_steps=1)
    assert call(c2, "post", "/auth/mfa", {"code": good})[1] == {"next": "ok"}
    assert call(c2, "get", "/me")[0].status_code == 200

    # The same code cannot be used again (replay).
    c3 = Client()
    login(c3, "boss1")
    assert call(c3, "post", "/auth/mfa", {"code": good})[0].status_code == 401

    # A recovery code works once.
    c4 = Client()
    login(c4, "boss1")
    assert call(c4, "post", "/auth/mfa", {"code": codes[0].upper()})[1] == {"next": "ok"}
    c5 = Client()
    login(c5, "boss1")
    assert call(c5, "post", "/auth/mfa", {"code": codes[0]})[0].status_code == 401


def test_too_many_wrong_codes_restarts_sign_in(django_user_model):
    user = make_user(django_user_model, "boss2", "mahal_admin")
    c = Client()
    login(c, "boss2")
    enable_mfa(c, user)
    c2 = Client()
    login(c2, "boss2")
    for _ in range(4):
        assert (
            call(c2, "post", "/auth/mfa", {"code": "111111"})[1]["error"]["code"] == "invalid_code"
        )
    _resp, body = call(c2, "post", "/auth/mfa", {"code": "111111"})
    assert body["error"]["code"] == "mfa_too_many"
    _resp, body = call(c2, "post", "/auth/mfa", {"code": code_for(user, 1)})
    assert body["error"]["code"] == "mfa_expired"


def test_mfa_secret_is_encrypted_and_responses_not_cached(django_user_model):
    from core.models import IdempotencyKey
    from modules.identity.models import MfaDevice

    user = make_user(django_user_model, "enc1", "viewer")
    c = Client()
    login(c, "enc1")
    _resp, body = call(c, "post", "/me/mfa/setup")
    assert body["qr_svg"].startswith("data:image/svg+xml;base64,")
    stored = MfaDevice.objects.get(user=user).secret_encrypted
    assert body["secret"] not in stored
    assert not IdempotencyKey.objects.filter(path__startswith="/api/v1/me/mfa/").exists()


def test_optional_mfa_can_be_turned_off_but_required_cannot(django_user_model):
    viewer = make_user(django_user_model, "view9", "viewer")
    c = Client()
    login(c, "view9")
    enable_mfa(c, viewer)
    resp, _ = call(c, "post", "/me/mfa/disable", {"password": "wrong"})
    assert resp.status_code == 422
    assert call(c, "post", "/me/mfa/disable", {"password": STRONG})[0].status_code == 204

    admin = make_user(django_user_model, "boss3", "mahal_admin")
    c2 = Client()
    login(c2, "boss3")
    enable_mfa(c2, admin)
    assert call(c2, "post", "/me/mfa/disable", {"password": STRONG})[0].status_code == 403
    resp, body = call(c2, "post", "/me/mfa/recovery-codes", {"password": STRONG})
    assert resp.status_code == 200
    assert len(body["recovery_codes"]) == 10


# ---------------------------------------------------------------- sessions


def test_idle_timeout_ends_session(django_user_model):
    make_user(django_user_model, "idle1", "viewer")
    c = Client()
    login(c, "idle1")
    session = c.session
    session[sessions.SEEN_AT] = int(time.time()) - 31 * 60
    session.save()
    resp, body = call(c, "get", "/me")
    assert resp.status_code == 401
    assert body["error"]["code"] == "session_expired"
    assert call(c, "get", "/me")[0].status_code == 401


def test_absolute_timeout_ends_session(django_user_model):
    make_user(django_user_model, "abs1", "viewer")
    c = Client()
    login(c, "abs1")
    session = c.session
    session[sessions.AUTH_AT] = int(time.time()) - 13 * 3600
    session.save()
    assert call(c, "get", "/me")[1]["error"]["code"] == "session_expired"


def test_list_and_revoke_other_sessions(django_user_model):
    make_user(django_user_model, "multi1", "viewer")
    a, b = Client(), Client()
    login(a, "multi1")
    login(b, "multi1")
    _resp, rows = call(a, "get", "/me/sessions")
    assert len(rows) == 2
    assert sum(r["current"] for r in rows) == 1
    _resp, body = call(a, "post", "/me/sessions/revoke-others")
    assert body["message"].startswith("Signed out of 1")
    assert call(b, "get", "/me")[0].status_code == 401
    assert call(a, "get", "/me")[0].status_code == 200


def test_revoke_one_session(django_user_model):
    make_user(django_user_model, "multi2", "viewer")
    a, b = Client(), Client()
    login(a, "multi2")
    login(b, "multi2")
    rows = call(a, "get", "/me/sessions")[1]
    other = next(r for r in rows if not r["current"])
    current = next(r for r in rows if r["current"])
    assert call(a, "delete", f"/me/sessions/{current['id']}")[0].status_code == 404
    assert call(a, "delete", f"/me/sessions/{other['id']}")[0].status_code == 204
    assert call(b, "get", "/me")[0].status_code == 401


# ---------------------------------------------------------------- passwords


def test_forced_password_change_gate(django_user_model):
    make_user(django_user_model, "newbie", "viewer", must_reset_password=True)
    a, b = Client(), Client()
    login(b, "newbie")
    assert login(a, "newbie")[1] == {"next": "password_change_required"}
    resp, body = call(a, "get", "/sub-committees")
    assert body["error"]["code"] == "password_change_required"

    resp, body = call(
        a, "post", "/me/password", {"current_password": STRONG, "new_password": "short"}
    )
    assert resp.status_code == 422
    assert "new_password" in body["error"]["fields"]
    resp, body = call(
        a, "post", "/me/password", {"current_password": "nope", "new_password": "x" * 20}
    )
    assert "current_password" in body["error"]["fields"]
    new = "a much better passphrase 7"
    resp, _ = call(a, "post", "/me/password", {"current_password": STRONG, "new_password": new})
    assert resp.status_code == 204
    assert call(a, "get", "/sub-committees")[0].status_code == 200  # still signed in
    assert call(b, "get", "/me")[0].status_code == 401  # other session ended


def test_password_with_spaces_is_not_trimmed(django_user_model):
    user = make_user(django_user_model, "spacey", "viewer")
    user.set_password("  leading and trailing  ")
    user.save()
    assert login(Client(), "spacey", "leading and trailing")[0].status_code == 401
    assert login(Client(), "spacey", "  leading and trailing  ")[0].status_code == 200


def test_password_reset_flow(django_user_model, django_capture_on_commit_callbacks):
    make_user(django_user_model, "forgot1", "viewer")
    c = Client()
    with django_capture_on_commit_callbacks(execute=True):
        resp, body = call(c, "post", "/auth/password-reset", {"email": "FORGOT1@example.org"})
    assert resp.status_code == 202
    resp2, body2 = call(c, "post", "/auth/password-reset", {"email": "nobody@example.org"})
    assert resp2.status_code == 202
    assert body2 == body
    assert len(mail.outbox) == 1
    uid, token = reset_link_parts(str(mail.outbox[0].body))
    assert "?" not in mail.outbox[0].body.split("reset-password")[1].split("\n")[0]

    weak = call(
        c,
        "post",
        "/auth/password-reset/confirm",
        {"uid": uid, "token": token, "new_password": "password"},
    )
    assert weak[0].status_code == 422
    new = "fresh start passphrase 9"
    ok = call(
        c, "post", "/auth/password-reset/confirm", {"uid": uid, "token": token, "new_password": new}
    )
    assert ok[0].status_code == 200
    again = call(
        c,
        "post",
        "/auth/password-reset/confirm",
        {"uid": uid, "token": token, "new_password": new + "x"},
    )
    assert again[1]["error"]["code"] == "invalid_token"
    assert login(Client(), "forgot1", new)[1] == {"next": "ok"}


def test_password_reset_bad_uid_and_rate_limit(django_user_model):
    c = Client()
    _resp, body = call(
        c,
        "post",
        "/auth/password-reset/confirm",
        {
            "uid": "00000000-0000-0000-0000-000000000000",
            "token": "x" * 20,
            "new_password": "y" * 20,
        },
    )
    assert body["error"]["code"] == "invalid_token"
    for _ in range(10):
        call(c, "post", "/auth/password-reset", {"email": "x@example.org"})
    assert call(c, "post", "/auth/password-reset", {"email": "x@example.org"})[0].status_code == 429


@override_settings(SESSION_IDLE_TIMEOUT_SECONDS=1800)
def test_profile_update(django_user_model):
    make_user(django_user_model, "prof1", "viewer")
    c = Client()
    login(c, "prof1")
    me = call(c, "get", "/me")[1]
    resp, body = call(
        c,
        "patch",
        "/me",
        {
            "version": me["version"],
            "full_name": "  Abdul   Rahman ",
            "phone": "98470 12345",
            "language": "ml",
        },
    )
    assert resp.status_code == 200, body
    assert body["full_name"] == "Abdul Rahman"
    assert body["phone"] == "+919847012345"
    assert body["language"] == "ml"
    stale = call(c, "patch", "/me", {"version": me["version"], "full_name": "Other"})
    assert stale[0].status_code == 409
    assert (
        call(c, "patch", "/me", {"version": body["version"], "is_superuser": True})[0].status_code
        == 422
    )
