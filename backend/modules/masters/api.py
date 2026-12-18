"""HTTP API for M3 masters. Every endpoint checks permission (menu x action)."""

from uuid import UUID

from django.db.models import Q
from django.http import HttpRequest
from ninja import Query, Router, Status
from ninja.pagination import paginate

from core.pagination import PagePagination
from core.permissions import require, require_any
from core.scoping import get_scope

from . import services
from .models import (
    Area,
    BankAccount,
    Designation,
    EducationCategory,
    EducationLevel,
    EducationSpec,
)
from .schemas import (
    AccountNumberOut,
    AreaIn,
    AreaOut,
    AreaUpdate,
    BankAccountIn,
    BankAccountOut,
    BankAccountUpdate,
    CategoryOut,
    MasterFilters,
    NamedIn,
    NamedOut,
    NamedUpdate,
    OrderedIn,
    OrderedOut,
    OrderedUpdate,
    SpecOut,
)

router = Router(tags=["masters"])

# Other modules' forms need these lists (e.g. the family form needs areas).
READERS = {
    "designations": [("designations", "view")],
    "areas": [("areas", "view"), ("families", "view"), ("member_search", "view")],
    "education": [("education", "view"), ("families", "view")],
}


def _filtered(model, filters: MasterFilters):
    qs = (model.all_objects if filters.include_deleted else model.objects).all()
    if filters.q:
        qs = qs.filter(Q(name__icontains=filters.q) | Q(name_ml__icontains=filters.q))
    if filters.is_active is not None:
        qs = qs.filter(is_active=filters.is_active)
    return qs


def _simple_crud(path: str, model, menu: str, label: str, out, schema_in, schema_update):
    @router.get(f"/masters/{path}", response=list[out], operation_id=f"list_{path}")
    @paginate(PagePagination)
    def list_items(request: HttpRequest, filters: Query[MasterFilters]):
        require_any(request, *READERS[menu])
        return _filtered(model, filters).order_by("name")

    @router.post(f"/masters/{path}", response={201: out}, operation_id=f"create_{path}")
    def create_item(request: HttpRequest, payload: schema_in):
        require(request, menu, "add")
        return Status(
            201, services.create_named(model, payload.dict(), user=request.user, label=label)
        )

    @router.get(f"/masters/{path}/{{public_id}}", response=out, operation_id=f"get_{path}")
    def get_item(request: HttpRequest, public_id: UUID):
        require_any(request, *READERS[menu])
        return services.get_or_404(model.all_objects, public_id)

    @router.patch(f"/masters/{path}/{{public_id}}", response=out, operation_id=f"update_{path}")
    def update_item(request: HttpRequest, public_id: UUID, payload: schema_update):
        require(request, menu, "edit")
        obj = services.get_or_404(model.objects, public_id)
        data = payload.dict(exclude={"version"}, exclude_unset=True)
        return services.update_named(
            obj, data, user=request.user, expected_version=payload.version, label=label
        )

    @router.delete(
        f"/masters/{path}/{{public_id}}", response={204: None}, operation_id=f"delete_{path}"
    )
    def delete_item(request: HttpRequest, public_id: UUID):
        require(request, menu, "delete")
        services.delete_named(services.get_or_404(model.objects, public_id), user=request.user)
        return Status(204, None)

    @router.post(
        f"/masters/{path}/{{public_id}}/restore", response=out, operation_id=f"restore_{path}"
    )
    def restore_item(request: HttpRequest, public_id: UUID):
        require(request, menu, "delete")
        obj = services.get_or_404(model.all_objects, public_id)
        return services.restore_named(obj, user=request.user, label=label)


_simple_crud(
    "designations", Designation, "designations", "designation", NamedOut, NamedIn, NamedUpdate
)
_simple_crud("areas", Area, "areas", "area", AreaOut, AreaIn, AreaUpdate)

# ---------------------------------------------------------------- education (3 linked lists)


def _edu_list(model, filters: MasterFilters, **parent):
    qs = _filtered(model, filters).filter(**parent)
    if model is EducationCategory:
        qs = qs.select_related("level")
    elif model is EducationSpec:
        qs = qs.select_related("category")
    return list(qs.order_by("order", "name"))


@router.get("/masters/education/levels", response=list[OrderedOut])
def list_levels(request: HttpRequest, filters: Query[MasterFilters]):
    require_any(request, *READERS["education"])
    return _edu_list(EducationLevel, filters)


@router.post("/masters/education/levels", response={201: OrderedOut})
def create_level(request: HttpRequest, payload: OrderedIn):
    require(request, "education", "add")
    obj = services.create_named(
        EducationLevel, payload.dict(), user=request.user, label="education level"
    )
    return Status(201, obj)


@router.get("/masters/education/levels/{level_id}/categories", response=list[CategoryOut])
def list_categories(request: HttpRequest, level_id: UUID, filters: Query[MasterFilters]):
    require_any(request, *READERS["education"])
    level = services.get_or_404(EducationLevel.all_objects, level_id)
    return _edu_list(EducationCategory, filters, level=level)


@router.post("/masters/education/levels/{level_id}/categories", response={201: CategoryOut})
def create_category(request: HttpRequest, level_id: UUID, payload: OrderedIn):
    require(request, "education", "add")
    level = services.get_or_404(EducationLevel.objects, level_id)
    obj = services.create_named(
        EducationCategory, {**payload.dict(), "level": level}, user=request.user, label="category"
    )
    return Status(201, obj)


