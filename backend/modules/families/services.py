"""Business rules for families, members, consent and data requests (FR-4.x, BR-8, BR-9)."""

from datetime import date
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.utils import timezone

from core import audit
from core.errors import Conflict, NotFound, ValidationFailed
from modules.masters.models import Area, EducationSpec
from modules.organisation.services import next_document_number

from .models import DataRequest, Family, Member, MemberConsent

# Personal values never go into the append-only audit trail, so erasing a member (FR-4.7)
# really removes them. The audit keeps which fields changed, who changed them and when.
PERSONAL = {"name", "phone", "email", "dob", "landline", "address", "migrated_to", "occupation"}


def _audit_values(values: dict[str, Any]) -> dict[str, Any]:
    return {k: ("(changed)" if k in PERSONAL else v) for k, v in values.items()}


def _record(action: str, obj, old: dict | None = None, new: dict | None = None, note: str = ""):
    audit.record(
        action,
        table=obj._meta.db_table,
        record_id=obj.public_id,
        old=_audit_values(old) if old else None,
        new=_audit_values(new) if new else None,
        note=note,
    )


# ---------------------------------------------------------------- display helpers


def age_on(dob: date | None, today: date | None = None) -> int | None:
    if dob is None:
        return None
    today = today or timezone.localdate()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def mask_phone(value: str) -> str:
    return f"XXXXXX{value[-4:]}" if value else ""


def mask_email(value: str) -> str:
    if not value or "@" not in value:
        return ""
    local, domain = value.split("@", 1)
    return f"{local[:1]}***@{domain}"


def education_ref(spec: EducationSpec | None) -> dict | None:
    if spec is None:
        return None
    cat = spec.category
    return {
        "spec_id": spec.public_id,
        "spec": spec.name,
        "category_id": cat.public_id,
        "category": cat.name,
        "level_id": cat.level.public_id,
        "level": cat.level.name,
    }


def member_dict(m: Member, *, contact: bool) -> dict:
    return {
        "public_id": m.public_id,
        "family_id": m.family.public_id,
        "name": m.name,
        "relation": m.relation,
        "gender": m.gender,
        "dob": m.dob,
        "age": age_on(m.dob),
        "marital_status": m.marital_status,
        "phone": m.phone if contact else mask_phone(m.phone),
        "email": m.email if contact else mask_email(m.email),
        "education": education_ref(m.education_spec),
        "occupation": m.occupation,
        "blood_group": m.blood_group,
        "status": m.status,
        "status_date": m.status_date,
        "migrated_to": m.migrated_to,
        "is_head": m.is_head,
        "is_anonymised": m.is_anonymised,
        "is_deleted": m.is_deleted,
        "version": m.version,
    }


MEMBER_RELATED = ("family", "education_spec__category__level")


def family_list_qs(include_deleted: bool = False):
    qs = Family.all_objects if include_deleted else Family.objects
    return qs.select_related("area").annotate(
        member_count=Count("members", filter=Q(members__is_deleted=False, members__status="active"))
    )


def _head_names(families) -> dict[int, str]:
    ids = [f.pk for f in families]
    return dict(
        Member.objects.filter(family_id__in=ids, is_head=True).values_list("family_id", "name")
    )


def family_rows(families, *, contact: bool) -> list[dict]:
    families = list(families)
    heads = _head_names(families)
    return [
        {
            "public_id": f.public_id,
            "family_no": f.family_no,
            "house_name": f.house_name,
            "house_no": f.house_no,
            "area": f.area,
            "ward_no": f.ward_no,
            "head_name": heads.get(f.pk),
            "member_count": getattr(f, "member_count", 0),
            "phone": f.phone if contact else mask_phone(f.phone),
            "status": f.status,
            "is_deleted": f.is_deleted,
        }
        for f in families
    ]


def family_detail(f: Family, *, contact: bool, include_deleted_members: bool = False) -> dict:
    members = (Member.all_objects if include_deleted_members else Member.objects).filter(family=f)
    members = members.select_related(*MEMBER_RELATED).order_by("-is_head", "dob", "name")
    row = family_rows([family_list_qs(True).get(pk=f.pk)], contact=contact)[0]
    return {
        **row,
        "address": f.address,
        "pin_code": f.pin_code,
        "landline": f.landline if contact else mask_phone(f.landline),
        "notes": f.notes,
        "version": f.version,
        "created_at": f.created_at,
        "members": [member_dict(m, contact=contact) for m in members],
    }


# ---------------------------------------------------------------- lookups


