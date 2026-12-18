"""HTTP API for M7: account heads, income and expense vouchers, attachments, opening balances."""

from uuid import UUID

from django.db.models import Q
from django.http import HttpRequest
from django.utils import timezone
from ninja import File, Query, Router, Status
from ninja.files import UploadedFile
from ninja.pagination import paginate

from core import files
from core.errors import NotFound
from core.money import format_inr, rupees_in_words
from core.pagination import PagePagination
from core.pdf import pdf_response, render_pdf
from core.permissions import require, require_any
from core.scoping import get_scope
from modules.masters.models import BankAccount
from modules.organisation.models import SubCommittee
from modules.organisation.services import get_profile

from . import services
from .models import AccountHead, Kind, LedgerAccount, Voucher
from .schemas import (
    CancelIn,
    CashOpeningIn,
    FileOut,
    HeadFilters,
    HeadIn,
    HeadOut,
    HeadUpdate,
    OpeningRow,
    VoucherFilters,
    VoucherIn,
    VoucherOut,
    VoucherUpdate,
)

router = Router(tags=["accounts"])

# Voucher forms need the head list; reports need it too.
HEAD_READERS = (
    ("account_heads", "view"),
    ("income", "add"),
    ("expense", "add"),
    ("reports", "view"),
)


# ---------------------------------------------------------------- account heads


@router.get("/account-heads", response=list[HeadOut])
def list_heads(request: HttpRequest, filters: Query[HeadFilters]):
    """The whole visible tree as a flat list ordered by code; the client nests it by parent_id."""
    require_any(request, *HEAD_READERS)
    qs = services.visible_heads(filters.include_deleted).select_related("parent", "sub_committee")
    if filters.kind:
        qs = qs.filter(kind=filters.kind)
    if filters.sub_committee_id:
        qs = qs.filter(
            Q(sub_committee__isnull=True) | Q(sub_committee__public_id=filters.sub_committee_id)
        )
    if filters.postable:
        qs = qs.filter(is_active=True).exclude(children__is_deleted=False)
    return list(qs.order_by("code").distinct())


@router.post("/account-heads", response={201: HeadOut})
def create_head(request: HttpRequest, payload: HeadIn):
    require(request, "account_heads", "add")
    return Status(201, services.create_head(payload.dict(), user=request.user))


def _head(public_id, include_deleted: bool = False) -> AccountHead:
    head = (
        services.visible_heads(include_deleted)
        .select_related("parent", "sub_committee")
        .filter(public_id=public_id)
        .first()
    )
    if head is None:
        raise NotFound()
    return head


@router.get("/account-heads/{public_id}", response=HeadOut)
def get_head(request: HttpRequest, public_id: UUID):
    require_any(request, *HEAD_READERS)
    return _head(public_id, include_deleted=True)


@router.patch("/account-heads/{public_id}", response=HeadOut)
def update_head(request: HttpRequest, public_id: UUID, payload: HeadUpdate):
    require(request, "account_heads", "edit")
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    data = {k: v for k, v in data.items() if v is not None or k == "name_ml"}
    if data.get("name_ml") is None:
        data.pop("name_ml", None)
    return services.update_head(
        _head(public_id), data, user=request.user, expected_version=payload.version
    )


@router.delete("/account-heads/{public_id}", response={204: None})
def delete_head(request: HttpRequest, public_id: UUID):
    require(request, "account_heads", "delete")
    services.delete_head(_head(public_id), user=request.user)
    return Status(204, None)


@router.post("/account-heads/{public_id}/restore", response=HeadOut)
def restore_head(request: HttpRequest, public_id: UUID):
    require(request, "account_heads", "delete")
    return services.restore_head(_head(public_id, include_deleted=True), user=request.user)


# ---------------------------------------------------------------- vouchers


def _menu(kind: str) -> str:
    return "income" if kind == Kind.INCOME else "expense"


def _voucher_qs(kind: str, filters: VoucherFilters):
    qs = (
        Voucher.scoped.for_scope()
        .filter(voucher_type=kind)
        .select_related("sub_committee", "financial_year", "head", "bank_account", "created_by")
        .prefetch_related("attachments")
    )
    if filters.sub_committee_id:
        qs = qs.filter(sub_committee__public_id=filters.sub_committee_id)
    if filters.date_from:
        qs = qs.filter(voucher_date__gte=filters.date_from)
    if filters.date_to:
        qs = qs.filter(voucher_date__lte=filters.date_to)
    if filters.head_id:
        qs = qs.filter(
            Q(head__public_id=filters.head_id) | Q(head__parent__public_id=filters.head_id)
        )
    if filters.status:
        qs = qs.filter(status=filters.status)
    if filters.mode:
        qs = qs.filter(mode=filters.mode)
    if filters.q:
        q = filters.q.strip()
        qs = qs.filter(
            Q(voucher_no__icontains=q)
            | Q(party_name__icontains=q)
            | Q(narration__icontains=q)
            | Q(reference_no__icontains=q)
        )
    return qs.order_by("-voucher_date", "-id")


