"""HTTP API for M4 families, members, member search, consent and data requests."""

import json
from typing import Literal
from uuid import UUID

from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Query, Router, Status
from ninja.pagination import paginate

from core import audit
from core.csvexport import export_response
from core.errors import NotFound
from core.models import AuditEvent
from core.pagination import PagePagination
from core.pdf import pdf_response, render_pdf
from core.permissions import require, require_any
from modules.identity.access import has_field_group
from modules.organisation.services import get_profile

from . import services
from .models import DataRequest, Family, Member, MemberConsent
from .schemas import (
    ChangeHeadIn,
    ConsentIn,
    ConsentOut,
    DataRequestIn,
    DataRequestOut,
    DecisionIn,
    DuplicateMatch,
    FamilyFilters,
    FamilyIn,
    FamilyListItem,
    FamilyOut,
    FamilyUpdate,
    HistoryRow,
    MemberFilters,
    MemberIn,
    MemberOut,
    MemberRow,
    MemberUpdate,
    WithdrawIn,
)

router = Router(tags=["families"])

READ_FAMILIES = (("families", "view"), ("member_search", "view"))


def _contact(request) -> bool:
    return has_field_group(request.user, "member_contact")


# ---------------------------------------------------------------- families


def _family_qs(filters: FamilyFilters):
    qs = services.family_list_qs(filters.include_deleted)
    if filters.q:
        q = filters.q.strip()
        qs = qs.filter(
            Q(family_no__iexact=q) | Q(house_name__icontains=q) | Q(members__name__icontains=q)
        ).distinct()
    if filters.area_id:
        qs = qs.filter(area__public_id=filters.area_id)
    if filters.ward_no:
        qs = qs.filter(ward_no=filters.ward_no)
    if filters.status:
        qs = qs.filter(status=filters.status)
    return qs.order_by("family_no")


class _FamilyPage(PagePagination):
    """Pages over families, then fills in head names in one query for the page."""

    def paginate_queryset(self, queryset, pagination, request=None, **params):
        out = super().paginate_queryset(queryset, pagination, request=request, **params)
        out["items"] = services.family_rows(out["items"], contact=_contact(request))
        return out


@router.get("/families", response=list[FamilyListItem])
@paginate(_FamilyPage)
def list_families(request: HttpRequest, filters: Query[FamilyFilters]):
    require(request, "families", "view")
    return _family_qs(filters)


FAMILY_COLUMNS = [
    ("family_no", "Family no"),
    ("house_name", "House name"),
    ("house_no", "House no"),
    ("area", "Area"),
    ("ward_no", "Ward"),
    ("head", "Head"),
    ("members", "Members"),
    ("phone", "Phone"),
    ("status", "Status"),
]


def _export_families(request: HttpRequest, filters: FamilyFilters, fmt: str, columns: str | None):
    require(request, "families", "export")
    contact = _contact(request)
    families = list(_family_qs(filters)[:50_000])
    rows = services.family_rows(families, contact=contact)
    audit.record("export", table="families", note=f"{len(rows)} rows, {fmt}")
    return export_response(
        fmt,
        f"families-{timezone.localdate():%Y%m%d}",
        FAMILY_COLUMNS,
        (
            [
                r["family_no"],
                r["house_name"],
                r["house_no"],
                r["area"].name,
                r["ward_no"] or "",
                r["head_name"] or "",
                r["member_count"],
                r["phone"],
                r["status"],
            ]
            for r in rows
        ),
        wanted=columns,
        title="Families",
    )


@router.get("/families/export.csv")
def export_families(
    request: HttpRequest, filters: Query[FamilyFilters], columns: str | None = None
):
    return _export_families(request, filters, "csv", columns)


@router.get("/families/export.xlsx")
def export_families_xlsx(
    request: HttpRequest, filters: Query[FamilyFilters], columns: str | None = None
):
    return _export_families(request, filters, "xlsx", columns)


@router.get("/families/check-duplicates", response=list[DuplicateMatch])
def check_duplicates(
    request: HttpRequest, phone: str = "", head_name: str = "", house_name: str = ""
):
    """Lets the form warn while typing; the create call checks again."""
    require(request, "families", "add")
    from core.validators import clean_mobile

    try:
        phone = clean_mobile(phone[:20])
    except ValueError:
        phone = ""
    return services.find_duplicates(
        phone=phone, head_name=head_name.strip()[:120], house_name=house_name.strip()[:120]
    )


