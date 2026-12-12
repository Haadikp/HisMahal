"""Standard API errors and the single JSON error format.

Every non-2xx API response looks like:
    {"error": {"code": "...", "message": "...", "fields": {...}, "request_id": "..."}}
No stack traces, SQL or file paths are ever returned.
"""

import logging
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import DatabaseError, IntegrityError, OperationalError
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse

from core.context import get_context

logger = logging.getLogger("mm.errors")


class ApiError(Exception):
    status = 400
    default_code = "bad_request"
    default_message = "The request could not be processed."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        fields: dict[str, list[str]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.code = code or self.default_code
        self.fields = fields or {}
        self.headers = headers or {}
        super().__init__(self.message)


class BadRequest(ApiError):
    status = 400


class NotAuthenticated(ApiError):
    status = 401
    default_code = "not_authenticated"
    default_message = "Please sign in to continue."


class Forbidden(ApiError):
    status = 403
    default_code = "forbidden"
    default_message = "You do not have permission to do this."


class NotFound(ApiError):
    status = 404
    default_code = "not_found"
    default_message = "The record was not found."


class Conflict(ApiError):
    status = 409
    default_code = "conflict"
    default_message = "The request conflicts with the current state of the record."


class PayloadTooLarge(ApiError):
    status = 413
    default_code = "payload_too_large"
    default_message = "The upload is too large."


class ValidationFailed(ApiError):
    status = 422
    default_code = "validation_error"
    default_message = "Some fields need attention."


class RateLimited(ApiError):
    status = 429
    default_code = "rate_limited"
    default_message = "Too many requests. Please wait and try again."


class ServiceUnavailable(ApiError):
    status = 503
    default_code = "service_unavailable"
    default_message = "The service is temporarily unavailable. Please try again in a minute."


def error_body(
    code: str, message: str, fields: dict[str, list[str]] | None = None
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "fields": fields or {},
            "request_id": get_context().request_id,
        }
    }


def error_response(
    status: int,
    code: str,
    message: str,
    fields: dict[str, list[str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JsonResponse:
    response = JsonResponse(error_body(code, message, fields), status=status)
    for key, value in (headers or {}).items():
        response[key] = value
    return response


def _pydantic_fields(errors: list[dict[str, Any]]) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    for err in errors:
        loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path", "form")]
        # Ninja wraps the body under the parameter name; drop it when there is a deeper path.
        if len(loc) > 1:
            loc = loc[1:]
        key = ".".join(loc) or "__all__"
        msg = err.get("msg", "Invalid value.")
        if err.get("type") == "extra_forbidden":
            msg = "This field is not allowed."
        fields.setdefault(key, []).append(msg)
    return fields


def install_error_handlers(api) -> None:
    """Register handlers on a NinjaAPI instance so all errors share one format."""
    from ninja.errors import AuthenticationError, AuthorizationError
    from ninja.errors import HttpError as NinjaHttpError
    from ninja.errors import ValidationError as NinjaValidationError

    @api.exception_handler(ApiError)
    def _api_error(request: HttpRequest, exc: ApiError) -> HttpResponse:
        return error_response(exc.status, exc.code, exc.message, exc.fields, exc.headers)

    @api.exception_handler(NinjaValidationError)
    def _validation(request: HttpRequest, exc: NinjaValidationError) -> HttpResponse:
        return error_response(
            422, "validation_error", "Some fields need attention.", _pydantic_fields(exc.errors)
        )

    @api.exception_handler(AuthenticationError)
    def _authn(request: HttpRequest, exc: Exception) -> HttpResponse:
        return error_response(401, NotAuthenticated.default_code, NotAuthenticated.default_message)

    @api.exception_handler(AuthorizationError)
    def _authz(request: HttpRequest, exc: Exception) -> HttpResponse:
        return error_response(403, Forbidden.default_code, Forbidden.default_message)

    @api.exception_handler(DjangoPermissionDenied)
    def _denied(request: HttpRequest, exc: Exception) -> HttpResponse:
        return error_response(403, Forbidden.default_code, Forbidden.default_message)

    @api.exception_handler(Http404)
    def _not_found(request: HttpRequest, exc: Exception) -> HttpResponse:
        return error_response(404, NotFound.default_code, NotFound.default_message)

    @api.exception_handler(NinjaHttpError)
    def _http_error(request: HttpRequest, exc: NinjaHttpError) -> HttpResponse:
        code = {
            400: "bad_request",
            401: "not_authenticated",
            403: "forbidden",
            404: "not_found",
            405: "method_not_allowed",
            413: "payload_too_large",
            429: "rate_limited",
        }
        return error_response(exc.status_code, code.get(exc.status_code, "error"), str(exc))

    @api.exception_handler(OperationalError)
    def _db_down(request: HttpRequest, exc: Exception) -> HttpResponse:
        logger.error("database_unavailable", exc_info=exc)
        return error_response(
            503,
            ServiceUnavailable.default_code,
            ServiceUnavailable.default_message,
            headers={"Retry-After": "30"},
        )

    @api.exception_handler(IntegrityError)
    def _integrity(request: HttpRequest, exc: Exception) -> HttpResponse:
        logger.warning("integrity_error", exc_info=exc)
        return error_response(
            409, "conflict", "This conflicts with an existing record (duplicate or still in use)."
        )

    @api.exception_handler(DatabaseError)
    def _db_error(request: HttpRequest, exc: Exception) -> HttpResponse:
        logger.error("database_error", exc_info=exc)
        return error_response(500, "server_error", "Could not save. Nothing was recorded.")

    @api.exception_handler(Exception)
    def _unexpected(request: HttpRequest, exc: Exception) -> HttpResponse:
        logger.error("unhandled_exception", exc_info=exc)
        return error_response(500, "server_error", "Something went wrong. Please try again.")
