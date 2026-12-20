"""HTTP API for M1. Every endpoint checks permission (menu x action) and sub-committee scope."""

from uuid import UUID

from django.db.models import Q
from django.http import HttpRequest
from ninja import File, Query, Router, Schema, Status
from ninja.files import UploadedFile
from ninja.pagination import paginate

from core import audit, files
from core.errors import Forbidden, NotFound
from core.numbering import format_number
from core.pagination import PagePagination
from core.permissions import require
from core.scoping import get_scope

from . import services
from .models import FinancialYear, NumberingFormat, PeriodLock, SubCommittee
from .schemas import (
    FinancialYearIn,
    FinancialYearOut,
    MahalProfileIn,
    MahalProfileOut,
    NumberingFormatIn,
    NumberingFormatOut,
    PeriodLockIn,
    PeriodLockOut,
    SubCommitteeFilters,
    SubCommitteeIn,
    SubCommitteeOut,
    SubCommitteeUpdate,
    UnlockIn,
)

router = Router(tags=["organisation"])

# ---------------------------------------------------------------- mahal profile


@router.get("/settings/mahal", response=MahalProfileOut)
def get_mahal(request: HttpRequest):
    # Any signed-in user may read the mahal's name and address (shown in the shell and on prints).
    return services.get_profile()


@router.patch("/settings/mahal", response=MahalProfileOut)
def update_mahal(request: HttpRequest, payload: MahalProfileIn):
    require(request, "settings", "edit")
    data = payload.dict(exclude={"version"})
    data["email"] = data["email"] or ""
    if "amount_lock_days" not in payload.model_fields_set:
        # Older clients do not send it; leave the setting as it is.
        data.pop("amount_lock_days")
    return services.update_profile(data, user=request.user, expected_version=payload.version)


@router.post("/settings/mahal/logo", response=MahalProfileOut)
def upload_logo(request: HttpRequest, file: File[UploadedFile]):
    require(request, "settings", "edit")
    stored = files.store_upload(file, user=request.user, kinds=(files.PNG, files.JPEG, files.WEBP))
    profile = services.get_profile()
    profile.logo = stored
    profile.save(update_fields=["logo", "updated_at"])
    audit.record("update", table="mahal_profile", record_id=1, new={"logo": str(stored.public_id)})
    return profile


@router.get("/settings/mahal/logo", auth=None)
def get_logo(request: HttpRequest):
    """The logo is shown on the login page, so it is public (it carries no personal data)."""
    profile = services.get_profile()
    if profile.logo is None:
        raise NotFound()
    response = files.serve(profile.logo)
    response["Content-Disposition"] = "inline"
    response["Cache-Control"] = "public, max-age=3600"
    return response


class PublicMahalOut(Schema):
    name: str
    name_ml: str
    address: str
    pin_code: str
    phone: str
    email: str


@router.get("/public/mahal", auth=None, response=PublicMahalOut)
def public_mahal(request: HttpRequest):
    """The mahal office's own contact details, for the public privacy notice (who to contact
    about personal data). Organisation details only; no member data."""
    return services.get_profile()


# ---------------------------------------------------------------- sub-committees


def _get_sc(public_id: UUID, include_deleted: bool = False) -> SubCommittee:
    manager = SubCommittee.all_objects if include_deleted else SubCommittee.objects
    sc = manager.filter(public_id=public_id).first()
    # Out-of-scope records answer 404, so their existence is not revealed.
    if sc is None or not get_scope().allows(sc.pk):
        raise NotFound()
    return sc


@router.get("/sub-committees", response=list[SubCommitteeOut])
@paginate(PagePagination)
def list_subcommittees(request: HttpRequest, filters: Query[SubCommitteeFilters]):
    require(request, "sub_committees", "view")
    base = SubCommittee.all_objects if filters.include_deleted else SubCommittee.objects
    qs = base.all()
    scope = get_scope()
    if not scope.all:
        qs = qs.filter(id__in=scope.ids)
    if filters.q:
        qs = qs.filter(Q(name__icontains=filters.q) | Q(code__icontains=filters.q))
    if filters.kind:
        qs = qs.filter(kind=filters.kind)
    if filters.is_active is not None:
        qs = qs.filter(is_active=filters.is_active)
    return qs.order_by("name")


@router.post("/sub-committees", response={201: SubCommitteeOut})
def create_subcommittee(request: HttpRequest, payload: SubCommitteeIn):
    require(request, "sub_committees", "add")
    return Status(201, services.create_subcommittee(payload.dict(), user=request.user))


@router.get("/sub-committees/{public_id}", response=SubCommitteeOut)
def get_subcommittee(request: HttpRequest, public_id: UUID):
    require(request, "sub_committees", "view")
    return _get_sc(public_id)