def get_family(public_id, *, include_deleted: bool = False, lock: bool = False) -> Family:
    qs = (Family.all_objects if include_deleted else Family.objects).all()
    if lock:
        qs = qs.select_for_update()
    f = qs.filter(public_id=public_id).first()
    if f is None:
        raise NotFound()
    return f


def get_member(public_id, *, include_deleted: bool = False) -> Member:
    qs = (Member.all_objects if include_deleted else Member.objects).select_related(*MEMBER_RELATED)
    m = qs.filter(public_id=public_id).first()
    if m is None:
        raise NotFound()
    return m


def _area(public_id) -> Area:
    area = Area.objects.filter(public_id=public_id, is_active=True).first()
    if area is None:
        raise ValidationFailed(fields={"area_id": ["Choose an active area."]})
    return area


def _spec(public_id) -> EducationSpec | None:
    if public_id is None:
        return None
    spec = EducationSpec.objects.filter(public_id=public_id, is_active=True).first()
    if spec is None:
        raise ValidationFailed(fields={"education_spec_id": ["Choose an active subject."]})
    return spec


def _new_member_values(data: dict) -> dict:
    """For a new member, unset fields take the model defaults."""
    return _member_values({k: v for k, v in data.items() if v is not None})


def _member_values(data: dict) -> dict:
    data = dict(data)
    if "education_spec_id" in data:
        data["education_spec"] = _spec(data.pop("education_spec_id"))
    for key in ("phone", "email", "occupation", "blood_group"):
        if key in data and data[key] is None:
            data[key] = ""
    return data


# ---------------------------------------------------------------- duplicates (FR-4.6)


def find_duplicates(*, phone: str, head_name: str, house_name: str, exclude_id=None) -> list[dict]:
    matches: dict[int, tuple[Family, str]] = {}
    if phone:
        fam_ids = set(Family.objects.filter(phone=phone).values_list("pk", flat=True))
        fam_ids |= set(Member.objects.filter(phone=phone).values_list("family_id", flat=True))
        for f in Family.objects.filter(pk__in=fam_ids):
            matches[f.pk] = (f, "Same phone number")
    if head_name and house_name:
        same = Family.objects.annotate(h=Lower("house_name")).filter(
            h=house_name.lower(),
            members__is_head=True,
            members__is_deleted=False,
            members__name__iexact=head_name,
        )
        for f in same:
            matches.setdefault(f.pk, (f, "Same head name and house name"))
    if exclude_id:
        matches.pop(exclude_id, None)
    heads = _head_names([f for f, _ in matches.values()])
    return [
        {
            "id": f.public_id,
            "family_no": f.family_no,
            "house_name": f.house_name,
            "head_name": heads.get(f.pk),
            "reason": reason,
        }
        for f, reason in matches.values()
    ]


class PossibleDuplicate(Conflict):
    def __init__(self, matches: list[dict]) -> None:
        listing = "; ".join(f"{m['family_no']} {m['house_name']} ({m['reason']})" for m in matches)
        super().__init__(
            f"This may already be registered: {listing}. Open it, or save anyway.",
            code="possible_duplicate",
        )
        self.matches = matches


# ---------------------------------------------------------------- families


FAMILY_FIELDS = [
    "house_name",
    "house_no",
    "area_id",
    "ward_no",
    "address",
    "pin_code",
    "phone",
    "landline",
    "notes",
    "status",
]


@transaction.atomic
def create_family(data: dict, *, user) -> Family:
    head = data.pop("head")
    confirm = data.pop("confirm_duplicate", False)
    if not confirm:
        matches = find_duplicates(
            phone=data.get("phone") or head.get("phone") or "",
            head_name=head["name"],
            house_name=data["house_name"],
        )
        if matches:
            raise PossibleDuplicate(matches)
    data["area"] = _area(data.pop("area_id"))
    for key in ("house_no", "address", "pin_code", "phone", "landline", "notes"):
        if data.get(key) is None:
            data[key] = ""
    family = Family.objects.create(
        **data,
        family_no=next_document_number("family", sub_committee=None, fy=None),
        created_by=user,
        updated_by=user,
    )
    head_values = _new_member_values(head)
    member = Member.objects.create(
        family=family,
        relation=Member.Relation.HEAD,
        is_head=True,
        created_by=user,
        updated_by=user,
        **head_values,
    )
    _record("create", family, new=audit.snapshot(family, FAMILY_FIELDS))
    _record("create", member, new={"family": family.family_no, "relation": "head"})
    return family


