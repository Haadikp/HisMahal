import json
import re
import time

import pytest
from django.core.cache import cache
from django.test import Client

from modules.identity import totp
from modules.identity.models import MfaDevice, Role

_counter = iter(range(10**6))
STRONG = "correct horse battery 42"


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def call(client: Client, method: str, url: str, payload=None, **extra):
    kwargs = {"content_type": "application/json", **extra}
    if payload is not None:
        kwargs["data"] = json.dumps(payload)
    if method == "post" and "HTTP_IDEMPOTENCY_KEY" not in kwargs:
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"test-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    return resp, (json.loads(resp.content) if resp.content else None)


def role(code: str) -> Role:
    return Role.objects.get(code=code)


def make_user(django_user_model, username: str, role_code: str | None = None, **kw):
    user = django_user_model.objects.create_user(
        username=username, password=STRONG, email=kw.pop("email", f"{username}@example.org"), **kw
    )
    if role_code:
        r = role(role_code)
        user.role = r
        user.is_superuser = role_code == "super_admin"
        user.save()
    return user


def login(client: Client, username: str, password: str = STRONG, **extra):
    return call(
        client, "post", "/auth/login", {"username": username, "password": password}, **extra
    )


def code_for(user, offset_steps: int = 0) -> str:
    from core.crypto import decrypt

    device = MfaDevice.objects.get(user=user)
    key = totp._key(decrypt(device.secret_encrypted))
    return totp.code_at(key, totp.current_step(time.time()) + offset_steps)


def enable_mfa(client: Client, user) -> list[str]:
    resp, body = call(client, "post", "/me/mfa/setup")
    assert resp.status_code == 200, body
    resp, body = call(client, "post", "/me/mfa/confirm", {"code": code_for(user)})
    assert resp.status_code == 200, body
    return body["recovery_codes"]


def reset_link_parts(message_body: str) -> tuple[str, str]:
    match = re.search(r"#uid=([0-9a-f\-]+)&token=([A-Za-z0-9\-]+)", message_body)
    assert match, message_body
    return match.group(1), match.group(2)
