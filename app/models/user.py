"""User, Role, Menu, and related authentication/authorization models."""
from datetime import datetime, timedelta, timezone

from flask_login import UserMixin
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.extensions import db, login_manager
from app.models.base import BaseModel, SoftDeleteMixin, VersionedMixin

ph = PasswordHasher()


# ── User ─────────────────────────────────────────────────────
class User(BaseModel, SoftDeleteMixin, VersionedMixin, UserMixin):
    __tablename__ = "users"

    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    email = db.Column(db.String(254), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    avatar_path = db.Column(db.String(500), nullable=True)

    role_id = db.Column(
        db.Integer, db.ForeignKey("roles.id"), nullable=False, index=True
    )

    is_active = db.Column(db.Boolean, nullable=False, default=True)
    force_password_reset = db.Column(db.Boolean, nullable=False, default=False)

    # MFA
    mfa_secret = db.Column(db.String(128), nullable=True)
    mfa_enabled = db.Column(db.Boolean, nullable=False, default=False)

    # Login tracking
    last_login = db.Column(db.DateTime, nullable=True)
    failed_login_attempts = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)

    # ── Relationships ────────────────────────────────────────
    role = db.relationship("Role", back_populates="users", lazy="joined")
    sessions = db.relationship(
        "UserSession", back_populates="user", lazy="dynamic",
        cascade="all, delete-orphan",
    )
    sub_committees = db.relationship(
        "UserSubCommittee", back_populates="user", lazy="dynamic",
        cascade="all, delete-orphan",
    )

    # ── Password management ──────────────────────────────────
    def set_password(self, password: str):
        self.password_hash = ph.hash(password)

    def check_password(self, password: str) -> bool:
        try:
            return ph.verify(self.password_hash, password)
        except VerifyMismatchError:
            return False

    # ── Account locking ──────────────────────────────────────
    @property
    def is_locked(self) -> bool:
        if self.locked_until is None:
            return False
        return datetime.now(timezone.utc) < self.locked_until.replace(tzinfo=timezone.utc)

    def lock_account(self, duration: timedelta):
        self.locked_until = datetime.now(timezone.utc) + duration

    def reset_failed_attempts(self):
        self.failed_login_attempts = 0
        self.locked_until = None

    def increment_failed_attempts(self, threshold: int, lockout_duration: timedelta):
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= threshold:
            self.lock_account(lockout_duration)

    # ── Sub-committee scope ──────────────────────────────────
    def get_allowed_sub_committee_ids(self) -> list[int]:
        return [
            usc.sub_committee_id
            for usc in UserSubCommittee.query.filter_by(user_id=self.id).all()
        ]

    def __repr__(self):
        return f"<User {self.username}>"


@login_manager.user_loader
def _load_user(user_id):
    """Flask-Login callback — load active, non-deleted users only."""
    user = db.session.get(User, int(user_id))
    if user and user.is_active and not user.is_deleted:
        return user
    return None


# ── Role ─────────────────────────────────────────────────────
class Role(BaseModel, SoftDeleteMixin):
    __tablename__ = "roles"

    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(200), nullable=True)
    is_system = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    users = db.relationship("User", back_populates="role", lazy="dynamic")
    permissions = db.relationship(
        "RolePermission", back_populates="role", lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Role {self.name}>"


# ── Menu ─────────────────────────────────────────────────────
class Menu(BaseModel):
    __tablename__ = "menus"

    label = db.Column(db.String(100), nullable=False)
    icon = db.Column(db.String(50), nullable=True)
    url = db.Column(db.String(200), nullable=True)
    parent_id = db.Column(
        db.Integer, db.ForeignKey("menus.id"), nullable=True
    )
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    children = db.relationship(
        "Menu",
        backref=db.backref("parent", remote_side="Menu.id"),
        lazy="dynamic",
        order_by="Menu.sort_order",
    )

    def __repr__(self):
        return f"<Menu {self.label}>"


# ── Role ↔ Menu permissions ─────────────────────────────────
class RolePermission(BaseModel):
    __tablename__ = "role_permissions"
    __table_args__ = (
        db.UniqueConstraint("role_id", "menu_id", name="uq_role_menu"),
    )

    role_id = db.Column(
        db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False
    )
    menu_id = db.Column(
        db.Integer, db.ForeignKey("menus.id", ondelete="CASCADE"), nullable=False
    )

    can_view = db.Column(db.Boolean, nullable=False, default=False)
    can_add = db.Column(db.Boolean, nullable=False, default=False)
    can_edit = db.Column(db.Boolean, nullable=False, default=False)
    can_delete = db.Column(db.Boolean, nullable=False, default=False)
    can_export = db.Column(db.Boolean, nullable=False, default=False)
    can_print = db.Column(db.Boolean, nullable=False, default=False)

    role = db.relationship("Role", back_populates="permissions")
    menu = db.relationship("Menu", lazy="joined")

    def __repr__(self):
        return f"<RolePermission role={self.role_id} menu={self.menu_id}>"


# ── User ↔ SubCommittee scope ────────────────────────────────
class UserSubCommittee(BaseModel):
    __tablename__ = "user_sub_committees"
    __table_args__ = (
        db.UniqueConstraint("user_id", "sub_committee_id", name="uq_user_sc"),
    )

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    sub_committee_id = db.Column(db.Integer, nullable=False)

    user = db.relationship("User", back_populates="sub_committees")


# ── User sessions ────────────────────────────────────────────
class UserSession(BaseModel):
    __tablename__ = "user_sessions"
    __table_args__ = (
        db.Index("ix_user_session_active", "user_id", "is_revoked"),
    )

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    session_token = db.Column(db.String(64), unique=True, nullable=False)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(500), nullable=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_revoked = db.Column(db.Boolean, nullable=False, default=False)

    user = db.relationship("User", back_populates="sessions")

    @property
    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) > self.expires_at.replace(tzinfo=timezone.utc)


# ── Password reset tokens ───────────────────────────────────
class PasswordResetToken(BaseModel):
    __tablename__ = "password_reset_tokens"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash = db.Column(db.String(255), unique=True, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_used = db.Column(db.Boolean, nullable=False, default=False)

    @property
    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) > self.expires_at.replace(tzinfo=timezone.utc)

    @property
    def is_valid(self) -> bool:
        return not self.is_used and not self.is_expired