@transaction.atomic
def update_family(family: Family, data: dict, *, user, expected_version: int) -> Family:
    if "area_id" in data:
        if data["area_id"] is None:
            raise ValidationFailed(fields={"area_id": ["Choose an area."]})
        data["area"] = _area(data.pop("area_id"))
    if "house_name" in data and data["house_name"] is None:
        raise ValidationFailed(fields={"house_name": ["This field is required."]})
    for key in ("house_no", "address", "pin_code", "phone", "landline", "notes"):
        if key in data and data[key] is None:
            data[key] = ""
    if data.get("status") is None:
        data.pop("status", None)
    old = audit.snapshot(family, FAMILY_FIELDS)
    for key, value in data.items():
        setattr(family, key, value)
    family.updated_by = user
    fields = [("area_id" if k == "area" else k) for k in data]
    family.save_versioned(expected_version, [*fields, "updated_by_id"])
    old_d, new_d = audit.diff(old, audit.snapshot(family, FAMILY_FIELDS))
    if new_d:
        _record("update", family, old_d, new_d)
    return family


@transaction.atomic
def delete_family(family: Family, *, user) -> None:
    """Soft-deletes a family entered by mistake, with its members. Use status 'dissolved' or
    'migrated' for a real family that left; that keeps it in reports."""
    if DataRequest.objects.filter(member__family=family, status="pending").exists():
        raise Conflict("Finish the open data requests for this family first.", code="in_use")
    now = timezone.now()
    Member.objects.filter(family=family).update(
        is_deleted=True, deleted_at=now, updated_by=user, updated_at=now
    )
    family.is_deleted = True
    family.deleted_at = now
    family.updated_by = user
    family.save(update_fields=["is_deleted", "deleted_at", "updated_by", "updated_at"])
    _record("delete", family, note="with its members")


@transaction.atomic
def restore_family(family: Family, *, user) -> Family:
    if not family.is_deleted:
        return family
    # Bring back the members deleted together with the family (same timestamp), not the ones
    # deleted one by one before.
    Member.all_objects.filter(family=family, is_deleted=True, deleted_at=family.deleted_at).update(
        is_deleted=False, deleted_at=None, updated_by=user, updated_at=timezone.now()
    )
    family.restore(user)
    _record("restore", family)
    return family


# ---------------------------------------------------------------- members


@transaction.atomic
def add_member(family: Family, data: dict, *, user) -> Member:
    if family.is_deleted:
        raise NotFound()
    member = Member.objects.create(
        family=family, created_by=user, updated_by=user, **_new_member_values(data)
    )
    _record("create", member, new={"family": family.family_no, "relation": member.relation})
    return member


MEMBER_FIELDS = [
    "name",
    "relation",
    "gender",
    "dob",
    "marital_status",
    "phone",
    "email",
    "education_spec_id",
    "occupation",
    "blood_group",
    "status",
    "status_date",
    "migrated_to",
]


@transaction.atomic
def update_member(member: Member, data: dict, *, user, expected_version: int) -> Member:
    if member.is_anonymised:
        raise Conflict("This member's data was erased and cannot be edited.", code="erased")
    data = _member_values(data)
    if data.get("relation") == Member.Relation.HEAD and not member.is_head:
        raise ValidationFailed(fields={"relation": ["Use 'Change head' instead."]})
    if member.is_head and "relation" in data and data["relation"] != Member.Relation.HEAD:
        raise ValidationFailed(fields={"relation": ["Use 'Change head' instead."]})
    for key in ("name", "gender", "marital_status", "status", "relation"):
        if key in data and data[key] is None:
            data.pop(key)
    if data.get("migrated_to") is None and "migrated_to" in data:
        data["migrated_to"] = ""
    new_status = data.get("status", member.status)
    if member.is_head and new_status != Member.Status.ACTIVE:
        raise ValidationFailed(
            fields={"status": ["Make another member head of family first (BR-8)."]}
        )
    if new_status == Member.Status.ACTIVE:
        data["status_date"] = None
        data["migrated_to"] = ""
    elif not data.get("status_date", member.status_date):
        raise ValidationFailed(fields={"status_date": ["Give the date."]})
    if member.dob and data.get("status_date") and data["status_date"] < member.dob:
        raise ValidationFailed(fields={"status_date": ["Cannot be before the date of birth."]})
    old = audit.snapshot(member, MEMBER_FIELDS)
    for key, value in data.items():
        setattr(member, key, value)
    member.updated_by = user
    fields = [("education_spec_id" if k == "education_spec" else k) for k in data]
    member.save_versioned(expected_version, [*fields, "updated_by_id"])
    old_d, new_d = audit.diff(old, audit.snapshot(member, MEMBER_FIELDS))
    if new_d:
        _record("update", member, old_d, new_d)
    return member


