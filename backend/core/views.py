"""Plain Django views that sit outside the authenticated API."""

import logging

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger("mm.health")


@require_GET
@never_cache
def healthz(request: HttpRequest) -> JsonResponse:
    """Liveness: the process is up. Touches nothing else."""
    return JsonResponse({"status": "ok", "version": settings.APP_VERSION})


@require_GET
@never_cache
def readyz(request: HttpRequest) -> JsonResponse:
    """Readiness: database and cache reachable. 503 if not, so the proxy and monitors know."""
    checks: dict[str, str] = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception:
        logger.exception("readyz_database_failed")
        checks["database"] = "fail"
    try:
        cache.set("mm:readyz", "1", 5)
        checks["cache"] = "ok" if cache.get("mm:readyz") == "1" else "fail"
    except Exception:
        logger.exception("readyz_cache_failed")
        checks["cache"] = "fail"
    ok = all(v == "ok" for v in checks.values())
    response = JsonResponse(
        {"status": "ok" if ok else "fail", "checks": checks}, status=200 if ok else 503
    )
    if not ok:
        response["Retry-After"] = "30"
    return response


@require_GET
def robots_txt(request: HttpRequest) -> HttpResponse:
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")
