# M7 Accounts core

Delivered: account heads (tree), income and expense vouchers on a true double-entry journal,
edits and cancellation by reversal, attachments, printable PDF vouchers with the amount in
Indian words, and opening balances for cash and bank accounts. Backend in
`backend/modules/accounts`, screens at `/accounts/heads`, `/accounts/income`,
`/accounts/expense`.

## How the books work

Users only see simple forms. Behind each voucher:

| Voucher | Debit | Credit |
| --- | --- | --- |
| Income, cash | Cash of the sub-committee | The income head |
| Income, bank/UPI/cheque | The bank account | The income head |
| Expense, cash | The expense head | Cash |
| Expense, bank/UPI/cheque | The expense head | The bank account |
| Opening balance | Cash or bank | "Opening balances" (equity) of the sub-committee |

Ledger accounts are created on first use: one per head per sub-committee, one cash account
per sub-committee, one per bank account, one opening-balance account per sub-committee.

## Rules enforced

| Rule (Phase 1 ref) | Application | Database |
| --- | --- | --- |
| Every entry balances, at least 2 lines (BR-1, FR-7.3) | `services.post_entry` | Deferred constraint trigger `journal_lines_balanced` |
| Dates only in an open financial year and unlocked month (BR-2) | `period_problem` with friendly messages | Triggers on `journal_entries` and `vouchers` call `mm_assert_period_open` |
| Journals never change or disappear; vouchers are never deleted (BR-3) | No delete endpoint | `mm_append_only` triggers |
| Cancel: reversing entry on the voucher's date if its month is open, otherwise today; needs a reason; the voucher keeps its number and shows as cancelled (BR-3) | `cancel_voucher` | Trigger refuses un-cancelling |
| Gap-free numbers per sub-committee, type and financial year, e.g. `MSJ/2026-27/INC/0001` (BR-4) | `next_document_number` with row lock | Unique `(sub_committee, type, year, number)`; trigger refuses changing number, type, year or sub-committee |
| Heads: global or one sub-committee; a voucher uses only global heads or its own sub-committee's (BR-5) | `_resolve_head` | Line trigger checks each ledger account belongs to the entry's sub-committee |
| Bank accounts: only the voucher's own sub-committee's (BR-6); a bank account is required unless the mode is cash | `_resolve_bank` | Check constraint `voucher_bank_when_not_cash` |
| Edits keep the number; changing date, amount, head, mode or bank reverses the old entry and posts a new one, so both months must be open; other fields (narration, party, reference) can be corrected any time; the date cannot move to another financial year (BR-7) | `update_voucher` | Voucher trigger re-checks old and new months |
| Amount > 0, at most ₹9,99,99,99,999.99, 2 decimals; date not in the future | `schemas.py` | `voucher_amount_positive` |
| Heads: up to 3 levels, child has the parent's type, only leaf heads take entries, a head with entries cannot get sub-heads or be deleted (deactivate instead), code unique per sub-committee ignoring case | `services.create_head`, `delete_head` | `head_level`, `uniq_head_code` |
| Only users with all-sub-committee access may add or change global heads | `create_head`, `update_head`, `delete_head` | |
| Cancelling needs the "approve" right (Treasurer, Mahal Admin); "edit" alone (Accountant) cannot cancel | `api.cancel_voucher` | |
| Sub-committee isolation: other sub-committees' vouchers answer 404 | `Voucher.scoped.for_scope()` | RLS on `vouchers`, `journal_entries`, `journal_lines`, `ledger_accounts` |
| Double-clicking Save creates one voucher | Idempotency-Key (M0) | |
| Up to 5 attachments, PDF/JPG/PNG/WebP, 5 MB, checked by content, downloaded only after a permission check (FR-7.2) | `attach_file`, `core.files` | |
| Printable PDF with amount in figures and Indian words (lakh, crore) (FR-7.5) | `core.money`, `templates/pdf/voucher.html`, `core.pdf` (no network fetches) | |
| Opening balances per cash and bank account (FR-7.6); changing one reverses the old entry | `set_cash_opening`, `post_bank_opening` (called by M3) | |

## Decisions made

- The "7 day" amount lock in FR-7.4 is an optional setting (BR-7), off by default: Settings,
  Mahal profile, "Lock voucher amounts" (3, 7, 15 or 30 days after the voucher was entered).
  When on, only a Super Admin can change a locked amount (audited like any edit); narration,
  party and other fields stay editable, and period locks still apply on top.
- A bank account with an opening balance can only be saved once a financial year covering
  its opening date exists.
- PDF engine: WeasyPrint. The Docker image installs Pango and the Noto fonts (Malayalam).