@transaction.atomic
def delete_member(member: Member, *, user) -> None:
    if member.is_head:
        raise Conflict(
            "The head of family cannot be deleted. Make another member head first.",
            code="is_head",
        )
    if DataRequest.objects.filter(member=member, status="pending").exists():
        raise Conflict("Finish the open data request for this member first.", code="in_use")
    member.soft_delete(user)
    _record("delete", member)


@transaction.atomic
def restore_member(member: Member, *, user) -> Member:
    if member.family.is_deleted:
        raise Conflict("Restore the family first.", code="family_deleted")
    if member.is_deleted:
        member.restore(user)
        _record("restore", member)
    return member


@transaction.atomic
def change_head(family: Family, data: dict, *, user) -> Family:
    """FR-4.3: one action that moves the head role and updates relations."""
    family = get_family(family.public_id, lock=True)
    new_head = Member.objects.filter(family=family, public_id=data["member_id"]).first()
    if new_head is None:
        raise ValidationFailed(fields={"member_id": ["Choose a member of this family."]})
    if new_head.is_head:
        return family
    if new_head.status != Member.Status.ACTIVE:
        raise ValidationFailed(
            fields={"member_id": ["A deceased or migrated member cannot be head (BR-8)."]}
        )
    old_head = Member.objects.filter(family=family, is_head=True).first()
    by_id = {m.public_id: m for m in Member.objects.filter(family=family)}
    for mid in data.get("relations", {}):
        if mid not in by_id:
            raise ValidationFailed(fields={"relations": ["Includes someone not in this family."]})
    now = timezone.now()
    if old_head is not None:
        Member.objects.filter(pk=old_head.pk).update(
            is_head=False,
            relation=data["old_head_relation"],
            updated_by=user,
            updated_at=now,
            version=old_head.version + 1,
        )
    Member.objects.filter(pk=new_head.pk).update(
        is_head=True,
        relation=Member.Relation.HEAD,
        updated_by=user,
        updated_at=now,
        version=new_head.version + 1,
    )
    for mid, relation in data.get("relations", {}).items():
        m = by_id[mid]
        if m.pk in (new_head.pk, getattr(old_head, "pk", None)):
            continue
        Member.objects.filter(pk=m.pk).update(
            relation=relation, updated_by=user, updated_at=now, version=m.version + 1
        )
    _record(
        "update",
        family,
        new={
            "head_from": str(old_head.public_id) if old_head else None,
            "head_to": str(new_head.public_id),
        },
        note="head of family changed",
    )
    return family


# ---------------------------------------------------------------- consent (FR-4.8)


def _family_members(family: Family, ids: list, field: str) -> list[Member]:
    found = list(Member.objects.filter(family=family, public_id__in=ids))
    if len(found) != len(set(ids)):
        raise ValidationFailed(fields={field: ["Includes someone not in this family."]})
    return found


@transaction.atomic
def add_consent(family: Family, data: dict, *, user) -> MemberConsent:
    given_by = _family_members(family, [data["given_by_id"]], "given_by_id")[0]
    if given_by.status != Member.Status.ACTIVE:
        raise ValidationFailed(fields={"given_by_id": ["Choose a living family member."]})
    age = age_on(given_by.dob)
    if age is not None and age < 18:
        raise ValidationFailed(fields={"given_by_id": ["Consent must be given by an adult."]})
    covers = _family_members(family, data["covers"], "covers")
    guardian_for = _family_members(family, data["guardian_for"], "guardian_for")
    cover_ids = {m.pk for m in covers}
    for m in guardian_for:
        if m.pk not in cover_ids:
            raise ValidationFailed(
                fields={"guardian_for": ["Guardian consent must be for members it covers."]}
            )
        m_age = age_on(m.dob)
        if m_age is not None and m_age >= 18:
            raise ValidationFailed(
                fields={"guardian_for": [f"{m.name} is an adult and must consent personally."]}
            )
    consent = MemberConsent.objects.create(
        family=family,
        given_by=given_by,
        given_at=data["given_at"],
        purpose=data["purpose"],
        created_by=user,
        updated_by=user,
    )
    consent.covers.set(covers)
    consent.guardian_for.set(guardian_for)
    _record(
        "create",
        consent,
        new={
            "covers": len(covers),
            "guardian_for": len(guardian_for),
            "given_at": consent.given_at,
        },
    )
    return consent


@transaction.atomic
def withdraw_consent(consent: MemberConsent, note: str, *, user) -> MemberConsent:
    if consent.withdrawn_at:
        raise Conflict("This consent was already withdrawn.", code="already_withdrawn")
    consent.withdrawn_at = timezone.localdate()
    consent.withdrawn_note = note
    consent.updated_by = user
    consent.save_versioned(consent.version, ["withdrawn_at", "withdrawn_note", "updated_by_id"])
    _record("update", consent, new={"withdrawn_at": consent.withdrawn_at}, note="withdrawn")
    return consent


