"""Authentication service — login, logout, password reset, MFA."""
from datetime import datetime, timedelta, timezone

import pyotp
from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models.user import User, UserSession, PasswordResetToken
from app.utils.security import generate_token, hash_token, is_strong_password
from app.utils.audit import log_action
from app.constants import (
    ACTION_LOGIN,
    ACTION_LOGIN_FAILED,
    ACTION_LOGOUT,
    ACTION_PASSWORD_CHANGE,
    ACTION_PASSWORD_RESET,
    ACTION_LOCK_ACCOUNT,
)
from app.exceptions import ValidationError, ConflictError


class AuthService:
    """Handles authentication flows. All methods work inside an app context."""

    # ── Login ────────────────────────────────────────────────
    @staticmethod
    def authenticate(username_or_email: str, password: str) -> tuple[User | None, str]:
        """Validate credentials. Returns (user, error_message).

        On success: user is returned, error is ''.
        On failure: user is None, error is a generic message (no user enumeration).
        """
        generic_error = "Invalid username or password."

        user = User.query.filter(
            ((User.username == username_or_email) | (User.email == username_or_email))
            & (User.is_deleted == False)  # noqa: E712
        ).first()

        if user is None:
            return None, generic_error

        if not user.is_active:
            return None, generic_error

        if user.is_locked:
            return None, "Account is temporarily locked. Please try again later."

        if not user.check_password(password):
            threshold = current_app.config["ACCOUNT_LOCKOUT_THRESHOLD"]
            duration = current_app.config["ACCOUNT_LOCKOUT_DURATION"]
            user.increment_failed_attempts(threshold, duration)

            if user.is_locked:
                log_action(ACTION_LOCK_ACCOUNT, "user", user.id)

            log_action(ACTION_LOGIN_FAILED, "user", user.id)
            db.session.commit()
            return None, generic_error

        # Success
        user.reset_failed_attempts()
        user.last_login = datetime.now(timezone.utc)
        log_action(ACTION_LOGIN, "user", user.id)
        db.session.commit()
        return user, ""

    # ── Session tracking ─────────────────────────────────────
    @staticmethod
    def create_session(user: User, ip: str | None, ua: str | None) -> str:
        """Record a server-side session entry and return the session token."""
        token = generate_token()
        absolute_timeout = current_app.config.get(
            "SESSION_ABSOLUTE_TIMEOUT", timedelta(hours=8)
        )
        session_record = UserSession(
            user_id=user.id,
            session_token=hash_token(token),
            ip_address=ip,
            user_agent=(ua or "")[:500],
            expires_at=datetime.now(timezone.utc) + absolute_timeout,
        )
        db.session.add(session_record)
        db.session.commit()
        return token

    @staticmethod
    def revoke_session(session_id: int, user_id: int) -> bool:
        """Revoke a specific session belonging to the user."""
        sess = UserSession.query.filter_by(id=session_id, user_id=user_id).first()
        if sess:
            sess.is_revoked = True
            db.session.commit()
            return True
        return False

    @staticmethod
    def revoke_all_sessions(user_id: int, except_token: str | None = None):
        """Revoke all active sessions for a user, optionally keeping one."""
        query = UserSession.query.filter_by(user_id=user_id, is_revoked=False)
        if except_token:
            query = query.filter(UserSession.session_token != hash_token(except_token))
        query.update({"is_revoked": True})
        db.session.commit()

    @staticmethod
    def get_active_sessions(user_id: int):
        """List active (non-revoked, non-expired) sessions."""
        now = datetime.now(timezone.utc)
        return UserSession.query.filter(
            UserSession.user_id == user_id,
            UserSession.is_revoked == False,  # noqa: E712
            UserSession.expires_at > now,
        ).order_by(UserSession.created_at.desc()).all()

    # ── Password reset ───────────────────────────────────────
    @staticmethod
    def request_password_reset(email: str) -> str | None:
        """Generate a password-reset token. Returns the raw token or None.

        Always returns quickly — caller shows a generic success message regardless.
        """
        user = User.query.filter_by(email=email, is_deleted=False).first()
        if not user or not user.is_active:
            return None  # Caller still shows "check your email"

        # Invalidate old tokens
        PasswordResetToken.query.filter_by(user_id=user.id, is_used=False).update(
            {"is_used": True}
        )

        raw_token = generate_token()
        expiry = current_app.config["PASSWORD_RESET_EXPIRY"]
        prt = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + expiry,
        )
        db.session.add(prt)
        db.session.commit()
        return raw_token

    @staticmethod
    def reset_password(raw_token: str, new_password: str) -> tuple[bool, str]:
        """Consume a reset token and set a new password."""
        token_record = PasswordResetToken.query.filter_by(
            token_hash=hash_token(raw_token)
        ).first()

        if not token_record or not token_record.is_valid:
            return False, "Invalid or expired reset link."

        ok, reason = is_strong_password(new_password)
        if not ok:
            return False, reason

        user = User.query.get(token_record.user_id)
        if not user or user.is_deleted:
            return False, "Invalid or expired reset link."

        user.set_password(new_password)
        user.force_password_reset = False
        token_record.is_used = True

        # Revoke all sessions on password reset
        AuthService.revoke_all_sessions(user.id)

        log_action(ACTION_PASSWORD_RESET, "user", user.id)
        db.session.commit()
        return True, ""

    # ── Password change (logged-in user) ─────────────────────
    @staticmethod
    def change_password(user: User, current_password: str,
                        new_password: str) -> tuple[bool, str]:
        if not user.check_password(current_password):
            return False, "Current password is incorrect."

        ok, reason = is_strong_password(new_password)
        if not ok:
            return False, reason

        user.set_password(new_password)
        user.force_password_reset = False
        user.bump_version()
        log_action(ACTION_PASSWORD_CHANGE, "user", user.id)
        db.session.commit()
        return True, ""

    # ── MFA ──────────────────────────────────────────────────
    @staticmethod
    def setup_mfa(user: User) -> dict:
        """Generate a new TOTP secret and provisioning URI."""
        secret = pyotp.random_base32()
        user.mfa_secret = secret
        db.session.commit()
        totp = pyotp.TOTP(secret)
        return {
            "secret": secret,
            "uri": totp.provisioning_uri(
                name=user.email, issuer_name="Mahal Manager"
            ),
        }

    @staticmethod
    def verify_mfa(user: User, code: str) -> bool:
        """Verify a TOTP code against the user's secret."""
        if not user.mfa_secret:
            return False
        totp = pyotp.TOTP(user.mfa_secret)
        return totp.verify(code, valid_window=1)

    @staticmethod
    def enable_mfa(user: User, code: str) -> tuple[bool, str]:
        """Verify the TOTP code and permanently enable MFA."""
        if not AuthService.verify_mfa(user, code):
            return False, "Invalid verification code."
        user.mfa_enabled = True
        db.session.commit()
        return True, ""

    @staticmethod
    def disable_mfa(user: User, code: str) -> tuple[bool, str]:
        """Disable MFA after verifying the current code."""
        if not AuthService.verify_mfa(user, code):
            return False, "Invalid verification code."
        user.mfa_enabled = False
        user.mfa_secret = None
        db.session.commit()
        return True, ""

    # ── Logout ───────────────────────────────────────────────
    @staticmethod
    def logout(user: User, session_token: str | None = None):
        if session_token:
            AuthService.revoke_session(
                UserSession.query.filter_by(
                    session_token=hash_token(session_token)
                ).first().id if UserSession.query.filter_by(
                    session_token=hash_token(session_token)
                ).first() else 0,
                user.id,
            )
        log_action(ACTION_LOGOUT, "user", user.id)
        db.session.commit()
