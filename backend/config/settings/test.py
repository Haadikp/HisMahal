"""Settings for the automated test suite."""

import os
import tempfile

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-production-use-0123456789")
os.environ.setdefault("POSTGRES_PASSWORD", "mahal")

from .base import *  # noqa: F403

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
SESSION_ENGINE = "django.contrib.sessions.backends.db"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # speed only; tests never ship
FILE_STORAGE_ROOT = __import__("pathlib").Path(tempfile.mkdtemp(prefix="mm-files-"))
CELERY_TASK_ALWAYS_EAGER = True
LOGGING = {"version": 1, "disable_existing_loggers": False}

INSTALLED_APPS = [*INSTALLED_APPS, "core.tests.testapp"]  # noqa: F405
ROOT_URLCONF = "core.tests.testapp.urls"
