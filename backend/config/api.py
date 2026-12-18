"""The versioned JSON API at /api/v1. Feature modules register their routers here."""

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import NinjaAPI, Schema
from ninja.security import django_auth

from core.errors import install_error_handlers

api = NinjaAPI(
    title="Mahal Manager API",
    version="1",
    urls_namespace="api-v1",
    auth=django_auth,  # session cookie + CSRF on every endpoint unless it opts out
    docs_decorator=staff_member_required,
)
install_error_handlers(api)


class CsrfOut(Schema):
    csrf_token: str


@api.get("/csrf", auth=None, response=CsrfOut, tags=["platform"])
def csrf(request: HttpRequest):
    """Sets the CSRF cookie and returns the token so the SPA can send it on writes."""
    return {"csrf_token": get_token(request)}


def _register_routers() -> None:
    from modules.accounts.api import router as accounts_router
    from modules.families.api import router as families_router
    from modules.identity.api import router as identity_router
    from modules.masters.api import router as masters_router
    from modules.operations.api import router as operations_router
    from modules.organisation.api import router as organisation_router
    from modules.reports.api import router as reports_router

    api.add_router("/", identity_router)
    api.add_router("/", organisation_router)
    api.add_router("/", masters_router)
    api.add_router("/", families_router)
    api.add_router("/", accounts_router)
    api.add_router("/", reports_router)
    api.add_router("/", operations_router)


_register_routers()
