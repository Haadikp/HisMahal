"""JSON log lines with personal data masked. Never log passwords, tokens or personal data."""

import json
import logging
import re
from datetime import UTC, datetime

from core.context import get_context

SENSITIVE_KEYS = re.compile(
    r"(password|passwd|secret|token|otp|authorization|cookie|session|phone|mobile|email|"
    r"account_no|aadhaar|dob|name)",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")
STANDARD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


def scrub_text(text: str) -> str:
    text = EMAIL_RE.sub("[email]", text)
    return PHONE_RE.sub("[phone]", text)


def scrub_value(key: str, value):
    if SENSITIVE_KEYS.search(key):
        return "[masked]"
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, dict):
        return {k: scrub_value(str(k), v) for k, v in value.items()}
    return value


class PiiFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_text(record.msg)
        if record.args:
            record.args = tuple(
                scrub_text(a) if isinstance(a, str) else a
                for a in (record.args if isinstance(record.args, tuple) else (record.args,))
            )
        for key in list(vars(record)):
            if key not in STANDARD_ATTRS:
                setattr(record, key, scrub_value(key, getattr(record, key)))
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ctx = get_context()
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "request_id": ctx.request_id or None,
            "user_id": ctx.user_id,
        }
        for key, value in vars(record).items():
            if key not in STANDARD_ATTRS:
                payload[key] = value
        if record.exc_info:
            # Exception type and message only; full tracebacks go to Sentry, not to log files.
            exc = record.exc_info[1]
            payload["error"] = f"{type(exc).__name__}: {scrub_text(str(exc))[:500]}"
        return json.dumps(payload, default=str)
