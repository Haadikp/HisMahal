"""Field-level encryption for small secrets (MFA keys, bank account numbers).

Key: FIELD_ENCRYPTION_KEY (a Fernet key) if set, otherwise derived from SECRET_KEY.
Rotating SECRET_KEY without setting FIELD_ENCRYPTION_KEY makes old values unreadable, so
production should set FIELD_ENCRYPTION_KEY explicitly and back it up with the database key.
"""

import base64
import hashlib
import hmac
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = getattr(settings, "FIELD_ENCRYPTION_KEY", "") or ""
    if not key:
        digest = hashlib.sha256(("mm-field-key:" + settings.SECRET_KEY).encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode())


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Encrypted value cannot be read with the current key.") from exc


def keyed_hash(value: str) -> str:
    """Deterministic hash for uniqueness checks on encrypted values (no plaintext stored)."""
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()
