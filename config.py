"""Application configuration classes."""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class BaseConfig:
    """Base configuration shared across all environments."""

    # Flask core
    SECRET_KEY = os.environ.get("SECRET_KEY", "CHANGE-ME-IN-PRODUCTION")
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH_MB", 10)) * 1024 * 1024

    # SQLAlchemy
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "mysql+pymysql://mahal_user:password@localhost:3306/mahal_manager?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_size": int(os.environ.get("DATABASE_POOL_SIZE", 10)),
        "max_overflow": int(os.environ.get("DATABASE_MAX_OVERFLOW", 20)),
        "pool_pre_ping": True,
        "pool_recycle": 3600,
    }

    # Session
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.environ.get("SESSION_IDLE_TIMEOUT_MINUTES", 30))
    )
    SESSION_ABSOLUTE_TIMEOUT = timedelta(
        hours=int(os.environ.get("SESSION_ABSOLUTE_TIMEOUT_HOURS", 8))
    )

    # CSRF
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600  # 1 hour

    # Security
    PASSWORD_RESET_EXPIRY = timedelta(
        hours=int(os.environ.get("PASSWORD_RESET_EXPIRY_HOURS", 1))
    )
    ACCOUNT_LOCKOUT_THRESHOLD = int(os.environ.get("ACCOUNT_LOCKOUT_THRESHOLD", 5))
    ACCOUNT_LOCKOUT_DURATION = timedelta(
        minutes=int(os.environ.get("ACCOUNT_LOCKOUT_DURATION_MINUTES", 30))
    )

    # Rate limiting
    RATELIMIT_DEFAULT = os.environ.get("RATE_LIMIT_DEFAULT", "300/minute")
    RATELIMIT_STORAGE_URI = "memory://"

    # File uploads
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(os.getcwd(), "uploads"))
    ALLOWED_EXTENSIONS = set(
        os.environ.get("ALLOWED_EXTENSIONS", "pdf,jpg,jpeg,png,webp,doc,docx").split(",")
    )

    # Backup
    BACKUP_DIR = os.environ.get("BACKUP_DIR", os.path.join(os.getcwd(), "backups"))
    BACKUP_RETENTION_DAYS = int(os.environ.get("BACKUP_RETENTION_DAYS", 30))

    # Sentry
    SENTRY_DSN = os.environ.get("SENTRY_DSN")

    # Pagination
    DEFAULT_PAGE_SIZE = 25
    MAX_PAGE_SIZE = 100

    # Financial
    DEFAULT_FINANCIAL_YEAR_START_MONTH = 4  # April


class DevelopmentConfig(BaseConfig):
    """Development configuration."""

    DEBUG = True
    SESSION_COOKIE_SECURE = False
    SQLALCHEMY_ECHO = False


class TestingConfig(BaseConfig):
    """Testing configuration."""

    TESTING = True
    DEBUG = True
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "TEST_DATABASE_URL",
        "mysql+pymysql://mahal_user:password@localhost:3306/mahal_manager_test?charset=utf8mb4",
    )
    RATELIMIT_ENABLED = False
    ACCOUNT_LOCKOUT_THRESHOLD = 100  # Effectively disable in tests unless testing lockout


class StagingConfig(BaseConfig):
    """Staging configuration."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True


class ProductionConfig(BaseConfig):
    """Production configuration — all security flags enforced."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PREFERRED_URL_SCHEME = "https"

    # Require a real secret key
    @property
    def SECRET_KEY(self):
        key = os.environ.get("SECRET_KEY")
        if not key or key == "CHANGE-ME-IN-PRODUCTION":
            raise ValueError("SECRET_KEY must be set to a secure random value in production")
        return key


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "staging": StagingConfig,
    "production": ProductionConfig,
}
