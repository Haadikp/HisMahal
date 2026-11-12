"""Route decorators for authorization, sub-committee scoping, and idempotency."""
from functools import wraps

from flask import g, request, jsonify, flash, redirect, url_for
from flask_login import current_user, login_required

from app.constants import GLOBAL_ROLES


def _is_api():
    return request.path.startswith("/api/")


def _deny(message="Permission denied"):
    if _is_api():
        return jsonify({"status": "error", "error": {"code": "FORBIDDEN", "message": message}}), 403
    flash(message, "danger")
    return redirect(url_for("dashboard.index"))


def permission_required(menu_url, action="view"):
    """Check that the current user's role has `action` on the menu identified by `menu_url`."""

    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            from app.models.user import Menu, RolePermission

            menu = Menu.query.filter_by(url=menu_url, is_active=True).first()
            if not menu:
                return _deny()

            perm = RolePermission.query.filter_by(
                role_id=current_user.role_id, menu_id=menu.id
            ).first()
            if not perm:
                return _deny()

            perm_flag = f"can_{action}"
            if not getattr(perm, perm_flag, False):
                return _deny()

            return f(*args, **kwargs)

        return decorated_function

    return decorator


def sc_scoped(f):
    """Inject ``g.allowed_sc_ids`` for the current user.

    * ``None`` means "all sub-committees" (global roles).
    * A list of ints restricts queries to those IDs.
    """

    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        from app.models.user import UserSubCommittee

        if current_user.role and current_user.role.name in GLOBAL_ROLES:
            g.allowed_sc_ids = None  # unrestricted
        else:
            g.allowed_sc_ids = [
                usc.sub_committee_id
                for usc in UserSubCommittee.query.filter_by(user_id=current_user.id).all()
            ]
        return f(*args, **kwargs)

    return decorated_function


def idempotent(param_name="idempotency_key"):
    """Prevent double-submit by checking for a duplicate idempotency key.

    Stores used keys in a simple DB table (or cache). For now, uses a
    request-scoped check — full implementation in accounts module.
    """

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            key = None
            if request.is_json:
                key = (request.get_json(silent=True) or {}).get(param_name)
            else:
                key = request.form.get(param_name)

            if key:
                g.idempotency_key = key
            return f(*args, **kwargs)

        return decorated_function

    return decorator


def admin_required(f):
    """Shortcut: only Super Admin may access."""

    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        from app.constants import ROLE_SUPER_ADMIN

        if not current_user.role or current_user.role.name != ROLE_SUPER_ADMIN:
            return _deny("This action requires Super Admin privileges.")
        return f(*args, **kwargs)

    return decorated_function
