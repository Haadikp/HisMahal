# M0 Platform foundation

What every feature module gets from `backend/core` and how to use it.

| Need | Use | Notes |
| --- | --- | --- |
| Model with UUID, who/when, version | `core.models_base.BaseModel` | `save_versioned(expected_version, fields)` raises 409 on a stale edit |
| Soft delete | `core.models_base.SoftDeleteModel` | `objects` hides deleted rows; `all_objects` shows all |
| Sub-committee isolation | `ScopedQuerySet.as_manager()` and `.for_scope()` | Fails closed if no scope is set; scope also sent to PostgreSQL as `app.subcommittees` for row-level security |
| Errors | raise `core.errors.NotFound`, `Conflict`, `ValidationFailed(fields=...)` ... | Single JSON error format; no stack traces |
| Request bodies | subclass `core.schemas.StrictSchema` | Unknown fields are rejected (422) |
| Lists | `@paginate(core.pagination.PagePagination)` | `{items, page, page_size, total}`, max 100 per page |
| Creates | nothing to do | `IdempotencyMiddleware` requires an `Idempotency-Key` on POST and replays duplicates |
| Audit | `core.audit.record(...)` / `record_model_change(...)` | Call inside the same transaction; sensitive fields masked |
| Files | `core.files.store_upload(...)`, `core.files.serve(...)` | PDF/JPG/PNG/WebP, 5 MB, magic-byte check, images re-encoded |
| Document numbers | `core.numbering.allocate(seq_type, scope_key)` + `format_number` | Gap-free, inside `transaction.atomic()` |
| Logs | standard `logging` | JSON lines; emails, phones and sensitive keys are masked |

Known limits at the end of M0:

- The sidebar is a static list; M2 filters it by the user's role permissions.
- Scope resolver is a placeholder (superuser = all, others = none) until M2.
- The JavaScript bundle is about 158 kB gzipped; route-level code splitting is added as
  pages arrive.
- Fonts fall back to system fonts; self-hosted Noto Sans Malayalam arrives with the first
  printable documents.
