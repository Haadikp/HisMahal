"""Abstract base classes and mixins for all models."""
from sqlalchemy import func

from app.extensions import db


class BaseModel(db.Model):
    """Base for every table: auto PK + timestamps."""

    __abstract__ = True

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    created_at = db.Column(
        db.DateTime, nullable=False, server_default=func.now()
    )
    updated_at = db.Column(
        db.DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def save(self):
        """Add and flush (caller still commits the transaction)."""
        db.session.add(self)
        db.session.flush()
        return self

    @classmethod
    def get_by_id(cls, record_id):
        """Fetch by PK or return None."""
        return db.session.get(cls, record_id)


class SoftDeleteMixin:
    """Mixin for tables supporting soft-delete."""

    is_deleted = db.Column(
        db.Boolean, nullable=False, default=False, server_default=db.text("0")
    )

    def soft_delete(self):
        self.is_deleted = True

    def restore(self):
        self.is_deleted = False


class VersionedMixin:
    """Optimistic-locking mixin — callers must check version before update."""

    version = db.Column(db.Integer, nullable=False, default=1)

    def bump_version(self):
        self.version += 1