@router.post("/families", response={201: FamilyOut})
def create_family(request: HttpRequest, payload: FamilyIn):
    require(request, "families", "add")
    family = services.create_family(payload.dict(), user=request.user)
    return Status(201, services.family_detail(family, contact=_contact(request)))


@router.get("/families/{public_id}", response=FamilyOut)
def get_family(request: HttpRequest, public_id: UUID, include_deleted_members: bool = False):
    require_any(request, *READ_FAMILIES)
    family = services.get_family(public_id, include_deleted=True)
    return services.family_detail(
        family, contact=_contact(request), include_deleted_members=include_deleted_members
    )


@router.patch("/families/{public_id}", response=FamilyOut)
def update_family(request: HttpRequest, public_id: UUID, payload: FamilyUpdate):
    require(request, "families", "edit")
    family = services.get_family(public_id)
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    services.update_family(family, data, user=request.user, expected_version=payload.version)
    return services.family_detail(family, contact=_contact(request))


@router.delete("/families/{public_id}", response={204: None})
def delete_family(request: HttpRequest, public_id: UUID):
    require(request, "families", "delete")
    services.delete_family(services.get_family(public_id), user=request.user)
    return Status(204, None)


@router.post("/families/{public_id}/restore", response=FamilyOut)
def restore_family(request: HttpRequest, public_id: UUID):
    require(request, "families", "delete")
    family = services.restore_family(
        services.get_family(public_id, include_deleted=True), user=request.user
    )
    return services.family_detail(family, contact=_contact(request))


@router.post("/families/{public_id}/change-head", response=FamilyOut)
def change_head(request: HttpRequest, public_id: UUID, payload: ChangeHeadIn):
    require(request, "families", "edit")
    family = services.change_head(services.get_family(public_id), payload.dict(), user=request.user)
    return services.family_detail(family, contact=_contact(request))


@router.get("/families/{public_id}/history", response=list[HistoryRow])
def family_history(request: HttpRequest, public_id: UUID):
    require(request, "families", "view")
    family = services.get_family(public_id, include_deleted=True)
    ids = [str(family.public_id)]
    ids += [
        str(m) for m in Member.all_objects.filter(family=family).values_list("public_id", flat=True)
    ]
    ids += [
        str(c)
        for c in MemberConsent.objects.filter(family=family).values_list("public_id", flat=True)
    ]
    events = (
        AuditEvent.objects.filter(
            table__in=["families", "members", "member_consents"], record_id__in=ids
        )
        .select_related("actor")
        .order_by("-at")[:200]
    )
    return [
        {
            "at": e.at,
            "actor": e.actor.get_username() if e.actor else None,
            "action": e.action,
            "table": e.table,
            "record_id": e.record_id,
            "changes": e.new_values,
        }
        for e in events
    ]


# ---------------------------------------------------------------- members


@router.post("/families/{public_id}/members", response={201: MemberOut})
def add_member(request: HttpRequest, public_id: UUID, payload: MemberIn):
    require(request, "families", "edit")
    member = services.add_member(services.get_family(public_id), payload.dict(), user=request.user)
    member = services.get_member(member.public_id)
    return Status(201, services.member_dict(member, contact=_contact(request)))


def _member_qs(filters: MemberFilters):
    qs = Member.objects.filter(family__is_deleted=False).select_related(
        "family__area", "education_spec"
    )
    if filters.q:
        q = filters.q.strip()
        digits = "".join(ch for ch in q if ch.isdigit())
        cond = (
            Q(name__icontains=q)
            | Q(family__family_no__iexact=q)
            | Q(family__house_name__icontains=q)
            | Q(family__area__name__icontains=q)
        )
        if len(digits) >= 4:
            cond |= Q(phone__endswith=digits[-10:]) | Q(family__phone__endswith=digits[-10:])
        qs = qs.filter(cond)
    if filters.area_id:
        qs = qs.filter(family__area__public_id=filters.area_id)
    if filters.ward_no:
        qs = qs.filter(family__ward_no=filters.ward_no)
    if filters.status:
        qs = qs.filter(status=filters.status)
    if filters.gender:
        qs = qs.filter(gender=filters.gender)
    qs = services.filter_by_age(qs, filters.age_min, filters.age_max)
    if filters.education_level_id:
        qs = qs.filter(education_spec__category__level__public_id=filters.education_level_id)
    return qs.order_by("name", "id")


def _member_row(m: Member, contact: bool) -> dict:
    return {
        "id": m.public_id,
        "name": m.name,
        "relation": m.relation,
        "gender": m.gender,
        "age": services.age_on(m.dob),
        "phone": m.phone if contact else services.mask_phone(m.phone),
        "status": m.status,
        "is_head": m.is_head,
        "family_id": m.family.public_id,
        "family_no": m.family.family_no,
        "house_name": m.family.house_name,
        "area": m.family.area.name,
        "education": m.education_spec.name if m.education_spec else "",
    }


