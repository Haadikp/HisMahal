# M10 Reports and dashboard

Delivered: the dashboard's consolidated statement (FR-10.1) and nine reports (FR-10.2), each
viewable on screen and downloadable as CSV, Excel or PDF. Backend in
`backend/modules/reports`, screens at `/` (dashboard) and `/reports`.

## Reports

| Report | Filters | Notes |
| --- | --- | --- |
| Consolidated statement (dashboard) | Financial year | Income and expense per sub-committee for the previous year, current year, previous month and current month |
| Income and expenditure statement | Period, sub-committee | Head tree with subtotals; surplus or deficit |
| Receipts and payments account | Period, sub-committee | Opening cash and bank, receipts by head, payments by head, closing cash and bank. Opening balances entered during the period are shown on their own line, not as receipts. The two sides must agree; if not, a note says so |
| Trial balance | As on date, sub-committee | Every ledger with a balance; debit total equals credit total |
| Cash book | Period, sub-committee (required) | Running balance; reversals are labelled |
| Bank book | Period, bank account (required) | Running balance |
| Account head ledger | Period, head (required), sub-committee | A parent head includes its sub-heads |
| Committee-wise statement | Period | Income, expense and net per sub-committee |
| Family list, member list | Area, status | Personal data: see access below |

Missing dates default to the current financial year, up to today. A period is limited to
5 years.

## Where the figures come from

Every amount is read from the journal (M7), never from voucher rows. Edits and cancellations
are posted as reversing entries, so a cancelled voucher nets to zero and an edited voucher
counts at its new amount, in every report, without special cases.

## Access

| Action | Needs |
| --- | --- |
| Dashboard | `dashboard` view |
| View a financial report | `reports` view |
| Download a financial report or the dashboard | `reports` export |
| View a family or member list | `reports` view and `families` view |
| Download a family or member list | `reports` view and `families` export |

Reports only include the sub-committees assigned to the user (Super Admin and Mahal Admin see
all). Asking for another sub-committee is refused; another sub-committee's bank book answers
"not found". Phone numbers in people lists are masked (XXXXXX1234) unless the user's role has
the `member_contact` field group. With the seeded roles, a Viewer cannot open people lists and
cannot download anything; a Treasurer can download financial reports but not people lists.

## Output formats

- **CSV:** UTF-8 with BOM (opens correctly in Excel), Indian number grouping, cells that
  start with `= + - @` are prefixed with `'` so they cannot run as formulas.
- **Excel:** real numbers with the `#,##,##0.00` format, bold headings and totals, the same
  formula protection.
- **PDF:** WeasyPrint with Noto fonts (Malayalam shapes correctly), mahal letterhead,
  landscape when there are more than 6 columns, "printed on/by" footer. Limited to 5,000 rows;
  larger reports must be narrowed or downloaded as Excel/CSV.

## Known limits

- Reports are computed on request. There are no stored monthly totals yet; with the expected
  volume of a single mahal (tens of thousands of journal lines per year) this is fast, but it
  has not been load-tested.
- Large exports run in the request, not as background jobs. The PDF row cap protects the
  server; CSV and Excel lists are capped at 50,000 families and 100,000 members.
- Malayalam labels on screen need review by a native reader.

## Tests

`backend/modules/reports/tests/test_reports_api.py` (23 tests): figures after a cancel and an
edit, receipts equal payments, trial balance balances, running balances, sub-head roll-up,
scope (Treasurer sees only their sub-committee), permissions (Viewer cannot export or list
families; Accountant sees masked phones), and each output format. Screens:
`frontend/src/pages/reports/Reports.test.tsx` (6 tests, including accessibility checks).
