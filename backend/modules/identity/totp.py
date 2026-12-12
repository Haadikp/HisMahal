"""Time-based one-time passwords (RFC 6238, HMAC-SHA1, 30 s, 6 digits).

Implemented here (about 30 lines) rather than adding a dependency. Verified against the
RFC 6238 Appendix B test vectors in the test suite.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

STEP_SECONDS = 30
DIGITS = 6
WINDOW = 1  # accept one step either side for clock drift


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret_b32: str) -> bytes:
    padded = secret_b32.upper() + "=" * (-len(secret_b32) % 8)
    return base64.b32decode(padded)


def code_at(key: bytes, step: int, digits: int = DIGITS) -> str:
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**digits).zfill(digits)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP_SECONDS)


def verify(secret_b32: str, code: str, *, last_used_step: int, now: float | None = None) -> int:
    """Return the matched time step, or 0 if the code is wrong or was already used."""
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != DIGITS:
        return 0
    key = _key(secret_b32)
    step = current_step(now)
    for candidate in range(step - WINDOW, step + WINDOW + 1):
        if candidate <= last_used_step:
            continue  # replay protection: each code works once
        if hmac.compare_digest(code_at(key, candidate), code):
            return candidate
    return 0


def provisioning_uri(secret_b32: str, account: str, issuer: str) -> str:
    label = quote(f"{issuer}:{account}")
    query = urlencode({"secret": secret_b32, "issuer": issuer, "digits": DIGITS, "period": 30})
    return f"otpauth://totp/{label}?{query}"
