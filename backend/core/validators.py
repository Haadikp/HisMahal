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


IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
ACCOUNT_NO_RE = re.compile(r"^\d{9,18}$")
LANDLINE_RE = re.compile(r"^0?\d{2,5}[\s-]?\d{5,8}$")
LABEL_BAD_RE = re.compile(r"[<>\x00-\x1f\x7f]")


def clean_label(value: str, *, max_length: int = 120) -> str:
    """Names of master records ("Plus Two", "Ward 5", "B.Tech"): any script and digits,
    no angle brackets or control characters, spaces collapsed."""
    value = " ".join(value.split())
    if not value:
        raise ValueError("This field is required.")
    if len(value) > max_length:
        raise ValueError(f"Must be at most {max_length} characters.")
    if LABEL_BAD_RE.search(value):
        raise ValueError("Angle brackets and control characters are not allowed.")
    return value


def clean_ifsc(value: str) -> str:
    value = value.strip().upper()
    if not IFSC_RE.match(value):
        raise ValueError("IFSC is 4 letters, then 0, then 6 letters or digits (e.g. SBIN0001234).")
    return value


def clean_account_no(value: str) -> str:
    value = value.replace(" ", "").strip()
    if not ACCOUNT_NO_RE.match(value):
        raise ValueError("Account number must be 9 to 18 digits.")
    return value


def clean_landline(value: str) -> str:
    value = value.strip()
    if value and not LANDLINE_RE.match(value):
        raise ValueError("Enter a landline number with STD code, e.g. 0483 2734567.")
    return value
