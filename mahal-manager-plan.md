# Mahal Manager — Combined Plan (Phases 1–3)

> **Status:** ⏳ DRAFT — Awaiting your approval before Phase 4 (Development)
> **Date:** 2026-11-12 | **Author:** AI Architect | **Version:** 1.0

---

## Table of Contents

1. [Phase 1 — Requirements & Planning](#phase-1--requirements--planning)
   - 1.1 [Stated Assumptions](#11-stated-assumptions)
   - 1.2 [User Roles & Permission Matrix](#12-user-roles--permission-matrix)
   - 1.3 [Functional Requirements](#13-functional-requirements)
   - 1.4 [Non-Functional Requirements](#14-non-functional-requirements)
   - 1.5 [Feature Dependency List](#15-feature-dependency-list)
   - 1.6 [User Workflows & Journeys](#16-user-workflows--journeys)
   - 1.7 [Business & Validation Rules](#17-business--validation-rules)
   - 1.8 [Third-Party Integration List](#18-third-party-integration-list)
   - 1.9 [Failure Scenarios & Handling](#19-failure-scenarios--handling)
   - 1.10 [Scalability Assumptions](#110-scalability-assumptions)
   - 1.11 ["Must NOT" List](#111-must-not-list)
2. [Phase 2 — System Design](#phase-2--system-design)
   - 2.1 [Architecture Overview](#21-architecture-overview)
   - 2.2 [Folder Structure](#22-folder-structure)
   - 2.3 [ER Diagrams](#23-er-diagrams)
   - 2.4 [Database Schema](#24-database-schema)
   - 2.5 [API Contract](#25-api-contract)
   - 2.6 [Navigation & Page Map](#26-navigation--page-map)
3. [Phase 3 — Threat Model](#phase-3--threat-model)
   - 3.1 [Assets](#31-assets)
   - 3.2 [Threat Actors](#32-threat-actors)
   - 3.3 [Entry Points & Attack Surface](#33-entry-points--attack-surface)
   - 3.4 [OWASP Top 10 Mitigations](#34-owasp-top-10-mitigations)
   - 3.5 [OWASP ASVS Mapping](#35-owasp-asvs-mapping)

---

# Phase 1 — Requirements & Planning

## 1.1 Stated Assumptions

| # | Assumption | Default | Configurable? |
|---|-----------|---------|---------------|
| A1 | Financial year runs April 1 – March 31 | Yes | Yes (Settings) |
| A2 | Currency is INR; amounts stored as DECIMAL(15,2) | Yes | No (v1) |
| A3 | Primary language is English; Malayalam i18n-ready (all UI strings externalized) | Yes | Yes |
| A4 | One Mahal instance per deployment (multi-tenancy out of scope for v1) | Yes | — |
| A5 | Up to 30 sub-committees per mahal | Yes | — |
| A6 | Member records up to 50,000; financial transactions spanning 20 years | Yes | — |
| A7 | File uploads limited to 10 MB; allowed types: PDF, JPG, PNG, WEBP, DOC(X) | Yes | Settings |
| A8 | Session timeout: 30 min idle, 8 hr absolute | Yes | Settings |
| A9 | PDF generation via WeasyPrint; Excel via openpyxl; QR via python-qrcode | Yes | — |
| A10 | SMS/WhatsApp/Email/Payment hooks designed but not implemented in v1 | Yes | — |
| A11 | Occupation is a free-text field on the member record (not a separate master) | Yes | — |
| A12 | Beneficiary aid fields: aid_type, amount, date, approver, notes | Yes | — |
| A13 | Burial plot is identified by section + row + plot_number (text-based, not GIS) | Yes | — |
| A14 | Certificate QR verification page is the only public-facing page beyond login | Yes | — |
| A15 | Backup strategy: daily mysqldump via cron, 30-day retention, off-site copy manual | Yes | Settings |
| A16 | Double-entry-lite: each voucher is single-sided (income OR expense) with an account head; no full journal entries. Trial balance derived from aggregation. | Yes | — |

## 1.2 User Roles & Permission Matrix

### 1.2.1 Role Definitions

| Role ID | Role Name | Scope | Description |
|---------|-----------|-------|-------------|
| R1 | Super Admin | Global | Full system access including user management, settings, menus, and all sub-committees |
| R2 | Mahal Admin / Secretary | Global | All data across all sub-committees; cannot manage users or system settings |
| R3 | Sub-Committee Secretary / Treasurer | Own SC | Full CRUD within assigned sub-committee(s) only |
| R4 | Accountant / Data Entry | Own SC | Add/Edit income, expenses, contributions; no deletes, no user management |
| R5 | Viewer / Committee Member | Own SC | Read-only access to dashboards and reports for assigned sub-committee(s) |

> **SC = Sub-Committee.** Roles R3–R5 are scoped to one or more assigned sub-committees. The scope is enforced server-side on every query.

### 1.2.2 Permission Matrix

Permissions: **V** = View | **A** = Add | **E** = Edit | **D** = Delete (soft) | **X** = Export | **P** = Print | **—** = No Access

| Module / Sub-module | Super Admin (R1) | Mahal Admin (R2) | SC Secretary (R3) | Accountant (R4) | Viewer (R5) |
|---------------------|:---:|:---:|:---:|:---:|:---:|
| **Dashboard** | V | V | V (own SC) | V (own SC) | V (own SC) |
| **Masters > Designations** | VAEDX | VAEX | V | V | V |
| **Masters > Area** | VAEDX | VAEX | V | V | V |
| **Masters > Member Search** | VX | VX | VX (own SC) | V (own SC) | V (own SC) |
| **Masters > Bank** | VAEDX | VAEX | V | V | — |
| **Masters > Education (3 levels)** | VAEDX | VAEX | V | V | V |
| **Mahal > Family** | VAEDXP | VAEDXP | VAEXP (own SC area) | VAE | V |
| **Mahal > Sub Committee** | VAED | VAE | V (own SC) | — | V (own SC) |
| **Mahal > Committee Members** | VAED | VAED | VAE (own SC) | V | V (own SC) |
| **Mahal > Donors** | VAEDX | VAEDX | VAEX (own SC) | VAE (own SC) | V (own SC) |
| **Mahal > Beneficiaries** | VAEDX | VAEDX | VAEX (own SC) | VAE (own SC) | — |
| **Mahal > Documents** | VAED | VAED | VAE (own SC) | VA | — |
| **Accounts > Account Head** | VAED | VAED | VAE (own SC) | V | V (own SC) |
| **Accounts > Income** | VAEDXP | VAEDXP | VAEXP (own SC) | VAE (own SC) | V (own SC) |
| **Accounts > Expense** | VAEDXP | VAEDXP | VAEXP (own SC) | VAE (own SC) | V (own SC) |
| **Accounts > Bank Deposit** | VAEDXP | VAEDXP | VAEXP (own SC) | VAE (own SC) | V (own SC) |
| **Accounts > Bank Withdrawal** | VAEDXP | VAEDXP | VAEXP (own SC) | VAE (own SC) | V (own SC) |
| **Accounts > Bank Ledger** | VXP | VXP | VXP (own SC) | V (own SC) | V (own SC) |
| **Contribution** | VAEDXP | VAEDXP | VAEXP (own SC) | VAE (own SC) | V (own SC) |
| **Contribution List** | VXP | VXP | VXP (own SC) | VX (own SC) | V (own SC) |
| **Reports (all)** | VXP | VXP | VXP (own SC) | VX (own SC) | V (own SC) |
| **Profile** | VAE (own) | VAE (own) | VAE (own) | VAE (own) | VAE (own) |
| **Settings** | VAED | V | — | — | — |
| **User Mgmt > Menu** | VAED | — | — | — | — |
| **User Mgmt > User Role** | VAED | V | — | — | — |
| **User Mgmt > Add Users** | VAED | — | — | — | — |
| **Certificates > Issue** | VAEDXP | VAEDXP | V (own SC) | — | V (own SC) |
| **Certificates > Register** | VXP | VXP | VXP (own SC) | — | V (own SC) |
| **Kabarsthan > Burial Register** | VAEDXP | VAEDXP | — | VAE | V |
| **Kabarsthan > Plot Mgmt** | VAED | VAED | — | V | V |
| **Audit Log** | V | V | — | — | — |

> [!IMPORTANT]
> - "Delete" means **soft-delete** everywhere. Hard delete is never exposed in the UI.
> - R4 (Accountant) explicitly cannot delete or cancel vouchers — only Super Admin or Mahal Admin can cancel.
> - Menu visibility is driven by role_permissions, not hard-coded. Admins configure which menus each role sees.
> - Sub-committee scoping is enforced by a `user_sub_committees` junction table. Every data-fetching query joins or filters by this.

### 1.2.3 Action-Level Permissions (stored in DB)

```
role_permissions(role_id, menu_id, can_view, can_add, can_edit, can_delete, can_export, can_print)
```

These are checked server-side via a decorator/middleware on every route. The sidebar rendering reads these to show/hide menu items.

## 1.3 Functional Requirements

### FR-01: Authentication & Session Management
| ID | Requirement |
|----|------------|
| FR-01.1 | Login with username/email + password |
| FR-01.2 | Strong password policy: min 8 chars, 1 upper, 1 lower, 1 digit, 1 special; max 128 chars |
| FR-01.3 | Password hashed with Argon2id (fallback: bcrypt) |
| FR-01.4 | Account lockout after 5 failed attempts in 15 minutes; unlock after 30 min or admin override |
| FR-01.5 | Secure password reset via single-use, time-limited token (1 hour expiry) sent via email |
| FR-01.6 | TOTP-based MFA (mandatory for Super Admin, optional for others) |
| FR-01.7 | Session: server-side, 30-min idle timeout, 8-hr absolute timeout, invalidated on password change |
| FR-01.8 | Active session listing in Profile; ability to revoke other sessions |
| FR-01.9 | First-login forced password change when admin creates account with temporary password |
| FR-01.10 | Generic error messages on login/reset (no user enumeration) |
| FR-01.11 | CSRF token on all state-changing forms |

### FR-02: User Management
| ID | Requirement |
|----|------------|
| FR-02.1 | Create/edit/deactivate users; assign role and sub-committee scope |
| FR-02.2 | Force password reset on next login |
| FR-02.3 | Role CRUD with granular menu + action permissions |
| FR-02.4 | Menu CRUD: manage sidebar items (label, icon, URL, parent, sort order, active flag) |
| FR-02.5 | Cannot delete a role that has assigned users |
| FR-02.6 | Cannot deactivate the last Super Admin |
| FR-02.7 | Audit log entry for every user management action |

### FR-03: Masters (Reference Data)
| ID | Requirement |
|----|------------|
| FR-03.1 | Designations: CRUD with name, sort order, active flag |
| FR-03.2 | Areas: CRUD with name, ward number, active flag |
| FR-03.3 | Banks: CRUD with bank name, branch, account number, IFSC, active flag |
| FR-03.4 | Education: 3-level hierarchy — Level → Category → Specification; linked dropdowns |
| FR-03.5 | Member Search: global search across families/members by name, family, area, phone, member ID |
| FR-03.6 | Soft-delete on all masters; prevent deactivation/deletion if record is referenced |
| FR-03.7 | Pagination, search, and export on all master lists |

### FR-04: Family & Member Management
| ID | Requirement |
|----|------------|
| FR-04.1 | Add family: head name, address, area (from master), ward/house number, phone, email |
| FR-04.2 | Add members to family: name, relation to head, DOB, gender, marital status, education (linked dropdown from master), occupation (free text), status (active/deceased/migrated), photo (optional) |
| FR-04.3 | Family list with search, filters (area, status, ward), pagination, export (CSV/Excel/PDF) |
| FR-04.4 | Family detail view showing all members, contributions, documents, and links |
| FR-04.5 | Soft-delete family/member with restore capability |
| FR-04.6 | Unique family registration number (auto-generated, configurable format in Settings) |
| FR-04.7 | Member status change workflow: active → deceased (triggers burial record prompt), active → migrated |

### FR-05: Sub-Committee Management
| ID | Requirement |
|----|------------|
| FR-05.1 | Create sub-committee: name, type (masjid/madrassa/school/association/other), description, active flag |
| FR-05.2 | Assign committee members with designation (from master) and tenure dates (from/to) |
| FR-05.3 | View current and historical committee compositions |
| FR-05.4 | Each sub-committee has isolated financial data (account heads, vouchers, contributions) |
| FR-05.5 | A user can be assigned to multiple sub-committees |

### FR-06: Donors & Beneficiaries
| ID | Requirement |
|----|------------|
| FR-06.1 | Donor record: name, contact, type (individual/organization), linked member (optional), active flag |
| FR-06.2 | Donation history: date, amount, purpose, sub-committee, mode, receipt number |
| FR-06.3 | Beneficiary record: name, linked member/family, category, active flag |
| FR-06.4 | Aid record: beneficiary, aid type, amount, date, approver, sub-committee, notes, status |
| FR-06.5 | Beneficiary data is field-level restricted (only R1, R2, R3 can see full details) |

### FR-07: Document Management
| ID | Requirement |
|----|------------|
| FR-07.1 | Upload documents linked to family, member, or sub-committee |
| FR-07.2 | File type allowlist: PDF, JPG, PNG, WEBP, DOC, DOCX; max 10 MB |
| FR-07.3 | Validate both extension AND magic bytes (MIME sniffing) |
| FR-07.4 | Store outside web root with unique server-generated filenames |
| FR-07.5 | Permission-checked download endpoint; no direct file URLs exposed |
| FR-07.6 | Document metadata: title, description, uploaded_by, uploaded_at, entity_type, entity_id |

### FR-08: Accounts (Financial)
| ID | Requirement |
|----|------------|
| FR-08.1 | Account heads: hierarchical (parent/child), per sub-committee or global, type (income/expense) |
| FR-08.2 | Income voucher: date, account head, amount, payment mode (cash/cheque/bank transfer/UPI), bank (if applicable), narration, attachment, auto voucher number |
| FR-08.3 | Expense voucher: same fields as income |
| FR-08.4 | Voucher numbers: auto-generated per sub-committee per financial year (format: SC-CODE/INC/2026-27/0001) |
| FR-08.5 | Edit voucher: allowed only in open periods; creates audit trail entry with old → new values |
| FR-08.6 | Cancel voucher: soft-cancel with reason; cancelled vouchers appear struck-through in ledger |
| FR-08.7 | Bank Deposit / Withdrawal: linked to bank account (from master), updates bank ledger |
| FR-08.8 | Bank Ledger: running balance per bank account, date-range filter, export |
| FR-08.9 | Financial year management: create, open/close periods (monthly or yearly), lock closed periods |
| FR-08.10 | Period locking: no voucher add/edit/cancel in a locked period; only Super Admin can unlock |
| FR-08.11 | Double-submit prevention: idempotency key on voucher creation |

### FR-09: Contributions
| ID | Requirement |
|----|------------|
| FR-09.1 | Contribution schedule per family: type (monthly/annual/one-time), amount, start date, sub-committee |
| FR-09.2 | Record payment: date, amount, mode, receipt number (auto), partial payment support |
| FR-09.3 | Advance payment: pay for future periods |
| FR-09.4 | Receipt generation: printable PDF with mahal details, family info, amount, period, QR code |
| FR-09.5 | Contribution list: filter by family, area, period, status (paid/pending/overdue) |
| FR-09.6 | Arrears calculation: automatic based on schedule vs payments |
| FR-09.7 | Export contribution list to CSV/PDF |

### FR-10: Dashboard
| ID | Requirement |
|----|------------|
| FR-10.1 | Consolidated statement table: one row per sub-committee (scoped by user's access) |
| FR-10.2 | Columns: Previous Year (Income/Expense), Current Year (Income/Expense), Previous Month (Income/Expense), Current Month (Income/Expense) |
| FR-10.3 | Totals row summing all visible sub-committees |
| FR-10.4 | Data sourced from aggregate queries with caching (cache invalidated on voucher changes) |
| FR-10.5 | Empty state: show 0 or "—" for sub-committees with no transactions |
| FR-10.6 | No N+1 queries; single query with GROUP BY or materialized view |

### FR-11: Reports
| ID | Requirement |
|----|------------|
| FR-11.1 | Income & Expense Statement: by sub-committee, date range, account head |
| FR-11.2 | Trial Balance: all account heads with debit/credit totals |
| FR-11.3 | Bank Ledger Report: per bank account with running balance |
| FR-11.4 | Contribution Arrears Report: families with pending contributions |
| FR-11.5 | Family & Member List: with filters (area, status, sub-committee) |
| FR-11.6 | Donor Report: donations by donor, period, sub-committee |
| FR-11.7 | Beneficiary Report: aid disbursement by type, period (restricted access) |
| FR-11.8 | Committee-wise Statement: income/expense per sub-committee comparison |
| FR-11.9 | All reports: date range filter, sub-committee filter, area filter |
| FR-11.10 | Export: PDF, Excel (XLSX), CSV |
| FR-11.11 | Print-friendly layout (CSS @media print) |

### FR-12: Certificates
| ID | Requirement |
|----|------------|
| FR-12.1 | Certificate types: Marriage, Residence, No-Objection, Custom (configurable) |
| FR-12.2 | Template-based: HTML/CSS templates stored in DB, editable by Super Admin |
| FR-12.3 | Auto-numbered per type per year (format configurable in Settings) |
| FR-12.4 | Status workflow: Draft → Approved → Issued; only authorized roles can approve/issue |
| FR-12.5 | Printable PDF with mahal letterhead, QR code for verification |
| FR-12.6 | QR verification: public page showing certificate number, type, date, name only (minimal data) |
| FR-12.7 | Certificate register: searchable list of all certificates with status filter |
| FR-12.8 | Audit log for every status change |

### FR-13: Kabarsthan (Burial Ground)
| ID | Requirement |
|----|------------|
| FR-13.1 | Burial register: deceased name, family link, date of death, burial date, age at death, cause (optional), plot location, certificate number, burial fee, notes |
| FR-13.2 | Plot management: section, row, plot number, status (available/occupied/reserved), occupant link |
| FR-13.3 | Plot availability view with filters |
| FR-13.4 | Burial fees tracked as expense vouchers in accounts |
| FR-13.5 | Reports: burial register report by date range, plot occupancy report |

### FR-14: Settings
| ID | Requirement |
|----|------------|
| FR-14.1 | Mahal profile: name, address, phone, email, logo upload |
| FR-14.2 | Financial year configuration |
| FR-14.3 | Numbering formats: family reg, voucher, receipt, certificate (configurable patterns) |
| FR-14.4 | Certificate templates: CRUD for HTML/CSS templates |
| FR-14.5 | Backup trigger: manual backup initiation (Super Admin) |
| FR-14.6 | System parameters: session timeout, file size limit, default pagination size |

### FR-15: Audit Log
| ID | Requirement |
|----|------------|
| FR-15.1 | Log all create/update/delete/approve/cancel actions |
| FR-15.2 | Fields: user_id, action, entity_type, entity_id, old_values (JSON), new_values (JSON), ip_address, timestamp |
| FR-15.3 | Viewable by Super Admin and Mahal Admin |
| FR-15.4 | Searchable by user, entity type, date range, action |
| FR-15.5 | Audit log records are immutable (no edit/delete) |
| FR-15.6 | Never log passwords, tokens, or sensitive PII in old/new values |

### FR-16: Profile
| ID | Requirement |
|----|------------|
| FR-16.1 | View/edit own name, email, phone, avatar |
| FR-16.2 | Change password (requires current password) |
| FR-16.3 | Enable/disable TOTP MFA |
| FR-16.4 | View active sessions with device/IP info; revoke other sessions |

## 1.4 Non-Functional Requirements

| Category | ID | Requirement | Target |
|----------|----|-------------|--------|
| Performance | NFR-01 | Page load (LCP) | ≤ 2.5s (75th percentile) |
| Performance | NFR-02 | Interaction to Next Paint (INP) | ≤ 200ms |
| Performance | NFR-03 | Cumulative Layout Shift (CLS) | ≤ 0.1 |
| Performance | NFR-04 | Dashboard aggregate query | ≤ 500ms |
| Performance | NFR-05 | Report generation (up to 10k rows) | ≤ 5s |
| Performance | NFR-06 | PDF generation | ≤ 10s for large reports |
| Scalability | NFR-07 | Concurrent users | 5–50 |
| Scalability | NFR-08 | Member records | Up to 50,000 |
| Scalability | NFR-09 | Financial transactions | 20 years of data (~500k+ vouchers) |
| Availability | NFR-10 | Uptime target | 99.5% (planned maintenance excluded) |
| Security | NFR-11 | OWASP Top 10 mitigated | All 10 categories |
| Security | NFR-12 | OWASP ASVS Level | L1 (self-assessed), L2 for auth |
| Security | NFR-13 | TLS | TLS 1.2+ mandatory |
| Security | NFR-14 | Data at rest | Encrypted backups; DB encryption optional |
| Accessibility | NFR-15 | WCAG compliance | 2.2 AA |
| Usability | NFR-16 | Mobile responsive | All pages functional on 320px+ |
| Maintainability | NFR-17 | Test coverage | ≥ 80% backend, ≥ 60% E2E critical paths |
| Reliability | NFR-18 | Backup frequency | Daily automated, 30-day retention |
| Reliability | NFR-19 | Recovery Time Objective (RTO) | ≤ 4 hours |
| Reliability | NFR-20 | Recovery Point Objective (RPO) | ≤ 24 hours |
| Compliance | NFR-21 | DPDP Act 2023 readiness | Data export/delete mechanism, consent, retention policy |
| i18n | NFR-22 | Unicode support | UTF-8/utf8mb4 everywhere |
| i18n | NFR-23 | Language support | English (default), Malayalam (i18n-ready) |

## 1.5 Feature Dependency List

```mermaid
flowchart TD
    AUTH["Auth + Users/Roles/Menus"]
    MASTERS["Masters"]
    MAHAL["Mahal (Families, SC, Members)"]
    ACCOUNTS["Accounts + Bank Ledger"]
    CONTRIB["Contributions"]
    DASH["Dashboard + Reports"]
    CERTS["Certificates"]
    KABAR["Kabarsthan"]
    DOCS["Documents"]
    AUDIT["Audit Log"]
    SETTINGS["Settings"]
    PROFILE["Profile"]

    AUTH --> MASTERS
    AUTH --> SETTINGS
    AUTH --> PROFILE
    MASTERS --> MAHAL
    MAHAL --> ACCOUNTS
    MAHAL --> CONTRIB
    MAHAL --> CERTS
    MAHAL --> KABAR
    MAHAL --> DOCS
    ACCOUNTS --> DASH
    CONTRIB --> DASH
    ACCOUNTS --> DASH
    MAHAL --> DASH
    AUTH --> AUDIT
```

| Build Phase | Module | Depends On |
|-------------|--------|-----------|
| 1 | Auth + Users/Roles/Menus | — (foundational) |
| 2 | Masters (Designations, Areas, Banks, Education) | Auth (for access control) |
| 3 | Mahal (Families, Sub-Committees, Members, Donors, Beneficiaries) | Auth, Masters (Areas, Designations, Education) |
| 4 | Accounts (Heads, Income, Expense, Bank Deposit/Withdrawal, Bank Ledger) | Auth, Masters (Banks), Mahal (Sub-Committees) |
| 5 | Contributions | Auth, Mahal (Families, Sub-Committees) |
| 6 | Dashboard + Reports | Auth, Accounts, Contributions, Mahal |
| 7 | Certificates | Auth, Mahal (Families, Members), Settings (templates) |
| 8 | Kabarsthan | Auth, Mahal (Families, Members) |
| 9 | Documents, Audit Log (UI), Settings (full), Hardening | Auth, Mahal |

## 1.6 User Workflows & Journeys

### WF-01: First-Time Setup (Super Admin)
1. Super Admin logs in with default credentials → forced password change
2. Configure Mahal profile (name, address, logo) in Settings
3. Set financial year
4. Create sub-committees
5. Create master data (designations, areas, banks, education)
6. Create roles (or use defaults) and assign menu permissions
7. Create users, assign roles and sub-committee scope

### WF-02: Add a New Family (Data Entry / Admin)
1. Navigate to Mahal > Add Family
2. Fill family head details, area (dropdown from master), address, contact
3. Add members: for each member, fill name, relation, DOB, gender, education (3-level dropdown), occupation
4. Save → family gets auto-generated registration number
5. System creates audit log entry
6. Family appears in Mahal > View Family list

### WF-03: Record Income (Accountant / Treasurer)
1. Navigate to Accounts > Income
2. Select sub-committee (pre-filtered if user has single SC access)
3. Fill: date, account head (dropdown), amount, payment mode, bank (if applicable), narration, optional attachment
4. Submit → system generates voucher number, creates audit log
5. If bank payment: bank ledger updated automatically
6. Double-submit prevented by idempotency key

### WF-04: Record Contribution Payment
1. Navigate to Contribution
2. Search family (by name, ID, or area)
3. System shows contribution schedule and arrears
4. Record payment: amount (partial allowed), mode, date
5. Generate receipt (PDF) → print or download
6. If advance payment: system marks future periods as paid

### WF-05: Issue Certificate
1. Navigate to Issue Certificate > [Type]
2. Search member/family
3. Fill certificate-specific fields
4. Save as Draft
5. Authorized role reviews and Approves
6. Approved certificate can be Issued → auto-numbered, PDF generated with QR code
7. Certificate appears in register

### WF-06: Record Burial
1. Navigate to Kabarsthan > Burial Register
2. Link to deceased member (search) or enter manually
3. Fill: date of death, burial date, plot location (select available), fees
4. Save → plot status changed to occupied, fee recorded as expense voucher
5. If member is linked: member status updated to "deceased"

### WF-07: Generate Report (Admin / Viewer)
1. Navigate to Reports > [Report Type]
2. Set filters: sub-committee, date range, area, account head, etc.
3. Preview on screen with pagination
4. Export to PDF / Excel / CSV or Print

### WF-08: Password Reset (Self-Service)
1. Click "Forgot Password" on login page
2. Enter registered email
3. System sends reset link (always shows success message, no user enumeration)
4. Click link → validate token (single-use, 1hr expiry) → set new password
5. All existing sessions invalidated

### WF-09: Admin Manages User
1. Navigate to User Management > Add Users
2. Fill: name, email, username, temporary password, role, sub-committee scope
3. Save → user created with force_password_reset flag
4. User receives credentials (manual process in v1; email hook available for future)

### WF-10: Period Locking
1. Super Admin navigates to Accounts > Financial Year
2. Select period (month/year) → Lock
3. All voucher add/edit/cancel for that period is blocked system-wide
4. Audit log entry created
5. Only Super Admin can Unlock with reason

## 1.7 Business & Validation Rules

### BR-01: General Validation Rules

| Field Type | Rule |
|-----------|------|
| Name | Required; 1–100 chars; letters, spaces, dots, hyphens; no numbers-only |
| Email | Valid format (RFC 5322 subset); unique per user; case-insensitive comparison; max 254 chars |
| Phone | 10–15 digits; optional country code prefix (+91); digits only after prefix |
| Date | Valid calendar date; ISO 8601 format in API; context-specific range checks (no future DOB, etc.) |
| Amount | Positive; max DECIMAL(15,2); ≥ 0.01 for transactions; 0 not allowed for vouchers |
| Password | 8–128 chars; 1 upper + 1 lower + 1 digit + 1 special; not in common password list (top 10k) |
| Text/Narration | Max 1000 chars; stripped of HTML tags; trimmed whitespace |
| Select/Dropdown | Value must exist in DB and be active; no free-text bypass |
| File | Extension in allowlist AND magic bytes match; ≤ 10 MB; unique server name |
| Pagination | page ≥ 1; per_page 10–100 (default 25); invalid → default |

### BR-02: Business Logic Rules

| ID | Rule |
|----|------|
| BR-02.1 | A family must have exactly one head (relation = "Self") |
| BR-02.2 | Family registration number cannot be changed after creation |
| BR-02.3 | Cannot delete a family with active contributions or pending certificates |
| BR-02.4 | Voucher date must fall within an open (unlocked) financial period |
| BR-02.5 | Voucher amount must be > 0; no negative vouchers |
| BR-02.6 | Cancelled vouchers cannot be edited or re-cancelled |
| BR-02.7 | Bank ledger balance must never go negative (validated on withdrawal) |
| BR-02.8 | Contribution payment cannot exceed arrears + advance limit (configurable, default: 12 months advance) |
| BR-02.9 | Certificate status transitions: Draft → Approved → Issued (no skipping, no reversal except Approved → Draft by admin) |
| BR-02.10 | A burial plot cannot be assigned to two active burials |
| BR-02.11 | Deleting a master record (designation, area, etc.) is blocked if any active record references it |
| BR-02.12 | A user cannot deactivate or delete their own account |
| BR-02.13 | Financial year dates cannot overlap |
| BR-02.14 | At least one Super Admin must exist at all times |
| BR-02.15 | Contribution receipt number is immutable once generated |
| BR-02.16 | Account heads of type "income" cannot be used in expense vouchers and vice versa |
| BR-02.17 | Member DOB cannot be in the future |
| BR-02.18 | Committee membership tenure end_date must be ≥ start_date |
| BR-02.19 | A member marked as "deceased" cannot be assigned to a new committee |
| BR-02.20 | Voucher narration is required (min 3 chars) |

### BR-03: Concurrency & Integrity Rules

| ID | Rule |
|----|------|
| BR-03.1 | Optimistic locking via `version` column on vouchers, families, members, certificates |
| BR-03.2 | Simultaneous voucher creation: idempotency key prevents duplicate; DB unique constraint on voucher number |
| BR-03.3 | Simultaneous same-email registration: DB UNIQUE constraint + application-level check |
| BR-03.4 | Two admins editing same record: last-save wins only if version matches; stale version → 409 Conflict |
| BR-03.5 | Payment success + DB failure: idempotency key allows safe retry |
| BR-03.6 | Network failure mid-transaction: DB transaction rollback; client retries with same idempotency key |

## 1.8 Third-Party Integration List

| Integration | Status | Hook Design |
|-------------|--------|-------------|
| Email (SMTP) | **Designed, not built** | `NotificationService` interface with `send_email(to, subject, body, attachments)` |
| SMS Gateway | **Designed, not built** | `NotificationService.send_sms(to, message)` |
| WhatsApp Business API | **Designed, not built** | `NotificationService.send_whatsapp(to, template, params)` |
| Payment Gateway (UPI) | **Designed, not built** | `PaymentService.initiate(amount, reference, callback_url)` with idempotency key |
| Malware Scanner (ClamAV) | **Designed, not built** | `FileService.scan(file_path) → bool` hook before storing uploads |
| Sentry (Error Tracking) | **Configured, not required** | `sentry-sdk[flask]` — DSN in env var; no-op if not configured |

## 1.9 Failure Scenarios & Handling

| # | Scenario | Expected Behavior |
|---|---------|-------------------|
| FS-01 | Database unavailable | App returns 503 with friendly error page; health check reports unhealthy; no stack trace exposed |
| FS-02 | Login with wrong password (×5) | Account locked for 30 min; generic "invalid credentials" message; audit log entry |
| FS-03 | Expired session during form fill | On submit → redirect to login with flash message; form data lost (client-side draft save as future enhancement) |
| FS-04 | Double-click on submit | Idempotency key rejects duplicate; button disabled client-side on first click; same response returned |
| FS-05 | Concurrent edit conflict | 409 Conflict with message "This record was modified by another user. Please reload and try again." |
| FS-06 | Upload malicious file (exe as jpg) | Magic bytes check rejects; 422 error "Invalid file type" |
| FS-07 | Upload exceeds size limit | 413 Payload Too Large; client-side check before upload |
| FS-08 | Network failure during voucher save | DB transaction rolled back; client can retry with same idempotency key safely |
| FS-09 | PDF generation fails | 500 with specific error code; fallback to HTML preview; log error for admin |
| FS-10 | IDOR attempt (/api/family/999) | Server checks user's sub-committee scope; returns 404 (not 403, to avoid enumeration) |
| FS-11 | SQL injection attempt | Parameterized queries (SQLAlchemy ORM) neutralize; input logged (sanitized) for review |
| FS-12 | XSS attempt in narration | Output escaped by Jinja2 autoescaping; stored as-is but rendered safely |
| FS-13 | CSRF token missing/invalid | 403 Forbidden; form re-rendered with fresh token |
| FS-14 | Backup failure | Backup script exits with non-zero code; cron alert (email hook); health check flag |
| FS-15 | Large report (50k rows) | Paginated; export runs async with progress indicator (v2); timeout after 60s with partial result warning |
| FS-16 | Invalid API parameters | 422 with structured JSON error listing each invalid field |
| FS-17 | Privilege escalation attempt | Server-side role check blocks; returns 403; audit log entry flagged |
| FS-18 | Browser back after submit | POST-Redirect-GET pattern prevents resubmission |
| FS-19 | Deleted referenced record | FK constraint prevents hard delete; soft-delete checked; 409 "Record is in use" |
| FS-20 | Simultaneous registration same email | UNIQUE constraint → first succeeds, second gets 409 "Email already registered" |

## 1.10 Scalability Assumptions

| Dimension | Current | Growth (5 yr) | Design For |
|-----------|---------|---------------|-----------|
| Concurrent users | 5–10 | 20–50 | 50 |
| Sub-committees | 10 | 30 | 50 |
| Families | 2,000 | 10,000 | 50,000 |
| Members | 8,000 | 40,000 | 200,000 |
| Financial transactions/year | 5,000 | 20,000 | 50,000/yr |
| Total transactions (20 yr) | — | — | 1,000,000 |
| Documents (files) | 500 | 5,000 | 50,000 |
| Database size | 50 MB | 500 MB | 5 GB |
| File storage | 1 GB | 10 GB | 50 GB |
| Single server | Yes | Yes | Yes (VPS) |

**Design decisions driven by scale:**
- Indexes on all foreign keys and hot query columns (date, sub_committee_id, family_id, status)
- Dashboard uses aggregate caching (invalidated on write), not live queries
- Reports paginated in UI; exports run in-process (background job queue out of scope for v1 at this scale)
- Connection pooling via SQLAlchemy (pool_size=10, max_overflow=20)
- No read replicas, sharding, or microservices needed at this scale

## 1.11 "Must NOT" List

Users must NOT be able to:

| # | Prohibited Action | Enforcement |
|---|------------------|-------------|
| MN-01 | Access any page or API without authentication (except login, password reset, certificate verify) | Login-required middleware on all routes |
| MN-02 | Access data of sub-committees they are not assigned to | Server-side SC scope filter on every query |
| MN-03 | Escalate their own role or permissions | Role change requires Super Admin; self-edit blocked |
| MN-04 | Delete the last Super Admin account | Business rule check before deactivation/role change |
| MN-05 | Edit or delete audit log entries | No update/delete endpoints; DB user has no DELETE on audit_logs table |
| MN-06 | Access another user's profile or sessions | Ownership check on /profile endpoints |
| MN-07 | Upload executable files or files exceeding size limits | Extension allowlist + magic bytes + size check |
| MN-08 | Enter vouchers in locked financial periods | Period lock check on every voucher write |
| MN-09 | Create negative or zero-amount financial transactions | Validation: amount > 0 |
| MN-10 | Bypass CSRF protection | CSRF token required on all POST/PUT/DELETE |
| MN-11 | Enumerate valid usernames or emails via login/reset responses | Generic messages on all auth endpoints |
| MN-12 | Access the application over plain HTTP in production | HTTP→HTTPS redirect; HSTS header |
| MN-13 | See stack traces or debug information | DEBUG=False in production; generic error pages |
| MN-14 | Directly access uploaded files via URL | Files outside web root; served via permission-checked endpoint |
| MN-15 | Perform actions by manipulating hidden form fields (mass assignment) | Explicit field allowlists on all form/API handlers |
| MN-16 | See beneficiary personal details without proper role | Field-level access control on beneficiary data |
| MN-17 | Print or export data they don't have view access to | Export/print permissions checked server-side |
| MN-18 | Reuse a password reset token | Single-use tokens; marked used after first use |
| MN-19 | Inject HTML/JS into any field that renders in the browser | Jinja2 autoescaping; CSP headers |
| MN-20 | Access API endpoints above their rate limit | Rate limiting: 60 req/min for auth, 300 req/min general |

---

# Phase 2 — System Design

## 2.1 Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        Client (Browser)                      │
│   Semantic HTML5 + CSS (mobile-first) + Vanilla JS           │
│   Jinja2-rendered pages (server-side) + AJAX for dynamic ops │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTPS (TLS 1.2+)
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                     Nginx (Reverse Proxy)                     │
│   Static files, TLS termination, rate limiting, gzip,         │
│   security headers, request size limits                       │
└──────────────────────────┬──────────────────────────────────┘
                           │ Unix Socket / 127.0.0.1:8000
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                  Gunicorn (WSGI Server)                        │
│   4 workers (2×CPU+1), sync workers, timeout 120s             │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                    Flask Application                          │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Application Factory (create_app)                     │    │
│  │  ├── Config (dev / testing / staging / production)    │    │
│  │  ├── Extensions (SQLAlchemy, Migrate, Login, CSRF,   │    │
│  │  │              Limiter, WTForms, Mail stub)          │    │
│  │  ├── Blueprints (one per module)                      │    │
│  │  ├── Middleware (auth, SC scope, audit, error handler)│    │
│  │  └── CLI commands (seed, backup, create-admin)        │    │
│  └──────────────────────────────────────────────────────┘    │
│                                                               │
│  Blueprints:                                                  │
│  ┌────────┬────────┬────────┬──────────┬─────────────────┐   │
│  │  auth  │ admin  │ masters│  mahal   │   accounts      │   │
│  ├────────┼────────┼────────┼──────────┼─────────────────┤   │
│  │contrib │reports │ certs  │kabarsthan│   documents     │   │
│  ├────────┼────────┼────────┼──────────┼─────────────────┤   │
│  │dashboard│profile│settings│  audit   │   api (JSON)    │   │
│  └────────┴────────┴────────┴──────────┴─────────────────┘   │
└──────────────────────────┬──────────────────────────────────┘
                           │ SQLAlchemy ORM (connection pool)
                           ▼
┌──────────────────────────────────────────────────────────────┐
│              MySQL 8.0+ (InnoDB, utf8mb4_unicode_ci)         │
│   FK constraints, indexes, triggers (audit), stored procs    │
│   Daily mysqldump backup via cron                             │
└──────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                    File System                                │
│   /var/mahal-manager/uploads/ (outside web root)              │
│   /var/mahal-manager/backups/ (encrypted)                     │
└──────────────────────────────────────────────────────────────┘
```

### Key Architectural Decisions

| Decision | Rationale |
|----------|-----------|
| Server-side rendering (Jinja2) | Simpler stack for internal tool; no SPA framework overhead; better initial load; SEO irrelevant |
| AJAX for dynamic operations | Form submissions, pagination, search-as-you-type, cascading dropdowns without full page reload |
| Single-process sessions (DB-backed) | No Redis dependency for small scale; Flask-Session with SQLAlchemy backend |
| Blueprints per module | Clean separation; independent development; easy to find code |
| API blueprint for JSON endpoints | AJAX operations use `/api/v1/*` routes returning JSON; pages use view blueprints |
| Application factory pattern | Testability; multiple configs; clean extension initialization |
| Optimistic locking | `version` column avoids heavy DB locks; appropriate for low-concurrency internal tool |

## 2.2 Folder Structure

```
mahal-manager/
├── .env.example                    # Environment variable template
├── .flaskenv                       # Flask CLI config (FLASK_APP, FLASK_ENV)
├── .gitignore
├── .github/
│   └── workflows/
│       ├── ci.yml                  # Lint, test, security scan
│       └── deploy.yml              # Optional CD pipeline
├── Dockerfile
├── docker-compose.yml              # App + MySQL + Nginx
├── Makefile                        # Common commands (run, test, lint, migrate, seed, backup)
├── README.md
├── requirements/
│   ├── base.txt                    # Production dependencies
│   ├── dev.txt                     # Development extras (ruff, pytest, etc.)
│   └── prod.txt                    # Production server (gunicorn)
├── docs/
│   ├── requirements.md
│   ├── permission-matrix.md
│   ├── er-diagram.md
│   ├── api-spec.md
│   ├── threat-model.md
│   ├── deployment.md
│   ├── backup-restore.md
│   └── runbooks/
│       ├── incident-response.md
│       └── data-export-delete.md
├── nginx/
│   ├── nginx.conf
│   └── mahal-manager.conf          # Site config
├── scripts/
│   ├── backup.sh                   # mysqldump + compress + rotate
│   ├── restore.sh                  # Restore from backup
│   ├── deploy.sh                   # Deployment checklist script
│   └── certbot-renew.sh            # Let's Encrypt renewal
├── gunicorn.conf.py
├── config.py                       # Config classes (Dev, Testing, Staging, Prod)
├── wsgi.py                         # WSGI entry point
├── app/
│   ├── __init__.py                 # create_app() factory
│   ├── extensions.py               # db, migrate, login_manager, csrf, limiter, mail
│   ├── constants.py                # Enums, magic numbers, error codes
│   ├── exceptions.py               # Custom exception classes
│   ├── decorators.py               # @permission_required, @sc_scoped, @idempotent
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── pagination.py           # Pagination helper
│   │   ├── export.py               # CSV, Excel, PDF export utilities
│   │   ├── pdf.py                  # WeasyPrint PDF generation
│   │   ├── qr.py                   # QR code generation
│   │   ├── file_validator.py       # Extension + magic bytes validation
│   │   ├── audit.py                # Audit log helper
│   │   ├── security.py             # Password hashing, token generation
│   │   ├── date_helpers.py         # Financial year, period calculations
│   │   └── notification.py         # Notification service interface (hooks)
│   ├── models/
│   │   ├── __init__.py             # Import all models for Alembic
│   │   ├── base.py                 # BaseModel (id, created_at, updated_at, is_deleted, version)
│   │   ├── user.py                 # User, Role, Menu, RolePermission, Session
│   │   ├── master.py               # Designation, Area, Bank, EducationLevel/Category/Spec
│   │   ├── mahal.py                # Mahal, SubCommittee, Family, Member, CommitteeMembership
│   │   ├── donor.py                # Donor, Donation
│   │   ├── beneficiary.py          # Beneficiary, AidRecord
│   │   ├── document.py             # Document
│   │   ├── account.py              # AccountHead, Voucher, BankTransaction, FinancialYear
│   │   ├── contribution.py         # ContributionSchedule, ContributionPayment
│   │   ├── certificate.py          # CertificateType, Certificate
│   │   ├── kabarsthan.py           # BurialRecord, BurialPlot
│   │   ├── audit.py                # AuditLog
│   │   └── setting.py              # Setting
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py         # Login, logout, password reset, MFA
│   │   ├── user_service.py         # User CRUD, role assignment
│   │   ├── family_service.py       # Family/member CRUD
│   │   ├── account_service.py      # Voucher CRUD, bank ledger
│   │   ├── contribution_service.py # Contribution recording, arrears
│   │   ├── certificate_service.py  # Certificate workflow
│   │   ├── report_service.py       # Report data aggregation
│   │   ├── dashboard_service.py    # Dashboard aggregates + caching
│   │   ├── backup_service.py       # Backup trigger
│   │   └── export_service.py       # PDF/Excel/CSV generation
│   ├── blueprints/
│   │   ├── __init__.py
│   │   ├── auth/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py           # login, logout, reset, mfa
│   │   │   ├── forms.py            # WTForms for auth
│   │   │   └── templates/auth/     # login.html, reset.html, mfa.html
│   │   ├── admin/                  # User management
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/admin/
│   │   ├── masters/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/masters/
│   │   ├── mahal/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/mahal/
│   │   ├── accounts/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/accounts/
│   │   ├── contributions/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/contributions/
│   │   ├── reports/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── templates/reports/
│   │   ├── certificates/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/certificates/
│   │   ├── kabarsthan/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/kabarsthan/
│   │   ├── documents/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── templates/documents/
│   │   ├── dashboard/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── templates/dashboard/
│   │   ├── profile/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/profile/
│   │   ├── settings/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   ├── forms.py
│   │   │   └── templates/settings/
│   │   ├── audit/
│   │   │   ├── __init__.py
│   │   │   ├── routes.py
│   │   │   └── templates/audit/
│   │   └── api/
│   │       ├── __init__.py
│   │       └── v1/
│   │           ├── __init__.py
│   │           ├── auth.py
│   │           ├── masters.py
│   │           ├── families.py
│   │           ├── accounts.py
│   │           ├── contributions.py
│   │           ├── certificates.py
│   │           ├── kabarsthan.py
│   │           ├── documents.py
│   │           ├── reports.py
│   │           └── dashboard.py
│   ├── templates/
│   │   ├── base.html               # Master layout (sidebar, topbar, content area)
│   │   ├── components/
│   │   │   ├── sidebar.html
│   │   │   ├── topbar.html
│   │   │   ├── breadcrumb.html
│   │   │   ├── pagination.html
│   │   │   ├── flash_messages.html
│   │   │   ├── confirm_modal.html
│   │   │   ├── empty_state.html
│   │   │   ├── loading_spinner.html
│   │   │   └── data_table.html
│   │   ├── errors/
│   │   │   ├── 400.html
│   │   │   ├── 403.html
│   │   │   ├── 404.html
│   │   │   ├── 500.html
│   │   │   └── 503.html
│   │   └── emails/                  # Email templates (future)
│   │       └── password_reset.html
│   └── static/
│       ├── css/
│       │   ├── main.css             # Core styles (mobile-first)
│       │   ├── components.css       # Reusable UI components
│       │   ├── print.css            # Print styles
│       │   └── themes/
│       │       └── green.css        # Default green theme variables
│       ├── js/
│       │   ├── main.js              # Core utilities, CSRF setup, fetch wrapper
│       │   ├── sidebar.js           # Sidebar toggle, mobile drawer
│       │   ├── forms.js             # Validation, double-submit prevention
│       │   ├── tables.js            # Sort, filter, pagination AJAX
│       │   ├── dropdowns.js         # Cascading dropdown handler
│       │   ├── exports.js           # Export trigger handlers
│       │   └── modules/             # Module-specific JS (if needed)
│       ├── img/
│       │   ├── logo-placeholder.svg
│       │   ├── empty-state.svg
│       │   └── favicon.ico
│       └── fonts/                   # System fonts preferred; fallback here
├── migrations/                      # Flask-Migrate / Alembic
│   ├── alembic.ini
│   ├── env.py
│   └── versions/
├── seeds/
│   ├── seed.py                      # Master seeder script
│   ├── roles_menus.json             # Default roles, menus, permissions
│   ├── designations.json
│   ├── areas.json
│   └── education.json
├── tests/
│   ├── conftest.py                  # Fixtures (app, client, db, auth helpers)
│   ├── factories.py                 # Factory Boy model factories
│   ├── unit/
│   │   ├── test_models.py
│   │   ├── test_services.py
│   │   ├── test_validators.py
│   │   └── test_utils.py
│   ├── integration/
│   │   ├── test_auth.py
│   │   ├── test_family.py
│   │   ├── test_accounts.py
│   │   ├── test_contributions.py
│   │   ├── test_certificates.py
│   │   └── test_permissions.py
│   ├── e2e/
│   │   ├── conftest.py              # Playwright fixtures
│   │   ├── test_login_flow.py
│   │   ├── test_family_flow.py
│   │   ├── test_voucher_flow.py
│   │   ├── test_contribution_flow.py
│   │   ├── test_certificate_flow.py
│   │   └── test_responsive.py
│   ├── security/
│   │   ├── test_idor.py
│   │   ├── test_injection.py
│   │   ├── test_auth_bypass.py
│   │   └── test_file_upload.py
│   └── performance/
│       ├── test_dashboard_query.py
│       └── k6_load_test.js
├── ruff.toml
├── .eslintrc.json
├── .prettierrc
└── pyproject.toml
```

## 2.3 ER Diagrams

### 2.3.1 Core — Users, Roles & Menus

```mermaid
erDiagram
    USERS {
        int id PK
        varchar username UK
        varchar email UK
        varchar password_hash
        varchar full_name
        varchar phone
        varchar avatar_path
        int role_id FK
        boolean is_active
        boolean force_password_reset
        varchar mfa_secret
        boolean mfa_enabled
        datetime last_login
        int failed_login_attempts
        datetime locked_until
        int version
        datetime created_at
        datetime updated_at
        boolean is_deleted
    }
    ROLES {
        int id PK
        varchar name UK
        varchar description
        boolean is_system
        boolean is_active
        datetime created_at
        datetime updated_at
        boolean is_deleted
    }
    MENUS {
        int id PK
        varchar label
        varchar icon
        varchar url
        int parent_id FK
        int sort_order
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    ROLE_PERMISSIONS {
        int id PK
        int role_id FK
        int menu_id FK
        boolean can_view
        boolean can_add
        boolean can_edit
        boolean can_delete
        boolean can_export
        boolean can_print
    }
    USER_SUB_COMMITTEES {
        int id PK
        int user_id FK
        int sub_committee_id FK
    }
    USER_SESSIONS {
        int id PK
        int user_id FK
        varchar session_token UK
        varchar ip_address
        varchar user_agent
        datetime created_at
        datetime expires_at
        boolean is_revoked
    }
    PASSWORD_RESET_TOKENS {
        int id PK
        int user_id FK
        varchar token_hash UK
        datetime expires_at
        boolean is_used
        datetime created_at
    }

    USERS ||--o{ USER_SUB_COMMITTEES : "scoped to"
    USERS }o--|| ROLES : "has"
    ROLES ||--o{ ROLE_PERMISSIONS : "grants"
    MENUS ||--o{ ROLE_PERMISSIONS : "controlled by"
    MENUS ||--o{ MENUS : "parent of"
    USERS ||--o{ USER_SESSIONS : "has"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "requests"
```

### 2.3.2 Masters

```mermaid
erDiagram
    DESIGNATIONS {
        int id PK
        varchar name UK
        int sort_order
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    AREAS {
        int id PK
        varchar name
        varchar ward_number
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    BANKS {
        int id PK
        varchar bank_name
        varchar branch
        varchar account_number
        varchar ifsc_code
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    EDUCATION_LEVELS {
        int id PK
        varchar name UK
        int sort_order
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    EDUCATION_CATEGORIES {
        int id PK
        int level_id FK
        varchar name
        int sort_order
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    EDUCATION_SPECIFICATIONS {
        int id PK
        int category_id FK
        varchar name
        int sort_order
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }

    EDUCATION_LEVELS ||--o{ EDUCATION_CATEGORIES : "has"
    EDUCATION_CATEGORIES ||--o{ EDUCATION_SPECIFICATIONS : "has"
```

### 2.3.3 Mahal — Families, Members, Sub-Committees

```mermaid
erDiagram
    MAHALS {
        int id PK
        varchar name
        text address
        varchar phone
        varchar email
        varchar logo_path
        datetime created_at
        datetime updated_at
    }
    SUB_COMMITTEES {
        int id PK
        int mahal_id FK
        varchar name
        varchar code UK
        enum type "masjid|madrassa|school|association|other"
        text description
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    FAMILIES {
        int id PK
        varchar registration_number UK
        varchar head_name
        text address
        int area_id FK
        varchar ward_number
        varchar house_number
        varchar phone
        varchar email
        boolean is_active
        int version
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    MEMBERS {
        int id PK
        int family_id FK
        varchar name
        varchar relation_to_head
        date date_of_birth
        enum gender "male|female|other"
        enum marital_status "single|married|divorced|widowed"
        int education_spec_id FK
        varchar occupation
        varchar phone
        varchar photo_path
        enum status "active|deceased|migrated"
        int version
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    COMMITTEE_MEMBERSHIPS {
        int id PK
        int member_id FK
        int sub_committee_id FK
        int designation_id FK
        date start_date
        date end_date
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    MAHALS ||--o{ SUB_COMMITTEES : "has"
    FAMILIES }o--|| AREAS : "in"
    FAMILIES ||--o{ MEMBERS : "has"
    MEMBERS }o--o| EDUCATION_SPECIFICATIONS : "studied"
    SUB_COMMITTEES ||--o{ COMMITTEE_MEMBERSHIPS : "includes"
    MEMBERS ||--o{ COMMITTEE_MEMBERSHIPS : "serves in"
    COMMITTEE_MEMBERSHIPS }o--|| DESIGNATIONS : "with"
    SUB_COMMITTEES ||--o{ USER_SUB_COMMITTEES : "accessed by"
```

### 2.3.4 Donors & Beneficiaries

```mermaid
erDiagram
    DONORS {
        int id PK
        varchar name
        varchar contact_phone
        varchar contact_email
        enum donor_type "individual|organization"
        int member_id FK
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    DONATIONS {
        int id PK
        int donor_id FK
        int sub_committee_id FK
        decimal amount
        date donation_date
        varchar purpose
        enum payment_mode "cash|cheque|bank_transfer|upi"
        varchar receipt_number
        text notes
        datetime created_at
    }
    BENEFICIARIES {
        int id PK
        varchar name
        int member_id FK
        int family_id FK
        varchar category
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }
    AID_RECORDS {
        int id PK
        int beneficiary_id FK
        int sub_committee_id FK
        varchar aid_type
        decimal amount
        date aid_date
        int approved_by FK
        enum status "pending|approved|disbursed|rejected"
        text notes
        datetime created_at
        datetime updated_at
    }

    DONORS ||--o{ DONATIONS : "gives"
    DONORS }o--o| MEMBERS : "is"
    BENEFICIARIES }o--o| MEMBERS : "is"
    BENEFICIARIES }o--o| FAMILIES : "from"
    BENEFICIARIES ||--o{ AID_RECORDS : "receives"
    AID_RECORDS }o--|| SUB_COMMITTEES : "from"
    AID_RECORDS }o--|| USERS : "approved by"
    DONATIONS }o--|| SUB_COMMITTEES : "to"
```

### 2.3.5 Accounts & Finance

```mermaid
erDiagram
    FINANCIAL_YEARS {
        int id PK
        varchar label
        date start_date
        date end_date
        boolean is_current
        boolean is_locked
        datetime created_at
        datetime updated_at
    }
    PERIOD_LOCKS {
        int id PK
        int financial_year_id FK
        int year
        int month
        boolean is_locked
        int locked_by FK
        varchar unlock_reason
        datetime created_at
        datetime updated_at
    }
    ACCOUNT_HEADS {
        int id PK
        varchar name
        enum head_type "income|expense"
        int parent_id FK
        int sub_committee_id FK
        boolean is_global
        boolean is_active
        boolean is_deleted
        int sort_order
        datetime created_at
        datetime updated_at
    }
    VOUCHERS {
        int id PK
        varchar voucher_number UK
        enum voucher_type "income|expense"
        int sub_committee_id FK
        int financial_year_id FK
        int account_head_id FK
        date voucher_date
        decimal amount
        enum payment_mode "cash|cheque|bank_transfer|upi"
        int bank_id FK
        text narration
        varchar attachment_path
        varchar idempotency_key UK
        boolean is_cancelled
        varchar cancel_reason
        int cancelled_by FK
        datetime cancelled_at
        int created_by FK
        int version
        datetime created_at
        datetime updated_at
    }
    BANK_TRANSACTIONS {
        int id PK
        int bank_id FK
        int sub_committee_id FK
        int voucher_id FK
        enum transaction_type "deposit|withdrawal"
        decimal amount
        date transaction_date
        decimal running_balance
        text narration
        int created_by FK
        datetime created_at
    }

    VOUCHERS }o--|| SUB_COMMITTEES : "belongs to"
    VOUCHERS }o--|| ACCOUNT_HEADS : "categorized by"
    VOUCHERS }o--|| FINANCIAL_YEARS : "in"
    VOUCHERS }o--o| BANKS : "via"
    VOUCHERS }o--|| USERS : "created by"
    BANK_TRANSACTIONS }o--|| BANKS : "account"
    BANK_TRANSACTIONS }o--o| VOUCHERS : "linked to"
    BANK_TRANSACTIONS }o--|| SUB_COMMITTEES : "belongs to"
    ACCOUNT_HEADS ||--o{ ACCOUNT_HEADS : "parent of"
    ACCOUNT_HEADS }o--o| SUB_COMMITTEES : "scoped to"
    PERIOD_LOCKS }o--|| FINANCIAL_YEARS : "within"
```

### 2.3.6 Contributions

```mermaid
erDiagram
    CONTRIBUTION_SCHEDULES {
        int id PK
        int family_id FK
        int sub_committee_id FK
        enum frequency "monthly|annual|one_time"
        decimal amount
        date start_date
        date end_date
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    CONTRIBUTION_PAYMENTS {
        int id PK
        int schedule_id FK
        int family_id FK
        int sub_committee_id FK
        decimal amount
        date payment_date
        varchar period_label
        date period_start
        date period_end
        enum payment_mode "cash|cheque|bank_transfer|upi"
        varchar receipt_number UK
        varchar idempotency_key UK
        int received_by FK
        text notes
        datetime created_at
    }

    CONTRIBUTION_SCHEDULES }o--|| FAMILIES : "for"
    CONTRIBUTION_SCHEDULES }o--|| SUB_COMMITTEES : "to"
    CONTRIBUTION_SCHEDULES ||--o{ CONTRIBUTION_PAYMENTS : "paid via"
    CONTRIBUTION_PAYMENTS }o--|| FAMILIES : "from"
    CONTRIBUTION_PAYMENTS }o--|| USERS : "received by"
```

### 2.3.7 Certificates

```mermaid
erDiagram
    CERTIFICATE_TYPES {
        int id PK
        varchar name UK
        varchar code UK
        text template_html
        text template_css
        boolean is_active
        datetime created_at
        datetime updated_at
    }
    CERTIFICATES {
        int id PK
        int certificate_type_id FK
        varchar certificate_number UK
        int member_id FK
        int family_id FK
        text data_json
        enum status "draft|approved|issued|revoked"
        int issued_by FK
        int approved_by FK
        datetime issued_at
        datetime approved_at
        varchar qr_code_token UK
        int version
        datetime created_at
        datetime updated_at
    }

    CERTIFICATES }o--|| CERTIFICATE_TYPES : "of type"
    CERTIFICATES }o--|| MEMBERS : "for"
    CERTIFICATES }o--|| FAMILIES : "belongs to"
    CERTIFICATES }o--o| USERS : "issued by"
    CERTIFICATES }o--o| USERS : "approved by"
```

### 2.3.8 Kabarsthan

```mermaid
erDiagram
    BURIAL_PLOTS {
        int id PK
        varchar section
        varchar row_number
        varchar plot_number
        enum status "available|occupied|reserved|maintenance"
        int burial_record_id FK
        text notes
        datetime created_at
        datetime updated_at
    }
    BURIAL_RECORDS {
        int id PK
        varchar deceased_name
        int member_id FK
        int family_id FK
        date date_of_death
        date burial_date
        int age_at_death
        varchar cause_of_death
        int plot_id FK
        varchar certificate_number
        decimal burial_fee
        int voucher_id FK
        text notes
        int created_by FK
        datetime created_at
        datetime updated_at
    }

    BURIAL_RECORDS }o--o| MEMBERS : "is"
    BURIAL_RECORDS }o--o| FAMILIES : "from"
    BURIAL_RECORDS }o--o| BURIAL_PLOTS : "buried at"
    BURIAL_RECORDS }o--o| VOUCHERS : "fee recorded as"
```

### 2.3.9 Documents, Audit Log, Settings

```mermaid
erDiagram
    DOCUMENTS {
        int id PK
        varchar title
        text description
        varchar file_path
        varchar original_filename
        varchar mime_type
        int file_size
        enum entity_type "family|member|sub_committee"
        int entity_id
        int uploaded_by FK
        boolean is_deleted
        datetime created_at
    }
    AUDIT_LOGS {
        bigint id PK
        int user_id FK
        varchar action
        varchar entity_type
        int entity_id
        json old_values
        json new_values
        varchar ip_address
        varchar user_agent
        datetime created_at
    }
    SETTINGS {
        int id PK
        varchar key UK
        text value
        varchar value_type
        varchar description
        int updated_by FK
        datetime created_at
        datetime updated_at
    }

    DOCUMENTS }o--|| USERS : "uploaded by"
    AUDIT_LOGS }o--|| USERS : "performed by"
    SETTINGS }o--o| USERS : "updated by"
```

## 2.4 Database Schema

> [!NOTE]
> All tables include: `id INT AUTO_INCREMENT PRIMARY KEY`, `created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP`, `updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP`. Tables with soft-delete include `is_deleted BOOLEAN NOT NULL DEFAULT FALSE`. Tables with optimistic locking include `version INT NOT NULL DEFAULT 1`. All string columns use `utf8mb4_unicode_ci`. All monetary columns use `DECIMAL(15,2)`.

### Index Strategy

| Table | Indexed Columns | Type |
|-------|----------------|------|
| users | username, email, role_id, is_active | UNIQUE on username, email |
| families | registration_number, area_id, is_deleted | UNIQUE on registration_number |
| members | family_id, status, name, is_deleted | Composite (family_id, is_deleted) |
| vouchers | voucher_number, sub_committee_id, voucher_date, financial_year_id, idempotency_key | UNIQUE on voucher_number, idempotency_key |
| bank_transactions | bank_id, transaction_date, sub_committee_id | Composite (bank_id, transaction_date) |
| contribution_payments | schedule_id, family_id, period_start, receipt_number, idempotency_key | UNIQUE on receipt_number, idempotency_key |
| certificates | certificate_number, certificate_type_id, status, qr_code_token | UNIQUE on certificate_number, qr_code_token |
| burial_records | member_id, burial_date, plot_id | Index on burial_date |
| audit_logs | user_id, entity_type, entity_id, created_at | Composite (entity_type, entity_id) |
| account_heads | sub_committee_id, head_type, parent_id | Composite (sub_committee_id, head_type) |
| documents | entity_type, entity_id | Composite (entity_type, entity_id) |

## 2.5 API Contract

> [!IMPORTANT]
> All API endpoints are prefixed with `/api/v1`. All responses use a standard JSON envelope. Authentication is via session cookie. CSRF token required for all mutating requests.

### Standard Response Format

```json
// Success
{
  "status": "success",
  "data": { ... },
  "meta": { "page": 1, "per_page": 25, "total": 100, "pages": 4 }
}

// Error
{
  "status": "error",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed",
    "details": [
      { "field": "amount", "message": "Must be greater than 0" }
    ]
  }
}
```

### Standard Error Codes

| HTTP Status | Error Code | Usage |
|-------------|-----------|-------|
| 400 | BAD_REQUEST | Malformed request |
| 401 | UNAUTHORIZED | Not authenticated |
| 403 | FORBIDDEN | Authenticated but not authorized |
| 404 | NOT_FOUND | Resource not found (or IDOR attempt) |
| 409 | CONFLICT | Duplicate or version conflict |
| 413 | PAYLOAD_TOO_LARGE | File exceeds size limit |
| 422 | VALIDATION_ERROR | Input validation failed |
| 429 | RATE_LIMITED | Too many requests |
| 500 | INTERNAL_ERROR | Unexpected server error |
| 503 | SERVICE_UNAVAILABLE | Database or dependency down |

### API Endpoints by Module

#### Auth (`/api/v1/auth`)

| Method | Route | Description | Auth | Rate Limit | Success | Key Errors |
|--------|-------|-------------|------|------------|---------|------------|
| POST | /login | Authenticate user | No | 60/min | 200 | 401, 429 |
| POST | /logout | End session | Yes | — | 200 | 401 |
| POST | /password/reset-request | Request password reset | No | 10/min | 200 (always) | 429 |
| POST | /password/reset | Reset password with token | No | 10/min | 200 | 400, 422 |
| POST | /password/change | Change own password | Yes | 10/min | 200 | 401, 422 |
| POST | /mfa/setup | Initialize TOTP setup | Yes | 5/min | 200 | 401 |
| POST | /mfa/verify | Verify TOTP code | Yes | 10/min | 200 | 401, 422 |
| POST | /mfa/disable | Disable MFA | Yes | 5/min | 200 | 401, 422 |

#### User Management (`/api/v1/admin`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /users | List users | R1 | V | 200 | 401, 403 |
| POST | /users | Create user | R1 | A | 201 | 401, 403, 409, 422 |
| GET | /users/:id | Get user | R1 | V | 200 | 401, 403, 404 |
| PUT | /users/:id | Update user | R1 | E | 200 | 401, 403, 404, 409, 422 |
| DELETE | /users/:id | Deactivate user | R1 | D | 200 | 401, 403, 404, 409 |
| GET | /roles | List roles | R1 | V | 200 | 401, 403 |
| POST | /roles | Create role | R1 | A | 201 | 401, 403, 409, 422 |
| PUT | /roles/:id | Update role + permissions | R1 | E | 200 | 401, 403, 404, 409, 422 |
| DELETE | /roles/:id | Delete role | R1 | D | 200 | 401, 403, 404, 409 |
| GET | /menus | List menus (tree) | R1 | V | 200 | 401, 403 |
| POST | /menus | Create menu item | R1 | A | 201 | 401, 403, 422 |
| PUT | /menus/:id | Update menu item | R1 | E | 200 | 401, 403, 404, 422 |
| DELETE | /menus/:id | Delete menu item | R1 | D | 200 | 401, 403, 404, 409 |

#### Masters (`/api/v1/masters`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /designations | List designations | Yes | V | 200 | 401, 403 |
| POST | /designations | Create designation | Yes | A | 201 | 401, 403, 409, 422 |
| PUT | /designations/:id | Update designation | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /designations/:id | Soft-delete designation | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /areas | List areas | Yes | V | 200 | 401, 403 |
| POST | /areas | Create area | Yes | A | 201 | 401, 403, 409, 422 |
| PUT | /areas/:id | Update area | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /areas/:id | Soft-delete area | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /banks | List banks | Yes | V | 200 | 401, 403 |
| POST | /banks | Create bank | Yes | A | 201 | 401, 403, 409, 422 |
| PUT | /banks/:id | Update bank | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /banks/:id | Soft-delete bank | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /education/levels | List education levels | Yes | V | 200 | 401, 403 |
| POST | /education/levels | Create level | Yes | A | 201 | 401, 403, 409, 422 |
| PUT | /education/levels/:id | Update level | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /education/levels/:id | Soft-delete level | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /education/levels/:id/categories | List categories for level | Yes | V | 200 | 401, 403 |
| POST | /education/categories | Create category | Yes | A | 201 | 401, 403, 422 |
| PUT | /education/categories/:id | Update category | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /education/categories/:id | Soft-delete category | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /education/categories/:id/specifications | List specs for category | Yes | V | 200 | 401, 403 |
| POST | /education/specifications | Create specification | Yes | A | 201 | 401, 403, 422 |
| PUT | /education/specifications/:id | Update specification | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /education/specifications/:id | Soft-delete specification | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /members/search | Global member search | Yes | V | 200 | 401, 403 |

#### Mahal (`/api/v1/mahal`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /families | List families (paginated, filtered) | Yes | V | 200 | 401, 403 |
| POST | /families | Create family + members | Yes | A | 201 | 401, 403, 422 |
| GET | /families/:id | Get family with members | Yes | V | 200 | 401, 403, 404 |
| PUT | /families/:id | Update family | Yes | E | 200 | 401, 403, 404, 409, 422 |
| DELETE | /families/:id | Soft-delete family | Yes | D | 200 | 401, 403, 404, 409 |
| POST | /families/:id/restore | Restore soft-deleted family | Yes | D | 200 | 401, 403, 404 |
| POST | /families/:id/members | Add member to family | Yes | A | 201 | 401, 403, 404, 422 |
| PUT | /members/:id | Update member | Yes | E | 200 | 401, 403, 404, 409, 422 |
| DELETE | /members/:id | Soft-delete member | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /sub-committees | List sub-committees | Yes | V | 200 | 401, 403 |
| POST | /sub-committees | Create sub-committee | Yes | A | 201 | 401, 403, 409, 422 |
| PUT | /sub-committees/:id | Update sub-committee | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /sub-committees/:id | Soft-delete sub-committee | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /sub-committees/:id/committee | Get committee members | Yes | V | 200 | 401, 403 |
| POST | /committee-memberships | Add committee member | Yes | A | 201 | 401, 403, 422 |
| PUT | /committee-memberships/:id | Update membership | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /committee-memberships/:id | End membership | Yes | D | 200 | 401, 403, 404 |
| GET | /donors | List donors | Yes | V | 200 | 401, 403 |
| POST | /donors | Create donor | Yes | A | 201 | 401, 403, 422 |
| PUT | /donors/:id | Update donor | Yes | E | 200 | 401, 403, 404, 422 |
| GET | /donors/:id/donations | Get donation history | Yes | V | 200 | 401, 403, 404 |
| POST | /donations | Record donation | Yes | A | 201 | 401, 403, 422 |
| GET | /beneficiaries | List beneficiaries | Yes | V | 200 | 401, 403 |
| POST | /beneficiaries | Create beneficiary | Yes | A | 201 | 401, 403, 422 |
| PUT | /beneficiaries/:id | Update beneficiary | Yes | E | 200 | 401, 403, 404, 422 |
| GET | /beneficiaries/:id/aid | Get aid records | Yes | V | 200 | 401, 403, 404 |
| POST | /aid-records | Record aid | Yes | A | 201 | 401, 403, 422 |
| PUT | /aid-records/:id | Update aid record | Yes | E | 200 | 401, 403, 404, 422 |

#### Accounts (`/api/v1/accounts`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /heads | List account heads (tree) | Yes | V | 200 | 401, 403 |
| POST | /heads | Create account head | Yes | A | 201 | 401, 403, 409, 422 |
| PUT | /heads/:id | Update account head | Yes | E | 200 | 401, 403, 404, 422 |
| DELETE | /heads/:id | Soft-delete account head | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /vouchers | List vouchers (filtered, paginated) | Yes | V | 200 | 401, 403 |
| POST | /vouchers | Create voucher (income/expense) | Yes | A | 201 | 401, 403, 422 |
| PUT | /vouchers/:id | Edit voucher | Yes | E | 200 | 401, 403, 404, 409, 422 |
| POST | /vouchers/:id/cancel | Cancel voucher | Yes | D | 200 | 401, 403, 404, 409 |
| GET | /bank-ledger | Bank ledger (filtered) | Yes | V | 200 | 401, 403 |
| GET | /financial-years | List financial years | Yes | V | 200 | 401, 403 |
| POST | /financial-years | Create financial year | R1 | A | 201 | 401, 403, 409, 422 |
| PUT | /financial-years/:id | Update financial year | R1 | E | 200 | 401, 403, 404, 422 |
| POST | /financial-years/:id/lock | Lock period | R1 | E | 200 | 401, 403, 404 |
| POST | /financial-years/:id/unlock | Unlock period | R1 | E | 200 | 401, 403, 404, 422 |

#### Contributions (`/api/v1/contributions`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /schedules | List contribution schedules | Yes | V | 200 | 401, 403 |
| POST | /schedules | Create schedule | Yes | A | 201 | 401, 403, 422 |
| PUT | /schedules/:id | Update schedule | Yes | E | 200 | 401, 403, 404, 422 |
| GET | /payments | List payments (filtered) | Yes | V | 200 | 401, 403 |
| POST | /payments | Record payment | Yes | A | 201 | 401, 403, 422 |
| GET | /payments/:id/receipt | Download receipt PDF | Yes | P | 200 (PDF) | 401, 403, 404 |
| GET | /arrears | List arrears by family | Yes | V | 200 | 401, 403 |

#### Certificates (`/api/v1/certificates`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /types | List certificate types | Yes | V | 200 | 401, 403 |
| POST | /types | Create certificate type | R1 | A | 201 | 401, 403, 422 |
| PUT | /types/:id | Update certificate type | R1 | E | 200 | 401, 403, 404, 422 |
| GET | /certificates | List certificates (register) | Yes | V | 200 | 401, 403 |
| POST | /certificates | Create certificate (draft) | Yes | A | 201 | 401, 403, 422 |
| PUT | /certificates/:id | Update certificate | Yes | E | 200 | 401, 403, 404, 409, 422 |
| POST | /certificates/:id/approve | Approve certificate | Yes | E | 200 | 401, 403, 404, 409 |
| POST | /certificates/:id/issue | Issue certificate | Yes | E | 200 | 401, 403, 404, 409 |
| POST | /certificates/:id/revoke | Revoke certificate | R1,R2 | D | 200 | 401, 403, 404, 409 |
| GET | /certificates/:id/pdf | Download certificate PDF | Yes | P | 200 (PDF) | 401, 403, 404 |
| GET | /verify/:token | Public: verify certificate by QR | No | — | 200 | 404 |

#### Kabarsthan (`/api/v1/kabarsthan`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /plots | List plots | Yes | V | 200 | 401, 403 |
| POST | /plots | Create plot | Yes | A | 201 | 401, 403, 422 |
| PUT | /plots/:id | Update plot | Yes | E | 200 | 401, 403, 404, 422 |
| GET | /burials | List burial records | Yes | V | 200 | 401, 403 |
| POST | /burials | Record burial | Yes | A | 201 | 401, 403, 422 |
| PUT | /burials/:id | Update burial record | Yes | E | 200 | 401, 403, 404, 422 |

#### Documents (`/api/v1/documents`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /documents | List documents (by entity) | Yes | V | 200 | 401, 403 |
| POST | /documents | Upload document | Yes | A | 201 | 401, 403, 413, 422 |
| GET | /documents/:id/download | Download document | Yes | V | 200 (file) | 401, 403, 404 |
| DELETE | /documents/:id | Soft-delete document | Yes | D | 200 | 401, 403, 404 |

#### Reports (`/api/v1/reports`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /income-expense | Income & Expense statement | Yes | V | 200 | 401, 403 |
| GET | /trial-balance | Trial balance | Yes | V | 200 | 401, 403 |
| GET | /bank-ledger | Bank ledger report | Yes | V | 200 | 401, 403 |
| GET | /contribution-arrears | Contribution arrears | Yes | V | 200 | 401, 403 |
| GET | /family-list | Family/member list | Yes | V | 200 | 401, 403 |
| GET | /donor-report | Donor report | Yes | V | 200 | 401, 403 |
| GET | /beneficiary-report | Beneficiary report | R1,R2,R3 | V | 200 | 401, 403 |
| GET | /committee-statement | Committee-wise statement | Yes | V | 200 | 401, 403 |
| GET | /:type/export | Export any report (format query param) | Yes | X | 200 (file) | 401, 403, 422 |

#### Dashboard (`/api/v1/dashboard`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /consolidated | Consolidated statement data | Yes | V | 200 | 401, 403 |

#### Profile (`/api/v1/profile`)

| Method | Route | Description | Auth | Success | Key Errors |
|--------|-------|-------------|------|---------|------------|
| GET | / | Get own profile | Yes | 200 | 401 |
| PUT | / | Update own profile | Yes | 200 | 401, 422 |
| GET | /sessions | List active sessions | Yes | 200 | 401 |
| DELETE | /sessions/:id | Revoke a session | Yes | 200 | 401, 404 |

#### Settings (`/api/v1/settings`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | / | Get all settings | R1 | V | 200 | 401, 403 |
| PUT | /:key | Update setting | R1 | E | 200 | 401, 403, 404, 422 |
| POST | /logo | Upload mahal logo | R1 | E | 200 | 401, 403, 413, 422 |
| POST | /backup | Trigger backup | R1 | — | 200 | 401, 403, 500 |

#### Audit Log (`/api/v1/audit`)

| Method | Route | Description | Auth | Perm | Success | Key Errors |
|--------|-------|-------------|------|------|---------|------------|
| GET | /logs | List audit logs (filtered, paginated) | R1,R2 | V | 200 | 401, 403 |

#### Health (`/api/v1`)

| Method | Route | Description | Auth | Success | Key Errors |
|--------|-------|-------------|------|---------|------------|
| GET | /health | Health check (DB + disk) | No | 200 | 503 |

## 2.6 Navigation & Page Map

### Sidebar Structure (matches brief, rendered from DB)

```
├── 📊 Dashboard                          /dashboard
├── 📋 Masters
│   ├── Designations                      /masters/designations
│   ├── Area                              /masters/areas
│   ├── Member Search                     /masters/member-search
│   ├── Bank                              /masters/banks
│   └── Education                         /masters/education
├── 🕌 Mahal
│   ├── Add Family                        /mahal/families/add
│   ├── View Family                       /mahal/families
│   ├── Sub Committee                     /mahal/sub-committees
│   ├── Committee Members                 /mahal/committee-members
│   ├── Donors                            /mahal/donors
│   ├── Beneficiaries                     /mahal/beneficiaries
│   └── Documents                         /mahal/documents
├── 💰 Accounts
│   ├── Account Head                      /accounts/heads
│   ├── Income                            /accounts/income
│   ├── Expense                           /accounts/expense
│   ├── Bank Deposit                      /accounts/bank-deposit
│   ├── Bank Withdrawal                   /accounts/bank-withdrawal
│   └── Bank Ledger                       /accounts/bank-ledger
├── 📝 Contribution                       /contributions
├── 📄 Contribution List                  /contributions/list
├── 📈 Reports
│   ├── Income & Expense Statement        /reports/income-expense
│   ├── Trial Balance                     /reports/trial-balance
│   ├── Bank Ledger Report                /reports/bank-ledger
│   ├── Contribution Arrears              /reports/contribution-arrears
│   ├── Family & Member List              /reports/family-list
│   ├── Donor Report                      /reports/donor-report
│   ├── Beneficiary Report                /reports/beneficiary-report
│   └── Committee-wise Statement          /reports/committee-statement
├── 👤 Profile                            /profile
├── ⚙️ Setting                            /settings
├── 👥 User Management
│   ├── Main Menu & Sub Menu              /admin/menus
│   ├── User Role                         /admin/roles
│   └── Add Users                         /admin/users
├── 📜 Issue Certificate
│   ├── Marriage Certificate              /certificates/marriage
│   ├── Residence Certificate             /certificates/residence
│   ├── No-Objection Certificate          /certificates/noc
│   ├── Other Certificate                 /certificates/other
│   └── Certificate Register              /certificates/register
├── ⚰️ Kabarsthan
│   ├── Burial Register                   /kabarsthan/burials
│   └── Plot Management                   /kabarsthan/plots
└── 🚪 Logout                             /auth/logout
```

### Page States (every page must handle)

| State | Implementation |
|-------|---------------|
| **Loading** | Skeleton screen or spinner while fetching data |
| **Empty** | Illustrated empty state with action prompt ("No families yet. Add your first family.") |
| **Data** | Normal data display with pagination |
| **Error** | User-friendly error message with retry option |
| **Forbidden** | 403 page if user navigates to unauthorized page |
| **Not Found** | 404 page for invalid routes or deleted resources |

---

# Phase 3 — Threat Model

## 3.1 Assets

Assets are ranked by sensitivity (Critical > High > Medium).

| # | Asset | Sensitivity | Description |
|---|-------|-------------|-------------|
| A1 | Member PII (names, DOB, phone, address, photos) | **Critical** | Personal data of community members including minors |
| A2 | Beneficiary records (aid type, amount, personal details) | **Critical** | Sensitive social welfare data; disclosure could cause stigma |
| A3 | Financial data (vouchers, bank details, balances) | **Critical** | Organization's financial records; integrity essential |
| A4 | User credentials (password hashes, MFA secrets) | **Critical** | Compromise enables full account takeover |
| A5 | Session tokens | **Critical** | Active session hijacking enables immediate access |
| A6 | Password reset tokens | **Critical** | Enables account takeover if intercepted |
| A7 | Burial records (deceased info, family links) | **High** | Sensitive personal data |
| A8 | Certificates (marriage, residence, NOC) | **High** | Legal documents; forgery risk |
| A9 | Uploaded documents | **High** | May contain personal or legal documents |
| A10 | Donor information | **High** | Privacy of donors; potential for social engineering |
| A11 | Audit logs | **High** | Integrity critical for forensics; must be immutable |
| A12 | Database backups | **Critical** | Contains all above assets in a single file |
| A13 | Application source code | **Medium** | Could reveal vulnerabilities if leaked |
| A14 | Configuration / environment variables | **Critical** | Contains DB credentials, secret keys |
| A15 | Contribution records (family payment history) | **High** | Financial privacy of families |

## 3.2 Threat Actors

| # | Actor | Capability | Motivation | Likelihood |
|---|-------|-----------|------------|------------|
| TA1 | **Disgruntled insider** (staff with valid credentials) | Has legitimate access; knows system internals | Data theft, sabotage, unauthorized data modification | **High** — small org, personal disputes |
| TA2 | **Curious committee member** | Valid low-privilege credentials | Access data beyond their role (other SC data, beneficiary details) | **High** — natural curiosity, social pressure |
| TA3 | **External attacker** (opportunistic) | Automated scanning, known exploits, credential stuffing | Financial data theft, ransomware, general exploitation | **Medium** — small target but internet-exposed |
| TA4 | **External attacker** (targeted) | Advanced techniques, social engineering | Steal PII, financial fraud, reputational damage | **Low** — specific targeting unlikely |
| TA5 | **Former staff** | Knowledge of system, possibly retained credentials | Unauthorized access after departure | **Medium** — if offboarding is not prompt |
| TA6 | **Shared hosting neighbor** | Shared server resources | Lateral movement from compromised co-tenant | **Low–Medium** — depends on hosting isolation |

## 3.3 Entry Points & Attack Surface

```mermaid
flowchart LR
    subgraph Public
        LP["Login Page"]
        PR["Password Reset"]
        CV["Certificate Verify"]
        HC["Health Check"]
    end

    subgraph Authenticated
        WEB["Web UI (all pages)"]
        API["JSON API endpoints"]
        UP["File Upload"]
        DL["File Download"]
        EX["Export (PDF/Excel/CSV)"]
    end

    subgraph Infrastructure
        NGINX["Nginx (port 443/80)"]
        DB["MySQL (port 3306)"]
        FS["File System"]
        BACKUP["Backup Files"]
        SSH["SSH (port 22)"]
        ENV[".env File"]
    end

    LP --> WEB
    LP --> API
    WEB --> UP
    WEB --> DL
    WEB --> EX
    NGINX --> WEB
    NGINX --> API
    WEB --> DB
    API --> DB
    UP --> FS
    DL --> FS
```

| # | Entry Point | Exposure | Assets at Risk |
|---|-------------|----------|----------------|
| EP1 | Login form | Public | A4, A5 (credential stuffing, brute force) |
| EP2 | Password reset | Public | A4, A6 (token interception, user enumeration) |
| EP3 | Certificate verify page | Public | A8 (information disclosure) |
| EP4 | API endpoints (authenticated) | Authenticated | A1–A3, A7, A10, A15 (IDOR, injection, privilege escalation) |
| EP5 | File upload | Authenticated | A9, FS (malicious files, path traversal, DoS via large files) |
| EP6 | File download | Authenticated | A9 (unauthorized access, path traversal) |
| EP7 | Search / filter parameters | Authenticated | A1–A3 (SQL injection, data leak via filter manipulation) |
| EP8 | Export endpoints | Authenticated | A1–A3, A15 (bulk data exfiltration) |
| EP9 | Session cookie | Network | A5 (hijacking, fixation) |
| EP10 | CSRF | Authenticated | All write operations |
| EP11 | Nginx / TLS config | Network | All (MITM if misconfigured) |
| EP12 | MySQL port | Network/Host | All (if exposed to network) |
| EP13 | SSH | Network | Full server compromise |
| EP14 | .env file | Host | A14 (all secrets) |
| EP15 | Backup files | Host/Offsite | A12 (all data) |
| EP16 | Audit log | Authenticated | A11 (if tampered, forensic evidence lost) |

## 3.4 OWASP Top 10 (2021) Mitigations

### A01:2021 — Broken Access Control

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Accessing other users' data (IDOR) | Server-side ownership check on every resource access | `@sc_scoped` decorator; queries always filtered by `user_sub_committees` |
| URL manipulation to bypass role checks | Server-side RBAC on every route | `@permission_required(menu, action)` decorator checks `role_permissions` table |
| Privilege escalation (e.g., user changes own role) | Explicit field allowlist on updates; role changes require Super Admin | `MassAssignmentGuard`: only explicitly permitted fields accepted |
| Direct object reference in URLs | Return 404 (not 403) for resources outside user's scope | Prevents enumeration; can't distinguish "doesn't exist" from "not yours" |
| Missing function-level access control | Blueprint-level middleware + per-route decorators | Every blueprint registers `before_request` auth check |
| Force-browsing to admin pages | Menu visibility AND route protection both driven by permissions | Frontend hides; backend enforces |
| CORS bypass | Strict CORS: only same-origin allowed; no wildcard | `Access-Control-Allow-Origin` set to deployment domain only |

### A02:2021 — Cryptographic Failures

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Weak password hashing | Argon2id with recommended parameters | `argon2-cffi` library; fallback to bcrypt |
| Passwords in logs | Never log password fields | Audit log sanitizer strips `password*` fields |
| Secrets in source code | Environment variables via `.env` + python-dotenv | `.env` in `.gitignore`; `.env.example` has placeholders only |
| Data in transit unencrypted | TLS 1.2+ enforced; HSTS header | Nginx TLS config; `Strict-Transport-Security: max-age=31536000; includeSubDomains` |
| Weak session tokens | Cryptographically random session IDs | Flask default `os.urandom()`; 32-byte minimum |
| Backup files unencrypted | Backup script encrypts with GPG | `gpg --symmetric --cipher-algo AES256` in backup.sh |
| PII in error messages | Generic error messages; no PII in 4xx/5xx bodies | Custom error handlers strip details |

### A03:2021 — Injection

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| SQL injection | Parameterized queries only | SQLAlchemy ORM; raw SQL prohibited by code review rule |
| XSS (stored/reflected) | Context-aware output escaping | Jinja2 autoescaping ON by default; `|e` filter; CSP header |
| Command injection | No shell commands from user input | No `os.system()`, `subprocess.run(shell=True)` with user data |
| Template injection (SSTI) | No user input in `render_template_string()` | Certificate templates rendered via sandboxed Jinja2 with strict context |
| LDAP / XML injection | Not applicable (no LDAP/XML) | N/A |
| Path traversal | Server-generated filenames; `secure_filename()`; path validation | `os.path.realpath()` checked against upload directory |
| HTML injection in PDFs | Certificate template data escaped before rendering | HTML-escape all user-supplied values before WeasyPrint rendering |

### A04:2021 — Insecure Design

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Business logic bypass | Server-side business rules (§1.7) enforced | Service layer validates all rules before DB operations |
| Unlimited resource consumption | Pagination enforced (max 100/page); file size limits; rate limiting | Flask-Limiter; Nginx `client_max_body_size` |
| Missing brute-force protection | Account lockout + rate limiting on auth endpoints | 5 failures → 30-min lock; 60 req/min rate limit on `/auth/*` |
| Certificate forgery | QR code with cryptographic token; server-side verification | UUID4 token; verify endpoint checks DB |
| No financial controls | Period locking; voucher cancellation (not deletion); audit trail | Immutable voucher numbers; locked period check on write |
| Data loss | Daily backups; soft-delete everywhere; FK constraints | `backup.sh` cron; `is_deleted` column; `ON DELETE RESTRICT` |

### A05:2021 — Security Misconfiguration

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Debug mode in production | `DEBUG=False` enforced in production config | `ProductionConfig(DEBUG=False)`; startup check |
| Default credentials | First-boot setup requires password change | `force_password_reset=True` on seed admin |
| Unnecessary features exposed | No admin panels, debuggers, or test endpoints in production | Blueprint registration conditional on config |
| Missing security headers | Full security header set | Nginx config or Flask `after_request` |
| Directory listing | Nginx `autoindex off` | Default nginx behavior; explicitly set |
| Verbose error pages | Custom error handlers for 400, 403, 404, 500, 503 | Flask `errorhandler` decorators; no stack traces |

**Security Headers Configuration:**

```
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'
Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()
X-XSS-Protection: 0
```

### A06:2021 — Vulnerable and Outdated Components

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Known CVEs in dependencies | Pin all dependency versions; regular scans | `pip-audit` in CI; Dependabot enabled on GitHub |
| Outdated Python/MySQL | Document minimum versions; monitor EOL | README specifies Python 3.11+, MySQL 8.0+ |
| Supply chain attack | Hash-verified installs; minimal dependencies | `--require-hashes` in production requirements |

### A07:2021 — Identification and Authentication Failures

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Credential stuffing | Rate limiting + account lockout | 60 req/min on auth; lockout after 5 failures |
| Weak passwords | Strong password policy + common password check | Policy in §FR-01.2; check against top 10k list |
| Session fixation | Regenerate session ID on login | `session.regenerate()` after successful auth |
| Session hijacking | Secure + HttpOnly + SameSite cookies; HTTPS-only | Cookie flags in Flask config |
| Missing MFA | TOTP MFA; mandatory for Super Admin | `pyotp` library; enforced at login for R1 |
| User enumeration | Generic messages on login and password reset | Same message for valid/invalid credentials and emails |
| Inactive sessions | Idle timeout (30 min) + absolute timeout (8 hr) | Server-side session expiry check |

### A08:2021 — Software and Data Integrity Failures

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Unsigned deployments | CI/CD with verified builds; Docker image signing (future) | GitHub Actions CI with pinned action versions |
| Tampered audit logs | Append-only table; DB user lacks DELETE on audit_logs | `GRANT INSERT, SELECT ON audit_logs` |
| Deserialization attacks | No pickle/yaml deserialization of user input; JSON only | Explicit `json.loads()` with schema validation |
| Dependency tampering | Hash verification in pip install | `--require-hashes` flag |

### A09:2021 — Security Logging and Monitoring Failures

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| Undetected breaches | Comprehensive audit log + auth event logging | All CRUD, all auth events logged |
| Missing alerts | Log monitoring for anomalies | Failed login spikes; privilege changes; bulk exports |
| Sensitive data in logs | Log sanitizer strips passwords, tokens, PII | Custom log filter class |
| Log tampering | Log files owned by app user; separate log partition (recommended) | File permissions; log rotation with `logrotate` |
| No incident response | Documented runbook | `docs/runbooks/incident-response.md` |

**Logged Events:**
- All login attempts (success/failure) with IP, user agent
- Password changes and resets
- User creation/deactivation/role changes
- Permission changes
- Voucher creation/edit/cancel
- Certificate status transitions
- Bulk export operations
- Account lockouts
- Session revocations

### A10:2021 — Server-Side Request Forgery (SSRF)

| Threat | Mitigation | Implementation |
|--------|-----------|----------------|
| SSRF via user-supplied URLs | No user-supplied URLs processed server-side in v1 | No URL fetch functionality; future integrations will use allowlists |
| SSRF via file upload | File content validated (magic bytes), not fetched from URL | Upload is multipart form data only; no URL-based upload |

## 3.5 OWASP ASVS v4.0 Mapping (Selected Controls)

> [!NOTE]
> This maps key ASVS requirements to our implementation. Full ASVS L1 self-assessment to be completed during Phase 8 (hardening). Controls marked ✅ are addressed in design; ⚠️ require implementation verification; ❌ are out of scope for v1.

### V1: Architecture, Design and Threat Modeling

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 1.1.1 | Threat model exists | ✅ | This document |
| 1.2.1 | Authentication at a trusted enforcement point | ✅ | Server-side Flask decorators |
| 1.4.1 | Access control at a trusted enforcement point | ✅ | `@permission_required` + `@sc_scoped` |
| 1.5.1 | Input validation at a trusted enforcement point | ✅ | WTForms + service layer validation |
| 1.6.1 | Cryptographic controls at a trusted enforcement point | ✅ | Argon2id hashing; TLS termination at Nginx |
| 1.8.1 | Sensitive data identified and protected | ✅ | Asset classification in §3.1 |
| 1.11.1 | Business logic enforced server-side | ✅ | Service layer (§1.7 rules) |

### V2: Authentication

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 2.1.1 | Password min length 8 chars | ✅ | FR-01.2 |
| 2.1.7 | Breached password check | ✅ | Top 10k common password list |
| 2.2.1 | Anti-automation for auth | ✅ | Rate limiting + lockout |
| 2.3.1 | Session token generated securely | ✅ | `os.urandom()` |
| 2.5.1 | Password change requires current password | ✅ | FR-16.2 |
| 2.7.1 | TOTP-based MFA | ✅ | FR-01.6 |
| 2.8.1 | Session timeout | ✅ | 30-min idle, 8-hr absolute |

### V3: Session Management

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 3.1.1 | Session ID not in URL | ✅ | Cookie-based only |
| 3.2.1 | Session invalidated on logout | ✅ | Server-side session deletion |
| 3.2.3 | Session invalidated on password change | ✅ | All sessions revoked |
| 3.4.1 | Cookie Secure flag | ✅ | Flask config |
| 3.4.2 | Cookie HttpOnly flag | ✅ | Flask config |
| 3.4.3 | Cookie SameSite flag | ✅ | `SameSite=Lax` |

### V4: Access Control

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 4.1.1 | Access control at server side | ✅ | Decorators on every route |
| 4.1.2 | Least privilege | ✅ | Role-based; SC-scoped |
| 4.1.3 | Deny by default | ✅ | `@login_required` on all routes; explicit grants |
| 4.2.1 | IDOR protection | ✅ | Ownership/scope check on every resource |
| 4.3.1 | Admin functions protected | ✅ | R1 role required |

### V5: Validation, Sanitization and Encoding

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 5.1.1 | Input validation on server side | ✅ | WTForms + service layer |
| 5.2.1 | HTML output encoding | ✅ | Jinja2 autoescaping |
| 5.3.1 | SQL injection prevention | ✅ | SQLAlchemy ORM; parameterized queries |
| 5.3.4 | OS command injection prevention | ✅ | No shell commands with user input |
| 5.5.1 | File upload validation | ✅ | Extension + magic bytes + size |

### V7: Error Handling and Logging

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 7.1.1 | Generic error messages to users | ✅ | Custom error handlers |
| 7.1.2 | No stack traces in production | ✅ | DEBUG=False; custom 500 page |
| 7.2.1 | Authentication events logged | ✅ | All auth events to audit log |
| 7.3.1 | No sensitive data in logs | ✅ | Log sanitizer |

### V8: Data Protection

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 8.1.1 | PII identification | ✅ | Asset classification |
| 8.2.1 | Data not cached in responses | ✅ | `Cache-Control: no-store` on sensitive endpoints |
| 8.3.1 | Sensitive data in HTTP body not URL | ✅ | POST for sensitive ops; no PII in query strings |

### V9: Communications

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 9.1.1 | TLS for all connections | ✅ | Nginx TLS 1.2+ |
| 9.1.2 | HSTS header | ✅ | Security headers config |

### V12: File and Resources

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 12.1.1 | File upload size limits | ✅ | 10 MB; Nginx + app-level |
| 12.1.2 | File type validation | ✅ | Extension + magic bytes |
| 12.3.1 | File stored outside web root | ✅ | `/var/mahal-manager/uploads/` |
| 12.3.2 | No user-controlled file paths | ✅ | Server-generated UUID filenames |

### V13: API and Web Service

| ASVS # | Requirement | Status | Implementation |
|--------|-------------|--------|----------------|
| 13.1.1 | API authentication | ✅ | Session cookie on all endpoints |
| 13.2.1 | CSRF protection for state changes | ✅ | CSRF token on all POST/PUT/DELETE |
| 13.4.1 | Rate limiting | ✅ | Flask-Limiter; Nginx limit_req |

---

## Summary of Outstanding Decisions for Review

| # | Question | Proposed Answer | Impact |
|---|---------|-----------------|--------|
| Q1 | Should beneficiary data require explicit consent recording? | Yes — add `consent_date` and `consent_type` to beneficiary record for DPDP Act compliance | Schema change |
| Q2 | Should the email notification hook be built in v1 for password reset? | Yes — at minimum, password reset requires email delivery | Requires SMTP config |
| Q3 | Should certificate templates support Malayalam? | Yes — i18n-ready templates with Unicode support; actual translation is a data task | Template design |
| Q4 | Should there be a data export/delete mechanism for DPDP compliance in v1? | Yes — admin-triggered; marks member as "data-deleted" with anonymized records | Workflow addition |
| Q5 | Is the double-entry-lite approach (single-sided vouchers, no journals) acceptable? | Proposed yes — full double-entry is overkill for a mahal; trial balance derived from aggregation | Financial design |
| Q6 | Should backup encryption be mandatory or optional? | Mandatory for production; optional for development | Deployment config |
| Q7 | Maximum advance contribution payment periods? | 12 months proposed; configurable in Settings | Business rule |
| Q8 | Should deceased member records be permanently anonymizable? | After a configurable retention period (default 10 years), allow anonymization | Data retention policy |

---

> [!IMPORTANT]
> **Next Step:** Please review this plan and confirm or modify the outstanding decisions (Q1–Q8). Once approved, I will proceed to **Phase 4 — Development**, building modules in the order specified in §1.5.

