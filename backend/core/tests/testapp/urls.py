from django.http import HttpRequest
from django.urls import path
from ninja import NinjaAPI, Schema, Status
from ninja.pagination import paginate
from ninja.security import django_auth

from config.urls import urlpatterns as main_urlpatterns
from core.errors import Conflict, ValidationFailed, install_error_handlers
from core.pagination import PagePagination
from core.schemas import StrictSchema
from core.tests.testapp.models import Widget

api = NinjaAPI(urls_namespace="test-api", auth=django_auth)
install_error_handlers(api)


class WidgetIn(StrictSchema):
    name: str
    sub_committee_id: int


class WidgetOut(Schema):
    id: int
    name: str


@api.post("/widgets", response={201: WidgetOut})
def create_widget(request: HttpRequest, payload: WidgetIn):
    return Status(201, Widget.objects.create(**payload.dict()))


@api.get("/widgets", response=list[WidgetOut])
@paginate(PagePagination)
def list_widgets(request: HttpRequest):
    return Widget.objects.order_by("id")


@api.get("/boom")
def boom(request: HttpRequest):
    raise RuntimeError("secret internal detail /etc/passwd")


@api.get("/conflict")
def conflict(request: HttpRequest):
    raise Conflict("Already exists.")


@api.get("/rule")
def rule(request: HttpRequest):
    raise ValidationFailed(fields={"amount": ["Must be greater than 0."]})


@api.get("/public", auth=None)
def public(request: HttpRequest, q: str = ""):
    return {"q": q}


urlpatterns = [path("api/v1/_t/", api.urls), *main_urlpatterns]