class _MemberPage(PagePagination):
    def paginate_queryset(self, queryset, pagination, request=None, **params):
        out = super().paginate_queryset(queryset, pagination, request=request, **params)
        contact = _contact(request)
        out["items"] = [_member_row(m, contact) for m in out["items"]]
        return out


@router.get("/members", response=list[MemberRow])
@paginate(_MemberPage)
def list_members(request: HttpRequest, filters: Query[MemberFilters]):
    """Member Search (FR-4.4) and the member list with filters (FR-4.5)."""
    require_any(request, *READ_FAMILIES)
    return _member_qs(filters)


MEMBER_COLUMNS = [
    ("name", "Name"),
    ("relation", "Relation"),
    ("gender", "Gender"),
    ("age", "Age"),
    ("phone", "Phone"),
    ("status", "Status"),
    ("family_no", "Family no"),
    ("house_name", "House name"),
    ("area", "Area"),
    ("education", "Education"),
]


def _export_members(request: HttpRequest, filters: MemberFilters, fmt: str, columns: str | None):
    require_any(request, ("families", "export"), ("member_search", "export"))
    contact = _contact(request)
    members = list(_member_qs(filters)[:100_000])
    audit.record("export", table="members", note=f"{len(members)} rows, {fmt}")
    return export_response(
        fmt,
        f"members-{timezone.localdate():%Y%m%d}",
        MEMBER_COLUMNS,
        (
            [r[key] if r[key] is not None else "" for key, _ in MEMBER_COLUMNS]
            for r in (_member_row(m, contact) for m in members)
        ),
        wanted=columns,
        title="Members",
    )


@router.get("/members/export.csv")
def export_members(request: HttpRequest, filters: Query[MemberFilters], columns: str | None = None):
    return _export_members(request, filters, "csv", columns)


@router.get("/members/export.xlsx")
def export_members_xlsx(
    request: HttpRequest, filters: Query[MemberFilters], columns: str | None = None
):
    return _export_members(request, filters, "xlsx", columns)


@router.patch("/members/{public_id}", response=MemberOut)
def update_member(request: HttpRequest, public_id: UUID, payload: MemberUpdate):
    require(request, "families", "edit")
    member = services.get_member(public_id)
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    services.update_member(member, data, user=request.user, expected_version=payload.version)
    return services.member_dict(services.get_member(public_id), contact=_contact(request))


@router.delete("/members/{public_id}", response={204: None})
def delete_member(request: HttpRequest, public_id: UUID):
    require(request, "families", "delete")
    services.delete_member(services.get_member(public_id), user=request.user)
    return Status(204, None)


@router.post("/members/{public_id}/restore", response=MemberOut)
def restore_member(request: HttpRequest, public_id: UUID):
    require(request, "families", "delete")
    member = services.restore_member(
        services.get_member(public_id, include_deleted=True), user=request.user
    )
    return services.member_dict(member, contact=_contact(request))


# ---------------------------------------------------------------- consent


def _consents(family: Family):
    return (
        MemberConsent.objects.filter(family=family)
        .select_related("given_by")
        .prefetch_related("covers", "guardian_for")
        .order_by("-given_at", "-id")
    )


@router.get("/families/{public_id}/consents", response=list[ConsentOut])
def list_consents(request: HttpRequest, public_id: UUID):
    require(request, "families", "view")
    family = services.get_family(public_id, include_deleted=True)
    return [services.consent_dict(c) for c in _consents(family)]


@router.post("/families/{public_id}/consents", response={201: ConsentOut})
def add_consent(request: HttpRequest, public_id: UUID, payload: ConsentIn):
    require(request, "families", "edit")
    consent = services.add_consent(
        services.get_family(public_id), payload.dict(), user=request.user
    )
    return Status(201, services.consent_dict(consent))


@router.post("/consents/{public_id}/withdraw", response=ConsentOut)
def withdraw_consent(request: HttpRequest, public_id: UUID, payload: WithdrawIn):
    require(request, "families", "edit")
    consent = MemberConsent.objects.filter(public_id=public_id).first()
    if consent is None:
        raise NotFound()
    consent = services.withdraw_consent(consent, payload.note.strip(), user=request.user)
    return services.consent_dict(consent)


# ---------------------------------------------------------------- data requests


