"""Import all models so Alembic auto-generates migrations for every table."""
from app.models.user import (  # noqa: F401
    User,
    Role,
    Menu,
    RolePermission,
    UserSubCommittee,
    UserSession,
    PasswordResetToken,
)
from app.models.audit import AuditLog  # noqa: F401
