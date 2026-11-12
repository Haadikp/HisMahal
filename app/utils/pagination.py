"""Pagination helpers for list endpoints."""
from app.constants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE


def get_pagination_args(request_args, default_per_page=DEFAULT_PAGE_SIZE,
                        max_per_page=MAX_PAGE_SIZE):
    """Extract and clamp page/per_page from request query string."""
    page = max(1, request_args.get("page", 1, type=int))
    per_page = min(
        max_per_page,
        max(1, request_args.get("per_page", default_per_page, type=int)),
    )
    return page, per_page


def paginate_query(query, page, per_page):
    """Run a paginated SQLAlchemy query and return a serializable dict."""
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return {
        "items": pagination.items,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "total": pagination.total,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }
