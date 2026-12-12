import re
import uuid

from django.conf import settings

from core.context import RequestContext, reset_context, set_context
from core.errors import error_response

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")


def client_ip(request) -> str | None:
    # nginx sets X-Real-IP; we never trust a client-supplied X-Forwarded-For chain directly.
    ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR")
    return ip or None


class RequestIdMiddleware:
    """Gives every request an id, used in logs, audit events and error responses."""

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.META.get("HTTP_X_REQUEST_ID", "")
        request_id = incoming if REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        request.request_id = request_id
        token = set_context(RequestContext(request_id=request_id, ip=client_ip(request)))
        try:
            response = self.get_response(request)
        finally:
            reset_context(token)
        response["X-Request-ID"] = request_id
        return response


class SecurityHeadersMiddleware:
    """Headers Django does not set itself; also binds the logged-in user to the request context."""

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            set_context(
                RequestContext(
                    request_id=getattr(request, "request_id", ""),
                    user_id=user.pk,
                    ip=client_ip(request),
                )
            )
        response = self.get_response(request)
        response["Permissions-Policy"] = settings.PERMISSIONS_POLICY
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
        return response


class RejectDuplicateQueryParamsMiddleware:
    """Blocks HTTP parameter pollution (?a=1&a=2) on the API."""

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/api/"):
            for key in request.GET:
                if len(request.GET.getlist(key)) > 1:
                    return error_response(
                        400, "duplicate_parameter", f"The query parameter '{key}' is repeated."
                    )
        return self.get_response(request)
