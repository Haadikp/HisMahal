"""Custom exception hierarchy for structured error handling."""


class AppException(Exception):
    """Base application exception with HTTP status code and error code."""

    def __init__(self, message="An error occurred", status_code=500,
                 error_code="INTERNAL_ERROR", details=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details  # list of field-level errors

    def to_dict(self):
        payload = {
            "status": "error",
            "error": {
                "code": self.error_code,
                "message": self.message,
            },
        }
        if self.details:
            payload["error"]["details"] = self.details
        return payload


class ValidationError(AppException):
    """422 — input validation failed."""

    def __init__(self, message="Validation failed", details=None):
        super().__init__(
            message=message,
            status_code=422,
            error_code="VALIDATION_ERROR",
            details=details,
        )


class NotFoundError(AppException):
    """404 — resource not found (also used for IDOR prevention)."""

    def __init__(self, message="Resource not found"):
        super().__init__(message=message, status_code=404, error_code="NOT_FOUND")


class ForbiddenError(AppException):
    """403 — authenticated but not authorized."""

    def __init__(self, message="Permission denied"):
        super().__init__(message=message, status_code=403, error_code="FORBIDDEN")


class ConflictError(AppException):
    """409 — duplicate or version conflict."""

    def __init__(self, message="Conflict"):
        super().__init__(message=message, status_code=409, error_code="CONFLICT")


class RateLimitError(AppException):
    """429 — too many requests."""

    def __init__(self, message="Too many requests. Please try again later."):
        super().__init__(message=message, status_code=429, error_code="RATE_LIMITED")


class ServiceUnavailableError(AppException):
    """503 — database or dependency down."""

    def __init__(self, message="Service temporarily unavailable"):
        super().__init__(
            message=message, status_code=503, error_code="SERVICE_UNAVAILABLE"
        )