@router.get("/vouchers", response=list[VoucherOut])
@paginate(PagePagination)
def list_vouchers(request: HttpRequest, type: Kind, filters: Query[VoucherFilters]):
    require(request, _menu(type), "view")
    return _voucher_qs(type, filters)


@router.post("/vouchers", response={201: VoucherOut})
def create_voucher(request: HttpRequest, type: Kind, payload: VoucherIn):
    require(request, _menu(type), "add")
    v = services.create_voucher(type, payload.dict(), user=request.user)
    return Status(201, services.get_voucher(v.public_id))


def _load(request, public_id, action: str) -> Voucher:
    require_any(request, ("income", "view"), ("expense", "view"))
    v = services.get_voucher(public_id)
    require(request, _menu(v.voucher_type), action)
    return v


@router.get("/vouchers/{public_id}", response=VoucherOut)
def get_voucher(request: HttpRequest, public_id: UUID):
    return _load(request, public_id, "view")


@router.patch("/vouchers/{public_id}", response=VoucherOut)
def update_voucher(request: HttpRequest, public_id: UUID, payload: VoucherUpdate):
    v = _load(request, public_id, "edit")
    data = payload.dict(exclude={"version"}, exclude_unset=True)
    for key in ("voucher_date", "head_id", "amount", "mode"):
        if key in data and data[key] is None:
            data.pop(key)
    services.update_voucher(v, data, user=request.user, expected_version=payload.version)
    return services.get_voucher(public_id)


@router.post("/vouchers/{public_id}/cancel", response=VoucherOut)
def cancel_voucher(request: HttpRequest, public_id: UUID, payload: CancelIn):
    # Cancelling needs the "approve" right (Treasurer, Mahal Admin), not just "edit".
    v = _load(request, public_id, "approve")
    services.cancel_voucher(v, payload.reason.strip(), user=request.user)
    return services.get_voucher(public_id)


@router.get("/vouchers/{public_id}/pdf")
def voucher_pdf(request: HttpRequest, public_id: UUID):
    v = _load(request, public_id, "view")
    now = timezone.localtime()
    data = render_pdf(
        "pdf/voucher.html",
        {
            "v": v,
            "mahal": get_profile(),
            "amount": format_inr(v.amount),
            "words": rupees_in_words(v.amount),
            "printed_note": f"Printed {now:%d-%m-%Y %H:%M} by {request.user.get_username()}",
        },
    )
    return pdf_response(f"{v.voucher_no.replace('/', '-')}.pdf", data)


@router.post("/vouchers/{public_id}/files", response={201: FileOut})
def upload_voucher_file(request: HttpRequest, public_id: UUID, file: File[UploadedFile]):
    v = _load(request, public_id, "edit")
    return Status(201, services.attach_file(v, file, user=request.user))


@router.get("/vouchers/{public_id}/files/{file_id}")
def download_voucher_file(request: HttpRequest, public_id: UUID, file_id: UUID):
    v = _load(request, public_id, "view")
    stored = v.attachments.filter(public_id=file_id, is_deleted=False).first()
    if stored is None:
        raise NotFound()
    return files.serve(stored)


# ---------------------------------------------------------------- opening balances


@router.get("/accounts/openings", response=list[OpeningRow])
def list_openings(request: HttpRequest):
    require_any(request, ("account_heads", "view"), ("reports", "view"))
    scope = get_scope()
    scs = SubCommittee.objects.filter(is_deleted=False).order_by("name")
    if not scope.all:
        scs = scs.filter(pk__in=scope.ids)
    rows = []
    cash = {
        la.sub_committee_id: la
        for la in LedgerAccount.scoped.for_scope()
        .filter(type="cash")
        .select_related("opening_entry")
        .prefetch_related("opening_entry__lines")
    }
    for sc in scs:
        la = cash.get(sc.pk)
        amount, on = services.opening_of(la) if la else (0, None)
        rows.append(
            {
                "sub_committee": sc,
                "kind": "cash",
                "label": "Cash",
                "amount": amount,
                "opening_date": on,
            }
        )
    banks = BankAccount.objects.filter(sub_committee__in=scs).select_related("sub_committee")
    for acc in banks.order_by("sub_committee__name", "bank_name"):
        rows.append(
            {
                "sub_committee": acc.sub_committee,
                "kind": "bank",
                "label": f"{acc.bank_name} {acc.masked_number}",
                "amount": acc.opening_balance,
                "opening_date": acc.opening_date,
            }
        )
    return rows


@router.put("/accounts/openings/cash", response=OpeningRow)
def set_cash_opening(request: HttpRequest, payload: CashOpeningIn):
    require(request, "account_heads", "edit")
    sc = services.scoped_subcommittee(payload.sub_committee_id)
    la = services.set_cash_opening(sc, payload.amount, payload.opening_date, user=request.user)
    amount, on = services.opening_of(la)
    return {
        "sub_committee": sc,
        "kind": "cash",
        "label": "Cash",
        "amount": amount,
        "opening_date": on,
    }
