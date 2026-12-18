# M4 Families and members

Delivered: families with an automatic family number, members, change of head, consent records,
member search with filters, CSV export, family history and data requests (copy of data and
erasure). Backend in `backend/modules/families`, screens at `/families`, `/families/new`,
`/families/:id` (tabs Details, Members, Consent, History), `/masters/member-search` and
`/settings/data-requests`.

## Rules enforced

| Rule (Phase 1 ref) | Where |
| --- | --- |
| Family number from the "family" numbering format (default `F00001`), gap-free | `next_document_number("family")` inside the create transaction |
| A family is saved together with its head of family (FR-4.1) | `services.create_family` |
| Exactly one head per family; the head is active and has relation "head" (BR-8) | Partial unique index `one_head_per_family`, check constraints `head_is_active`, `head_relation` |
| A deceased or migrated member cannot be head; the head cannot be deleted or marked deceased until another member is head | `services.change_head`, `update_member`, `delete_member` |
| Change of head is one action that also sets the old head's new relation and, optionally, others (FR-4.3) | `POST /families/{id}/change-head` |
| Duplicate warning when the phone matches a family or member, or head name + house name match (FR-4.6); the user can open the match or save anyway | 409 `possible_duplicate`, `GET /families/check-duplicates`, `confirm_duplicate` |
| Names: letters in any script, spaces, `. ' -`; mobile stored as +91XXXXXXXXXX; PIN 6 digits not starting with 0; date of birth not in the future or before 1900; a status other than active needs its date | `core.validators`, `schemas.py` |
| No Aadhaar field (FR-4.2) | Not in the model |
| Member Search across name, family number, house name, area and phone (FR-4.4) | `GET /members?q=`; trigram GIN indexes on `UPPER(name)` and `UPPER(house_name)` (test checks the planner uses them) |
| Filters: area, ward, status, gender, age range, education level (FR-4.5) | `GET /members`, `GET /families` |
| CSV export needs the export permission, is audited, and is safe to open in Excel (cells starting with `= + - @` are prefixed with `'`) | `core.csvexport`, `/families/export.csv`, `/members/export.csv` |
| Phone numbers and emails are masked (`XXXXXX2345`, `a***@example.org`) for roles without the "member contact" field group | `api._contact`, `services.mask_phone` |
| Family and member data is mahal-wide; treasurers can read but not change it (BR-11) | Permission matrix (families V for treasurer) |
| Consent: who gave it, date, purpose, members covered, guardian consent for minors; withdrawal is recorded, not deleted (FR-4.8) | `MemberConsent`, `services.add_consent` (adult giver, guardian only for members under 18) |
| Data requests: anyone with "data requests add" can raise one; only Super Admin approves (P); one open request per member and kind (FR-4.7) | `DataRequest`, `decide_data_request` |
| Approved export: JSON bundle of the member, family and consents, download audited | `GET /data-requests/{id}/export` |
| Approved erasure: name, phone, email, date of birth, occupation, blood group, education removed; record kept as "Erased member" so later financial links still work | `services.anonymise` |
| Personal values are never written to the append-only audit trail (it records which fields changed, by whom, when), so erasure is complete | `services.PERSONAL`, `_audit_values` |
| Deleting a family (for mistaken entries) also hides its members; restoring brings back only those deleted with it | `delete_family`, `restore_family` |

## Not yet done

- PDF version of the data export bundle (JSON is delivered; PDF comes with the report engine in M10).
- 50,000-member performance test of search (indexes are in place and used; load test is part of M14).