def _request_dict(r: DataRequest) -> dict:
    return {
        "public_id": r.public_id,
        "member_id": r.member.public_id,
        "member_name": r.member.name,
        "family_no": r.member.family.family_no,
        "kind": r.kind,
        "status": r.status,
        "reason": r.reason,
        "requested_by": r.created_by.get_username() if r.created_by else "",
        "requested_at": r.created_at,
        "decided_by": r.decided_by.get_username() if r.decided_by else None,
        "decided_at": r.decided_at,
        "decision_note": r.decision_note,
    }


def _get_request(public_id) -> DataRequest:
    r = (
        DataRequest.objects.select_related("member__family", "created_by", "decided_by")
        .filter(public_id=public_id)
        .first()
    )
    if r is None:
        raise NotFound()
    return r


class _RequestPage(PagePagination):
    def paginate_queryset(self, queryset, pagination, request=None, **params):
        out = super().paginate_queryset(queryset, pagination, request=request, **params)
        out["items"] = [_request_dict(r) for r in out["items"]]
        return out


@router.get("/data-requests", response=list[DataRequestOut])
@paginate(_RequestPage)
def list_data_requests(request: HttpRequest, status: DataRequest.Status | None = None):
    require(request, "data_requests", "view")
    qs = DataRequest.objects.select_related("member__family", "created_by", "decided_by")
    if status:
        qs = qs.filter(status=status)
    return qs.order_by("-created_at", "-id")


@router.post("/data-requests", response={201: DataRequestOut})
def create_data_request(request: HttpRequest, payload: DataRequestIn):
    require(request, "data_requests", "add")
    req = services.create_data_request(payload.dict(), user=request.user)
    return Status(201, _request_dict(_get_request(req.public_id)))


@router.post("/data-requests/{public_id}/approve", response=DataRequestOut)
def approve_data_request(request: HttpRequest, public_id: UUID, payload: DecisionIn):
    require(request, "data_requests", "approve")
    services.decide_data_request(
        _get_request(public_id), approve=True, note=payload.note.strip(), user=request.user
    )
    return _request_dict(_get_request(public_id))


@router.post("/data-requests/{public_id}/reject", response=DataRequestOut)
def reject_data_request(request: HttpRequest, public_id: UUID, payload: DecisionIn):
    require(request, "data_requests", "approve")
    services.decide_data_request(
        _get_request(public_id), approve=False, note=payload.note.strip(), user=request.user
    )
    return _request_dict(_get_request(public_id))


@router.get("/data-requests/{public_id}/export")
def download_export(request: HttpRequest, public_id: UUID, format: Literal["json", "pdf"] = "json"):
    """The member's data as JSON or a readable PDF (FR-4.7), once an export request is approved."""
    require(request, "data_requests", "view")
    req = _get_request(public_id)
    if req.kind != DataRequest.Kind.EXPORT or req.status != DataRequest.Status.DONE:
        raise NotFound()
    member = Member.all_objects.select_related(*services.MEMBER_RELATED, "family__area").get(
        pk=req.member_id
    )
    audit.record(
        "export",
        table="data_requests",
        record_id=req.public_id,
        note=f"bundle downloaded ({format})",
    )
    bundle = services.export_bundle(member)
    if format == "pdf":
        now = timezone.localtime()
        data = render_pdf(
            "pdf/member_bundle.html",
            {
                "b": bundle,
                "member_rows": _labelled(bundle["member"]),
                "family_rows": _labelled(bundle["family"]),
                "generated": f"{now:%d-%m-%Y %H:%M}",
                "mahal": get_profile(),
                "printed_note": f"Printed {now:%d-%m-%Y %H:%M} by {request.user.get_username()}",
            },
        )
        return pdf_response(f"member-data-{req.public_id}.pdf", data, inline=False)
    body = json.dumps(bundle, ensure_ascii=False, indent=2, default=str)
    resp = HttpResponse(body, content_type="application/json; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="member-data-{req.public_id}.json"'
    resp["Cache-Control"] = "no-store"
    return resp


def _labelled(d: dict) -> list[tuple[str, str]]:
    """Readable labels for the PDF: family_no -> Family no. Nested values are flattened."""
    out = []
    for key, value in d.items():
        if key in ("id", "family_id"):
            continue
        if isinstance(value, dict):
            value = ", ".join(str(v) for v in value.values() if v not in (None, ""))
        elif isinstance(value, list | tuple):
            value = ", ".join(str(v) for v in value)
        elif isinstance(value, bool):
            value = "Yes" if value else "No"
        out.append((key.replace("_", " ").capitalize(), "" if value is None else str(value)))
    return out
