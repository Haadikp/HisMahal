"""Audit log helper — records who did what, when, and how the data changed."""
from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models.audit import AuditLog
from app.utils.security import sanitize_for_log


def log_action(
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    old_values: dict | None = None,
    new_values: dict | None = None,
):
    """Create an audit log entry within the current transaction.

    The caller is responsible for committing the transaction.
    """
    user_id = None
    ip_address = None
    user_agent = None

    if has_request_context():
        ip_address = request.remote_addr
        user_agent = str(request.user_agent)[:500] if request.user_agent else None

    try:
        if current_user and current_user.is_authenticated:
            user_id = current_user.id
    except RuntimeError:
        pass  # Outside request context (e.g. CLI commands)

    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=sanitize_for_log(old_values),
        new_values=sanitize_for_log(new_values),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.session.add(entry)