@router.patch("/sub-committees/{public_id}", response=SubCommitteeOut)
def update_subcommittee(request: HttpRequest, public_id: UUID, payload: SubCommitteeUpdate):
    require(request, "sub_committees", "edit")
    sc = _get_sc(public_id)
    data = payload.dict(exclude={"version"})
    return services.update_subcommittee(
        sc, data, user=request.user, expected_version=payload.version
    )


@router.delete("/sub-committees/{public_id}", response={204: None})
def delete_subcommittee(request: HttpRequest, public_id: UUID):
    require(request, "sub_committees", "delete")
    services.delete_subcommittee(_get_sc(public_id), user=request.user)
    return Status(204, None)


@router.post("/sub-committees/{public_id}/restore", response=SubCommitteeOut)
def restore_subcommittee(request: HttpRequest, public_id: UUID):
    require(request, "sub_committees", "delete")
    sc = _get_sc(public_id, include_deleted=True)
    services.restore_subcommittee(sc, user=request.user)
    return sc


# ---------------------------------------------------------------- financial years


def _get_fy(public_id: UUID) -> FinancialYear:
    fy = FinancialYear.objects.filter(public_id=public_id).first()
    if fy is None:
        raise NotFound()
    return fy


@router.get("/financial-years", response=list[FinancialYearOut])
def list_financial_years(request: HttpRequest):
    require(request, "financial_years", "view")
    return FinancialYear.objects.all()


@router.post("/financial-years", response={201: FinancialYearOut})
def create_financial_year(request: HttpRequest, payload: FinancialYearIn):
    require(request, "financial_years", "add")
    fy = services.create_financial_year(
        payload.start_date, user=request.user, make_current=payload.make_current
    )
    return Status(201, fy)


@router.post("/financial-years/{public_id}/set-current", response=FinancialYearOut)
def set_current_year(request: HttpRequest, public_id: UUID):
    require(request, "financial_years", "edit")
    return services.set_current_year(_get_fy(public_id), user=request.user)


@router.post("/financial-years/{public_id}/close", response=FinancialYearOut)
def close_financial_year(request: HttpRequest, public_id: UUID):
    require(request, "financial_years", "approve")
    if not request.user.is_superuser:
        # Matrix: Mahal Admin may lock months but only Super Admin closes a whole year.
        raise Forbidden("Only a Super Admin can close a financial year.")
    return services.close_financial_year(_get_fy(public_id), user=request.user)


# ---------------------------------------------------------------- period locks


@router.get("/period-locks", response=list[PeriodLockOut])
def list_period_locks(request: HttpRequest, sub_committee_id: UUID | None = None):
    require(request, "financial_years", "view")
    qs = PeriodLock.scoped.for_scope().select_related("sub_committee", "locked_by")
    if sub_committee_id:
        qs = qs.filter(sub_committee__public_id=sub_committee_id)
    return qs.order_by("-month", "sub_committee__name")[:500]


@router.post("/period-locks", response={201: PeriodLockOut})
def lock_period(request: HttpRequest, payload: PeriodLockIn):
    require(request, "financial_years", "approve")
    sc = _get_sc(payload.sub_committee_id)
    lock = services.lock_period(sc, payload.month, user=request.user, reason=payload.reason)
    return Status(201, lock)


@router.post("/period-locks/{lock_id}/unlock", response={204: None})
def unlock_period(request: HttpRequest, lock_id: int, payload: UnlockIn):
    require(request, "financial_years", "approve")
    lock = PeriodLock.scoped.for_scope().filter(pk=lock_id).first()
    if lock is None:
        raise NotFound()
    services.unlock_period(lock, user=request.user, reason=payload.reason)
    return Status(204, None)


# ---------------------------------------------------------------- numbering formats


def _example(fmt: NumberingFormat) -> NumberingFormatOut:
    example = format_number(fmt.pattern, 1, SC="MSJ", FY="2026-27", TYPE=fmt.doc_type.upper()[:3])
    return NumberingFormatOut(
        doc_type=NumberingFormat.DocType(fmt.doc_type), pattern=fmt.pattern, example=example
    )


@router.get("/numbering-formats", response=list[NumberingFormatOut])
def list_numbering(request: HttpRequest):
    require(request, "settings", "view")
    return [_example(f) for f in NumberingFormat.objects.order_by("doc_type")]


@router.put("/numbering-formats/{doc_type}", response=NumberingFormatOut)
def set_numbering(
    request: HttpRequest, doc_type: NumberingFormat.DocType, payload: NumberingFormatIn
):
    require(request, "settings", "edit")
    fmt = services.set_numbering_pattern(doc_type, payload.pattern, user=request.user)
    return _example(fmt)