def consent_dict(c: MemberConsent) -> dict:
    return {
        "public_id": c.public_id,
        "given_by": c.given_by,
        "given_at": c.given_at,
        "purpose": c.purpose,
        "covers": list(c.covers.all()),
        "guardian_for": list(c.guardian_for.all()),
        "withdrawn_at": c.withdrawn_at,
        "withdrawn_note": c.withdrawn_note,
    }


# ---------------------------------------------------------------- data requests (FR-4.7)


@transaction.atomic
def create_data_request(data: dict, *, user) -> DataRequest:
    member = get_member(data["member_id"])
    if member.is_anonymised:
        raise Conflict("This member's data was already erased.", code="erased")
    if data["kind"] == DataRequest.Kind.ERASE and member.is_head:
        raise Conflict(
            "Make another member head of family before erasing this member.", code="is_head"
        )
    try:
        with transaction.atomic():
            req = DataRequest.objects.create(
                member=member,
                kind=data["kind"],
                reason=data["reason"],
                created_by=user,
                updated_by=user,
            )
    except IntegrityError as exc:
        raise Conflict(
            "A request of this kind is already waiting for this member.", code="duplicate"
        ) from exc
    audit.record("create", table="data_requests", record_id=req.public_id, new={"kind": req.kind})
    return req


def export_bundle(member: Member) -> dict:
    """Everything the mahal holds about one member, for a DPDP access request."""
    family = member.family
    consents = MemberConsent.objects.filter(Q(covers=member) | Q(given_by=member)).distinct()
    return {
        "generated_at": timezone.now().isoformat(),
        "member": {
            k: (str(v) if isinstance(v, date) else v)
            for k, v in member_dict(member, contact=True).items()
            if k not in ("version", "is_deleted")
        },
        "family": {
            "family_no": family.family_no,
            "house_name": family.house_name,
            "house_no": family.house_no,
            "area": family.area.name,
            "ward_no": family.ward_no,
            "address": family.address,
            "pin_code": family.pin_code,
        },
        "consents": [
            {
                "given_at": str(c.given_at),
                "given_by": c.given_by.name,
                "purpose": c.purpose,
                "withdrawn_at": str(c.withdrawn_at) if c.withdrawn_at else None,
            }
            for c in consents
        ],
    }


def anonymise(member: Member, *, user) -> None:
    now = timezone.now()
    Member.all_objects.filter(pk=member.pk).update(
        name="Erased member",
        phone="",
        email="",
        dob=None,
        occupation="",
        blood_group="",
        education_spec=None,
        migrated_to="",
        is_anonymised=True,
        updated_by=user,
        updated_at=now,
        version=member.version + 1,
    )


@transaction.atomic
def decide_data_request(req: DataRequest, *, approve: bool, note: str, user) -> DataRequest:
    req = DataRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != DataRequest.Status.PENDING:
        raise Conflict("This request was already decided.", code="already_decided")
    if approve and req.kind == DataRequest.Kind.ERASE:
        member = Member.all_objects.get(pk=req.member_id)
        if member.is_head:
            raise Conflict(
                "Make another member head of family before erasing this member.", code="is_head"
            )
        anonymise(member, user=user)
    req.status = DataRequest.Status.DONE if approve else DataRequest.Status.REJECTED
    req.decided_by = user
    req.decided_at = timezone.now()
    req.decision_note = note
    req.updated_by = user
    req.save(
        update_fields=[
            "status",
            "decided_by",
            "decided_at",
            "decision_note",
            "updated_by",
            "updated_at",
        ]
    )
    audit.record(
        "approve" if approve else "other",
        table="data_requests",
        record_id=req.public_id,
        new={"status": req.status, "kind": req.kind},
        note="approved" if approve else "rejected",
    )
    return req


# ---------------------------------------------------------------- age filter (FR-4.5)


def _years_ago(today: date, years: int) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28)


def filter_by_age(qs, age_min: int | None, age_max: int | None):
    """Members aged age_min..age_max today (either end optional). Members without a date of
    birth are left out when any age limit is given."""
    today = timezone.localdate()
    if age_min is not None:
        # age >= n  <=>  born on or before today minus n years
        qs = qs.filter(dob__lte=_years_ago(today, age_min))
    if age_max is not None:
        # age <= n  <=>  born after today minus (n + 1) years
        qs = qs.filter(dob__gt=_years_ago(today, age_max + 1))
    return qs
