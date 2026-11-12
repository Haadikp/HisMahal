"""Security helpers: token generation, password validation, log sanitization."""
import hashlib
import re
import secrets


from app.constants import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH

# ── Top 100 most common passwords (subset for fast in-memory check) ──
_COMMON_PASSWORDS = frozenset([
    "123456", "password", "12345678", "qwerty", "123456789", "12345",
    "1234", "111111", "1234567", "dragon", "123123", "baseball", "abc123",
    "football", "monkey", "letmein", "shadow", "master", "666666",
    "qwertyuiop", "123321", "mustang", "1234567890", "michael", "654321",
    "superman", "1qaz2wsx", "7777777", "121212", "000000", "qazwsx",
    "123qwe", "killer", "trustno1", "jordan", "jennifer", "zxcvbnm",
    "asdfgh", "hunter", "buster", "soccer", "harley", "batman", "andrew",
    "tigger", "sunshine", "iloveyou", "2000", "charlie", "robert",
    "thomas", "hockey", "ranger", "daniel", "starwars", "klaster",
    "112233", "george", "computer", "michelle", "jessica", "pepper",
    "1111", "zxcvbn", "555555", "11111111", "131313", "freedom",
    "777777", "pass", "maggie", "159753", "aaaaaa", "ginger", "princess",
    "joshua", "cheese", "amanda", "summer", "love", "ashley", "nicole",
    "chelsea", "biteme", "matthew", "access", "yankees", "987654321",
    "dallas", "austin", "thunder", "taylor", "matrix", "admin",
    "password1", "password123", "welcome", "welcome1", "p@ssw0rd",
    "changeme", "changeme123",
])


def generate_token(nbytes: int = 32) -> str:
    """Generate a cryptographically secure URL-safe token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """One-way SHA-256 hash for storing tokens (reset, session)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_strong_password(password: str) -> tuple[bool, str]:
    """Validate password strength; returns (ok, reason)."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one digit."
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?`~]", password):
        return False, "Password must contain at least one special character."
    if password.lower() in _COMMON_PASSWORDS:
        return False, "This password is too common. Please choose a different one."
    return True, ""


_SENSITIVE_KEYS = {"password", "token", "secret", "mfa", "hash", "credential"}


def sanitize_for_log(data: dict | None) -> dict | None:
    """Strip sensitive keys from a dict before writing to audit log."""
    if data is None:
        return None
    sanitized = {}
    for key, value in data.items():
        if any(s in key.lower() for s in _SENSITIVE_KEYS):
            sanitized[key] = "***"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_for_log(value)
        else:
            sanitized[key] = value
    return sanitized