@router.get("/masters/education/categories/{category_id}/specs", response=list[SpecOut])
def list_specs(request: HttpRequest, category_id: UUID, filters: Query[MasterFilters]):
    require_any(request, *READERS["education"])
    cat = services.get_or_404(EducationCategory.all_objects, category_id)
    return _edu_list(EducationSpec, filters, category=cat)


@router.post("/masters/education/categories/{category_id}/specs", response={201: SpecOut})
def create_spec(request: HttpRequest, category_id: UUID, payload: OrderedIn):
    require(request, "education", "add")
    cat = services.get_or_404(EducationCategory.objects, category_id)
    obj = services.create_named(
        EducationSpec, {**payload.dict(), "category": cat}, user=request.user, label="specification"
    )
    return Status(201, obj)


def _edu_item_routes(kind: str, model, out, label: str) -> None:
    @router.patch(
        f"/masters/education/{kind}/{{public_id}}", response=out, operation_id=f"update_edu_{kind}"
    )
    def update_edu(request: HttpRequest, public_id: UUID, payload: OrderedUpdate):
        require(request, "education", "edit")
        obj = services.get_or_404(model.objects, public_id)
        data = payload.dict(exclude={"version"}, exclude_unset=True)
        return services.update_named(
            obj, data, user=request.user, expected_version=payload.version, label=label
        )

    @router.delete(
        f"/masters/education/{kind}/{{public_id}}",
        response={204: None},
        operation_id=f"delete_edu_{kind}",
    )
    def delete_edu(request: HttpRequest, public_id: UUID):
        require(request, "education", "delete")
        services.delete_named(services.get_or_404(model.objects, public_id), user=request.user)
        return Status(204, None)

    @router.post(
        f"/masters/education/{kind}/{{public_id}}/restore",
        response=out,
        operation_id=f"restore_edu_{kind}",
    )
    def restore_edu(request: HttpRequest, public_id: UUID):
        require(request, "education", "delete")
        obj = services.get_or_404(model.all_objects, public_id)
        return services.restore_named(obj, user=request.user, label=label)


_edu_item_routes("levels", EducationLevel, OrderedOut, "education level")
_edu_item_routes("categories", EducationCategory, CategoryOut, "category")
_edu_item_routes("specs", EducationSpec, SpecOut, "specification")


# ---------------------------------------------------------------- bank accounts


def _banks():
    qs = BankAccount.all_objects.select_related("sub_committee")
    scope = get_scope()
    return qs if scope.all else qs.filter(sub_committee_id__in=scope.ids)


class BankFilters(MasterFilters):
    sub_committee_id: UUID | None = None


@router.get("/masters/bank-accounts", response=list[BankAccountOut])
@paginate(PagePagination)
def list_bank_accounts(request: HttpRequest, filters: Query[BankFilters]):
    require_any(request, ("banks", "view"), ("income", "add"), ("expense", "add"))
    qs = _banks()
    if not filters.include_deleted:
        qs = qs.filter(is_deleted=False)
    if filters.q:
        qs = qs.filter(
            Q(bank_name__icontains=filters.q) | Q(branch__icontains=filters.q) | Q(last4=filters.q)
        )
    if filters.is_active is not None:
        qs = qs.filter(is_active=filters.is_active)
    if filters.sub_committee_id:
        qs = qs.filter(sub_committee__public_id=filters.sub_committee_id)
    return qs.order_by("sub_committee__name", "bank_name")


@router.post("/masters/bank-accounts", response={201: BankAccountOut})
def create_bank_account(request: HttpRequest, payload: BankAccountIn):
    require(request, "banks", "add")
    return Status(201, services.create_bank_account(payload.dict(), user=request.user))


@router.get("/masters/bank-accounts/{public_id}", response=BankAccountOut)
def get_bank_account(request: HttpRequest, public_id: UUID):
    require(request, "banks", "view")
    return services.get_or_404(_banks(), public_id)


@router.get("/masters/bank-accounts/{public_id}/account-number", response=AccountNumberOut)
def reveal_number(request: HttpRequest, public_id: UUID):
    # Full numbers are shown only to people who may edit bank accounts, and every view is audited.
    require(request, "banks", "edit")
    acc = services.get_or_404(_banks(), public_id)
    return {"account_no": services.reveal_account_number(acc)}


@router.patch("/masters/bank-accounts/{public_id}", response=BankAccountOut)
def update_bank_account(request: HttpRequest, public_id: UUID, payload: BankAccountUpdate):
    require(request, "banks", "edit")
    acc = services.get_or_404(_banks().filter(is_deleted=False), public_id)
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    return services.update_bank_account(
        acc, data, user=request.user, expected_version=payload.version
    )


@router.delete("/masters/bank-accounts/{public_id}", response={204: None})
def delete_bank_account(request: HttpRequest, public_id: UUID):
    require(request, "banks", "delete")
    acc = services.get_or_404(_banks().filter(is_deleted=False), public_id)
    services.delete_named(acc, user=request.user)
    return Status(204, None)


@router.post("/masters/bank-accounts/{public_id}/restore", response=BankAccountOut)
def restore_bank_account(request: HttpRequest, public_id: UUID):
    require(request, "banks", "delete")
    acc = services.get_or_404(_banks(), public_id)
    return services.restore_named(acc, user=request.user, label="bank account")
