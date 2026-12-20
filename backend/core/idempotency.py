"""Idempotency for create requests (double clicks, retries after a network drop).

A POST to /api/v1 must carry an `Idempotency-Key` header (except exempt paths such as login).
The first request with a key runs normally and its response is stored; a repeat with the same
key and the same body gets the stored response; a repeat with a different body gets 422;
a repeat while the first is still running gets 409.
"""

import hashlib
import re
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.utils import timezone

from core.errors import error_response
from core.models import IdempotencyKey

KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{8,80}$")
HEADER = "HTTP_IDEMPOTENCY_KEY"


def _request_hash(request) -> str:
    h = hashlib.sha256()
    h.update(request.method.encode())
    h.update(request.get_full_path().encode())
    h.update(request.body)
    return h.hexdigest()


class IdempotencyMiddleware:
    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def _applies(self, request) -> bool:
        if request.method != "POST" or not request.path.startswith("/api/v1/"):
            return False
        return not any(request.path.startswith(p) for p in settings.IDEMPOTENCY_EXEMPT_PATHS)

    def __call__(self, request):
        if not self._applies(request) or not getattr(request.user, "is_authenticated", False):
            return self.get_response(request)
        key = request.META.get(HEADER, "")
        if not KEY_RE.match(key):
            return error_response(
                400,
                "idempotency_key_required",
                "A valid Idempotency-Key header is required for this request.",
            )
        # Reading the body here keeps it available to the view afterwards.
        req_hash = _request_hash(request)
        try:
            with transaction.atomic():
                record = IdempotencyKey.objects.create(
                    user=request.user,
                    key=key,
                    method=request.method,
                    path=request.path[:300],
                    request_hash=req_hash,
                )
        except IntegrityError:
            existing = IdempotencyKey.objects.filter(user=request.user, key=key).first()
            if existing is None:
                return error_response(409, "conflict", "Please retry the request.")
            if existing.request_hash != req_hash:
                return error_response(
                    422,
                    "idempotency_key_reused",
                    "This Idempotency-Key was already used for a different request.",
                )
            if existing.status_code is None:
                return error_response(
                    409, "request_in_progress", "This request is already being processed."
                )
            replay = HttpResponse(
                bytes(existing.response_body or b""),
                status=existing.status_code,
                content_type=existing.content_type or "application/json",
            )
            replay["Idempotent-Replayed"] = "true"
            return replay

        response = self.get_response(request)
        if response.status_code >= 500 or getattr(response, "streaming", False):
            record.delete()  # let the client retry a server failure with the same key
        else:
            record.status_code = response.status_code
            record.response_body = response.content
            record.content_type = response.get("Content-Type", "")[:100]
            record.save(update_fields=["status_code", "response_body", "content_type"])
        return response


def purge_expired() -> int:
    cutoff = timezone.now() - timedelta(hours=settings.IDEMPOTENCY_TTL_HOURS)
    deleted, _ = IdempotencyKey.objects.filter(created_at__lt=cutoff).delete()
    return deleted
