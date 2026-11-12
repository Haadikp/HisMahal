"""Mahal Manager — Flask application factory."""
import logging
import os
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request, session, redirect, url_for
from werkzeug.exceptions import HTTPException

from config import config_by_name


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the Flask application."""
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    # ── Initialize extensions ────────────────────────────────
    _register_extensions(app)

    # ── Register blueprints ──────────────────────────────────
    _register_blueprints(app)

    # ── Error handlers ───────────────────────────────────────
    _register_error_handlers(app)

    # ── Security headers ─────────────────────────────────────
    _register_after_request(app)

    # ── Session management ───────────────────────────────────
    _register_before_request(app)

    # ── CLI commands ─────────────────────────────────────────
    _register_cli(app)

    # ── Jinja2 globals ───────────────────────────────────────
    _register_template_globals(app)

    # ── Logging ──────────────────────────────────────────────
    _configure_logging(app)

    return app


# ─────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────

def _register_extensions(app):
    from app.extensions import db, migrate, login_manager, csrf, limiter

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    if app.config.get("RATELIMIT_ENABLED", True):
        limiter.init_app(app)


def _register_blueprints(app):
    from app.blueprints.auth import auth_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.dashboard import dashboard_bp
    from app.blueprints.profile import profile_bp
    from app.blueprints.api.v1 import api_v1_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(dashboard_bp, url_prefix="/dashboard")
    app.register_blueprint(profile_bp, url_prefix="/profile")
    app.register_blueprint(api_v1_bp, url_prefix="/api/v1")

    # Root redirect
    @app.route("/")
    def index():
        return redirect(url_for("auth.login"))


def _register_error_handlers(app):
    from app.exceptions import AppException

    def _is_api():
        return request.path.startswith("/api/")

    @app.errorhandler(AppException)
    def handle_app_exception(error):
        if _is_api():
            return jsonify(error.to_dict()), error.status_code
        return render_template(
            f"errors/{error.status_code}.html", error=error
        ), error.status_code

    error_map = {
        400: ("BAD_REQUEST", "Bad request."),
        403: ("FORBIDDEN", "Permission denied."),
        404: ("NOT_FOUND", "Resource not found."),
        413: ("PAYLOAD_TOO_LARGE", "File exceeds maximum allowed size."),
        422: ("VALIDATION_ERROR", "Validation failed."),
        429: ("RATE_LIMITED", "Too many requests. Please try again later."),
        500: ("INTERNAL_ERROR", "An unexpected error occurred."),
        503: ("SERVICE_UNAVAILABLE", "Service temporarily unavailable."),
    }

    for code, (error_code, message) in error_map.items():
        def _handler(error, code=code, error_code=error_code, message=message):
            if _is_api():
                return jsonify({
                    "status": "error",
                    "error": {"code": error_code, "message": message},
                }), code
            return render_template(f"errors/{code}.html", error=error), code

        app.register_error_handler(code, _handler)

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        app.logger.exception("Unhandled exception: %s", str(error))
        if _is_api():
            return jsonify({
                "status": "error",
                "error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred."},
            }), 500
        return render_template("errors/500.html", error=error), 500


def _register_after_request(app):
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=()"
        )
        # No caching for non-static content
        if not request.path.startswith("/static"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"

        # CSP
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )

        # X-Robots-Tag for private application
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response


def _register_before_request(app):
    @app.before_request
    def check_session_timeout():
        """Enforce absolute session timeout."""
        if "_login_time" in session:
            login_time = session["_login_time"]
            if isinstance(login_time, str):
                login_time = datetime.fromisoformat(login_time)
            if not login_time.tzinfo:
                login_time = login_time.replace(tzinfo=timezone.utc)
            timeout = app.config.get("SESSION_ABSOLUTE_TIMEOUT")
            if timeout and datetime.now(timezone.utc) > login_time + timeout:
                session.clear()
                if request.path.startswith("/api/"):
                    return jsonify({
                        "status": "error",
                        "error": {"code": "UNAUTHORIZED", "message": "Session expired."},
                    }), 401
                from flask import flash
                flash("Your session has expired. Please log in again.", "warning")
                return redirect(url_for("auth.login"))


def _register_cli(app):
    @app.cli.command("seed")
    def seed_cmd():
        """Load default roles, menus, permissions, and admin user."""
        from seeds.seed import run_seed
        run_seed(app)

    @app.cli.command("create-admin")
    def create_admin_cmd():
        """Create or reset the admin user interactively."""
        import click
        from app.extensions import db
        from app.models.user import User, Role

        with app.app_context():
            role = Role.query.filter_by(name="Super Admin").first()
            if not role:
                click.echo("Error: Run 'flask seed' first to create default roles.")
                return

            username = click.prompt("Username", default="admin")
            email = click.prompt("Email", default="admin@localhost")
            password = click.prompt("Password", hide_input=True, confirmation_prompt=True)

            user = User.query.filter_by(username=username).first()
            if user:
                user.set_password(password)
                user.force_password_reset = False
                click.echo(f"Password updated for existing user '{username}'.")
            else:
                user = User(
                    username=username,
                    email=email,
                    full_name="System Administrator",
                    role_id=role.id,
                    force_password_reset=False,
                )
                user.set_password(password)
                db.session.add(user)
                click.echo(f"Admin user '{username}' created.")

            db.session.commit()


def _register_template_globals(app):
    """Inject common variables into all Jinja2 templates."""
    @app.context_processor
    def inject_globals():
        from flask_login import current_user
        menu_tree = []
        if current_user and current_user.is_authenticated:
            from app.services.user_service import UserService
            menu_tree = UserService.get_user_menu_tree(current_user)
        return {"menu_tree": menu_tree}


def _configure_logging(app):
    if not app.debug and not app.testing:
        handler = logging.StreamHandler()
        handler.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "[%(asctime)s] %(levelname)s in %(module)s: %(message)s"
        )
        handler.setFormatter(formatter)
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.INFO)
        app.logger.info("Mahal Manager application starting.")
