"""Local development settings."""

import os

from dotenv import load_dotenv

load_dotenv(os.environ.get("ENV_FILE", ".env"))

from .base import *  # noqa: E402,F403
from .base import MIDDLEWARE  # noqa: E402

DEBUG = True
MIDDLEWARE = [m for m in MIDDLEWARE if "GZip" not in m]
