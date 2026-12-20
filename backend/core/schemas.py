from ninja import Schema
from pydantic import ConfigDict


class StrictSchema(Schema):
    """Base for request bodies: unknown fields are rejected (no mass assignment)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorDetail(Schema):
    code: str
    message: str
    fields: dict[str, list[str]]
    request_id: str


class ErrorOut(Schema):
    error: ErrorDetail
