# M3 Masters

Delivered: designations, areas (with optional ward number), bank accounts per sub-committee,
and education as three linked lists (level, course, subject). Backend in
`backend/modules/masters`, screens at `/masters/designations`, `/masters/areas`,
`/masters/education`, `/masters/banks`.

## Rules enforced

| Rule | Where |
| --- | --- |
| Names are unique ignoring case among live rows; education names are unique within their parent | Partial unique indexes on `Lower(name)`; 409 `duplicate` |
| Names: any script, spaces collapsed, no angle brackets or control characters, at most 120 characters | `core.validators.clean_label` |
| Deleting is soft and can be undone; a record still used by live records cannot be deleted (the reply counts the users, e.g. "In use by 3 members") | `services.delete_named`, `core.usage`; `PROTECT` foreign keys as a backstop |
| Restoring fails with 409 if another live record took the name meanwhile | `services.restore_named` |
| Edits need the version that was read, so two people cannot silently overwrite each other | `save_versioned`, 409 `stale_version` |
| IFSC is 4 letters, 0, then 6 letters or digits; account number is 9 to 18 digits | `clean_ifsc`, `clean_account_no` |
| Account numbers are encrypted at rest (Fernet). Lists show `XXXX` + last 4. The full number is returned only to users who may edit bank accounts, and every reveal is audited. Audit entries never hold the number | `services.reveal_account_number`, `BANK_AUDIT_FIELDS` |
| The same account (IFSC + number) cannot be registered twice; matched by a keyed hash, not the plain number | Unique `(ifsc, account_no_hash)` |
| An opening balance above zero needs its date; balances cannot be negative | `_check_opening`, check constraint |
| Bank accounts belong to one sub-committee; users see and create only those in their scope | App filter on scope, plus PostgreSQL row-level security on `bank_accounts` |
| Lists used by other forms (areas for families, banks for vouchers) are readable with those menus' permissions too | `READERS` in `api.py`, `require_any` |

## Hook for M7

`services.register_bank_account_listener(fn)` is called after a bank account is created or
updated, so the accounts module can post or adjust the opening balance.
