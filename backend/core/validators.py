from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class MaximumLengthPasswordValidator:
    """Rejects very long passwords so hashing cannot be used for denial of service."""

    def __init__(self, max_length: int = 128) -> None:
        self.max_length = max_length

    def validate(self, password: str, user=None) -> None:
        if len(password) > self.max_length:
            raise ValidationError(
                _("Password must be at most %(max)d characters.") % {"max": self.max_length},
                code="password_too_long",
            )

    def get_help_text(self) -> str:
        return _("Your password must be at most %(max)d characters.") % {"max": self.max_length}


# ----- Field rules shared by request schemas (see the Phase 1 field validation table) -----
import re  # noqa: E402

NAME_RE = re.compile(r"^[^\W\d_](?:[^\W\d_]|[ .'\-ഀ-ൿ‌‍])*$", re.UNICODE)
MOBILE_RE = re.compile(r"^(?:\+?91[\s-]?)?([6-9]\d{9})$")
PIN_RE = re.compile(r"^[1-9]\d{5}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def clean_name(value: str, *, max_length: int = 120) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("This field is required.")
    if len(value) > max_length:
        raise ValueError(f"Must be at most {max_length} characters.")
    if not NAME_RE.match(value):
        raise ValueError("Use letters, spaces, dots, apostrophes and hyphens only.")
    return value


def clean_mobile(value: str) -> str:
    """Indian mobile number, stored as E.164 (+91XXXXXXXXXX). Empty stays empty."""
    value = value.strip().replace(" ", "")
    if not value:
        return ""
    match = MOBILE_RE.match(value)
    if not match:
        raise ValueError("Enter a 10-digit Indian mobile number starting with 6 to 9.")
    return "+91" + match.group(1)


def clean_pin(value: str) -> str:
    value = value.strip()
    if value and not PIN_RE.match(value):
        raise ValueError("PIN code must be 6 digits and cannot start with 0.")
    return value


def clean_plain_text(value: str, *, max_length: int = 1000) -> str:
    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"Must be at most {max_length} characters.")
    if "\x00" in value:
        raise ValueError("Contains invalid characters.")
    return value
