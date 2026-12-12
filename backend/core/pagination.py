"""Standard list pagination: ?page=1&page_size=25 -> {items, page, page_size, total}."""

from typing import Any

from ninja import Field, Schema
from ninja.pagination import PaginationBase

from core.errors import NotFound

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


class PagePagination(PaginationBase):
    class Input(Schema):
        page: int = Field(1, ge=1, le=100_000)
        page_size: int = Field(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)

    class Output(Schema):
        items: list[Any]
        page: int
        page_size: int
        total: int

    items_attribute = "items"

    def paginate_queryset(self, queryset, pagination, request=None, **params) -> dict[str, Any]:
        total = queryset.count()
        start = (pagination.page - 1) * pagination.page_size
        if start >= total > 0:
            raise NotFound("That page does not exist.", code="page_out_of_range")
        return {
            "items": list(queryset[start : start + pagination.page_size]),
            "page": pagination.page,
            "page_size": pagination.page_size,
            "total": total,
        }
