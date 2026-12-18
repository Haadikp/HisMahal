"""Settings shared by every environment. Secrets always come from environment variables."""

from pathlib import Path

from celery.schedules import crontab

from config.env import env, env_bool, env_int, env_list

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "core",
    "modules.identity",
    "modules.organisation",
    "modules.masters",
    "modules.families",
    "modules.accounts",
    "modules.reports",
    "modules.operations",
]

MIDDLEWARE = [
    "core.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "core.middleware.RejectDuplicateQueryParamsMiddleware",
    "modules.identity.middleware.SessionGuardMiddleware",
    "core.scoping.ScopeMiddleware",
    "core.idempotency.IdempotencyMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ],
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "mahal"),
        "USER": env("POSTGRES_USER", "mahal"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": env_int("POSTGRES_CONN_MAX_AGE", 60),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            # Stop runaway report queries instead of letting them hold the server.
            "options": "-c statement_timeout=30000",
        },
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "identity.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "core.validators.MaximumLengthPasswordValidator"},
]

REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "mm",
    }
}

# Sessions: server-side, HttpOnly cookie. Idle timeout is enforced in the identity module.
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_COOKIE_NAME = "mm_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 12 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_NAME = "mm_csrftoken"
CSRF_HEADER_NAME = "HTTP_X_CSRFTOKEN"
CSRF_COOKIE_SAMESITE = "Lax"
# The SPA reads the CSRF cookie and echoes it in a header, so it cannot be HttpOnly.
CSRF_COOKIE_HTTPONLY = False

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("ml", "Malayalam")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DATA_UPLOAD_MAX_MEMORY_SIZE = 1 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 500

# Security headers
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_CSP = {
    "default-src": ["'self'"],
    "script-src": ["'self'"],
    "style-src": ["'self'"],
    "img-src": ["'self'", "data:"],
    "font-src": ["'self'"],
    "connect-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'none'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
}
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"

# Platform services
FILE_STORAGE_ROOT = Path(env("FILE_STORAGE_ROOT", str(BASE_DIR / "var" / "files")))
FILE_MAX_BYTES = env_int("FILE_MAX_BYTES", 5 * 1024 * 1024)
FILE_MAX_IMAGE_PIXELS = 40_000_000
FILE_SCAN_HOOK = env("FILE_SCAN_HOOK", "")  # dotted path to a callable(path) -> bool
FILE_SERVE_WITH_X_ACCEL = env_bool("FILE_SERVE_WITH_X_ACCEL", False)
FILE_X_ACCEL_PREFIX = "/protected-files/"

IDEMPOTENCY_TTL_HOURS = 24
# Responses of these paths carry secrets (MFA keys, recovery codes), so they are never stored.
IDEMPOTENCY_EXEMPT_PATHS = ["/api/v1/auth/", "/api/v1/me/mfa/", "/api/v1/me/password"]
SCOPE_RESOLVER = "modules.identity.access.scope_for_user"
PERMISSION_RESOLVER = "modules.identity.access.user_has_perm"

AUDIT_MASKED_FIELDS = {
    "password",
    "token",
    "secret",
    "otp",
    "account_no",
    "account_number",
    "recovery_codes",
}

# Celery
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = None
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_TIME_LIMIT = 15 * 60
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "purge-idempotency-keys": {
        "task": "core.tasks.purge_idempotency_keys",
        "schedule": 60 * 60,
    },
    "deliver-outbox": {"task": "modules.operations.tasks.deliver_outbox", "schedule": 60},
    "retention-sweep": {
        "task": "modules.operations.tasks.retention_sweep",
        "schedule": crontab(hour=3, minute=15),
    },
    "check-backups": {
        "task": "modules.operations.tasks.check_backups",
        "schedule": crontab(hour=9, minute=0),
    },
}

# Backups (M14): written by the backup container. Empty means "not set up on this server".
BACKUP_DIR = env("BACKUP_DIR", "")
BACKUP_REQUEST_DIR = env("BACKUP_REQUEST_DIR", "")

# Notifications and payments (M14): interfaces only until providers are chosen.
NOTIFY_PROVIDERS = {
    "email": "modules.operations.notify.EmailProvider",
    "sms": env("NOTIFY_SMS_PROVIDER", "modules.operations.notify.LogOnlyProvider"),
    "whatsapp": env("NOTIFY_WHATSAPP_PROVIDER", "modules.operations.notify.LogOnlyProvider"),
}
PAYMENT_GATEWAY = env("PAYMENT_GATEWAY", "modules.operations.payments.NoGateway")

# Retention (FR-14.4), in days. The audit log and the books are kept permanently.
RETENTION_SESSION_DAYS = env_int("RETENTION_SESSION_DAYS", 180)
RETENTION_OUTBOX_DAYS = env_int("RETENTION_OUTBOX_DAYS", 90)
RETENTION_REPORT_JOB_DAYS = env_int("RETENTION_REPORT_JOB_DAYS", 7)

# Logging: JSON lines, personal data masked by core.logging.
LOG_LEVEL = env("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"pii": {"()": "core.logging.PiiFilter"}},
    "formatters": {"json": {"()": "core.logging.JsonFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["pii"],
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}

FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", "")

# Authentication policy (Phase 1, FR-2.x)
LOGIN_MAX_FAILURES_PER_ACCOUNT = 5
LOGIN_MAX_FAILURES_PER_IP = 20
LOGIN_FAILURE_WINDOW_SECONDS = 15 * 60
LOGIN_LOCKOUT_SECONDS = 15 * 60
SESSION_IDLE_TIMEOUT_SECONDS = env_int("SESSION_IDLE_TIMEOUT_SECONDS", 30 * 60)
PASSWORD_RESET_TIMEOUT = 30 * 60
MFA_ISSUER = env("MFA_ISSUER", "Mahal Manager")
FRONTEND_BASE_URL = env("FRONTEND_BASE_URL", "http://localhost:5173")

# Email (Django 6.1 MAILERS). Console output by default; set MAIL_BACKEND=smtp in production.
_MAIL_BACKEND = env("MAIL_BACKEND", "console")
if _MAIL_BACKEND == "smtp":
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env("MAIL_HOST", required=True),
                "port": env_int("MAIL_PORT", 587),
                "username": env("MAIL_USERNAME", ""),
                "password": env("MAIL_PASSWORD", ""),
                "use_tls": env_bool("MAIL_USE_TLS", True),
                "timeout": 15,
            },
        }
    }
else:
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Mahal Manager <no-reply@localhost>")

SENTRY_DSN = env("SENTRY_DSN", "")
APP_VERSION = env("APP_VERSION", "0.1.0")
