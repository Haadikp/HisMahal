"""M2 Identity and access: users, roles, menus, role permissions, sessions, two-step login.

The User model was created in M0 so the custom user exists from the first migration.
"""

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from core.models_base import BaseModel, SoftDeleteModel

# Routes a menu item may point to. Menus are editable in the app, but only to one of these
# fixed paths, so a menu can never send a user to an arbitrary URL (FR-2.9).
ROUTES: dict[str, str] = {
    "": "(group, no page)",
    "/": "Dashboard",
    "/masters/designations": "Designations",
    "/masters/areas": "Areas",
    "/masters/member-search": "Member search",
    "/masters/banks": "Bank accounts",
    "/masters/education": "Education",
    "/families": "Families",
    "/sub-committees": "Sub-committees",
    "/accounts/heads": "Account heads",
    "/accounts/income": "Income",
    "/accounts/expense": "Expense",
    "/reports": "Reports",
    "/audit-log": "Audit log",
    "/settings": "Mahal settings",
    "/settings/years": "Financial years and period locks",
    "/settings/backup": "Backup",
    "/settings/data-requests": "Data requests",
    "/profile": "Profile",
    "/admin/menus": "Menus",
    "/admin/roles": "Roles",
    "/admin/users": "Users",
}

# Groups of sensitive fields a role may be allowed to see, on top of menu permissions.
FIELD_GROUPS: dict[str, str] = {
    "member_contact": "Member phone, address and ID numbers",
    "aid_data": "Beneficiary and aid records",
}

ACTION_FIELDS = ("view", "add", "edit", "delete", "export", "approve")


class Menu(SoftDeleteModel):
    """A sidebar entry. Its `code` is the key permissions are checked against on the server."""

    code = models.CharField(max_length=40)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    label_en = models.CharField(max_length=60)
    label_ml = models.CharField(max_length=60, blank=True)
    route = models.CharField(max_length=60, blank=True)
    icon = models.CharField(max_length=40, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "menus"
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"], condition=Q(is_deleted=False), name="uniq_menu_code"
            ),
            models.CheckConstraint(
                condition=Q(code__regex=r"^[a-z][a-z0-9_]{1,39}$"), name="menu_code_format"
            ),
        ]

    def __str__(self) -> str:
        return self.code


class Role(SoftDeleteModel):
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=300, blank=True)
    is_system = models.BooleanField(default=False)  # Super Admin: cannot be edited or deleted
    all_subcommittees = models.BooleanField(default=False)
    mfa_required = models.BooleanField(default=False)
    field_groups = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "roles"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"], condition=Q(is_deleted=False), name="uniq_role_code"
            ),
            models.UniqueConstraint(
                Lower("name"), condition=Q(is_deleted=False), name="uniq_role_name_ci"
            ),
        ]

    def __str__(self) -> str:
        return self.name


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="permissions")
    menu = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name="+")
    can_view = models.BooleanField(default=False)
    can_add = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)
    can_export = models.BooleanField(default=False)
    can_approve = models.BooleanField(default=False)

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(fields=["role", "menu"], name="uniq_role_menu"),
        ]

    def __str__(self) -> str:
        return f"{self.role_id}:{self.menu_id}"

    def actions(self) -> list[str]:
        return [a for a in ACTION_FIELDS if getattr(self, f"can_{a}")]


class User(AbstractUser):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    email = models.EmailField(max_length=254, blank=True)
    full_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=16, blank=True)
    language = models.CharField(max_length=5, default="en")
    must_reset_password = models.BooleanField(default=False)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    role = models.ForeignKey(
        Role, null=True, blank=True, on_delete=models.PROTECT, related_name="users"
    )
    sub_committees = models.ManyToManyField(
        "organisation.SubCommittee", blank=True, related_name="+", db_table="user_sub_committees"
    )
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        db_table = "users"
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="uniq_user_email_ci",
                condition=~models.Q(email=""),
            ),
            models.UniqueConstraint(Lower("username"), name="uniq_user_username_ci"),
        ]

    @property
    def display_name(self) -> str:
        return self.full_name or self.username


class UserSession(models.Model):
    """One row per signed-in browser, so a user can see and end their sessions (FR-2.6)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    session_key = models.CharField(max_length=64, unique=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "user_sessions"
        indexes = [models.Index(fields=["user", "revoked_at"])]

    def __str__(self) -> str:
        return f"session:{self.user_id}"


class MfaDevice(BaseModel):
    """A TOTP authenticator. The secret is encrypted at rest (core.crypto)."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="mfa_device")
    secret_encrypted = models.TextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_step = models.BigIntegerField(default=0)

    class Meta:
        db_table = "mfa_devices"

    def __str__(self) -> str:
        return f"mfa:{self.user_id}"


class RecoveryCode(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "mfa_recovery_codes"
        constraints = [
            models.UniqueConstraint(fields=["user", "code_hash"], name="uniq_recovery_code"),
        ]

    def __str__(self) -> str:
        return f"recovery:{self.user_id}"
