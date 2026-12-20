# M2 Identity and access

Delivered: sign-in, two-step login (authenticator app), lockout, password reset by email,
forced password change, session list and timeouts, users, roles with a permission grid, and
editable menus. Backend in `backend/modules/identity`, screens at `/login`,
`/forgot-password`, `/reset-password`, `/profile`, `/admin/users`, `/admin/roles`,
`/admin/menus`.

## First account

Run `manage.py createsuperuser`. The account gets the Super Admin role automatically. At its
first sign-in it must set up two-step login before anything else works.

## Rules enforced

| Rule (Phase 1 ref) | Where |
| --- | --- |
| Sign in with username or email; same message for a wrong password and an unknown account; equal hashing time for both (FR-2.1) | `auth.password_login` |
| Sign-in and other signed-out forms need the CSRF token | `api._csrf` (tested with CSRF enforcement on) |
| 12 to 128 characters, common-password and similarity checks, spaces kept as typed (FR-2.2) | Django validators; password bodies are never trimmed |
| Reset link by email, valid 30 minutes, single use, same reply whether or not the email exists, at most 10 requests per IP per hour (FR-2.3) | `auth.request_password_reset`, `tasks.send_password_reset_email` |
| The reset token is made inside the worker (never queued) and sent in the URL fragment, so it does not reach server logs; the page removes it from the address bar | `tasks.py`, `ResetPasswordPage` |
| Two-step login (TOTP, RFC 6238, one step of clock drift, each code usable once) plus 10 single-use recovery codes; required for Super Admin and Mahal Admin; secret encrypted at rest (FR-2.4) | `totp.py`, `auth.check_second_factor`, `core.crypto` |
| 5 wrong codes end the half-finished sign-in; it also expires after 5 minutes | `auth.mfa_login` |
| 5 failures per account in 15 min lock it for 15 min; 20 failures per IP in 15 min throttle that IP (FR-2.5) | `auth._check_limits` (cache counters, counted per typed name so unknown names behave the same) |
| 30 min idle and 12 h absolute timeout; list own sessions; sign out one or all others; all sessions end on password change, deactivation and admin password reset (FR-2.6) | `middleware.SessionGuardMiddleware`, `sessions.py` |
| Users must finish a forced password change or required two-step setup before any other API call works | `SessionGuardMiddleware` gates (403 `password_change_required` / `mfa_setup_required`) |
| One role and a list of sub-committees per user; a user with none sees no sub-committee data unless the role covers all (FR-2.7) | `access.scope_for_user` |
| Nobody can change their own role, sub-committees or active status; only a Super Admin can create, edit or give the role of a Super Admin; the last active Super Admin cannot be demoted or deactivated | `services.update_user`, `set_active` |
| A user manager who is not a Super Admin cannot hand out more than they hold (permissions, all-sub-committee access, field groups) and cannot edit the role they hold | `services._ensure_within_actor`, `_check_editable_role` |
| Roles: create, copy, edit, delete when unused; grid of menu x action; field groups (FR-2.8). The Super Admin role is locked | `services` role functions |
| Menus: labels in both languages, order, active, parent; routes only from a fixed list; built-in menus cannot be deleted or re-pointed (FR-2.9) | `models.ROUTES`, `services` menu functions |
| Profile: own name, phone, language; password; two-step setup, new recovery codes, turn off when not required (FR-2.10) | `/me` endpoints |
| Responses carrying MFA secrets or recovery codes are never stored by the idempotency layer | `IDEMPOTENCY_EXEMPT_PATHS` |
| Sign-ins, failed sign-ins, sign-outs, user, role, permission and menu changes are audited; passwords never appear in the audit log | `core.audit` calls (tested) |

## Default roles (seeded, editable except Super Admin)

Super Admin, Mahal Admin / Secretary, Sub-Committee Treasurer / Secretary, Accountant / Data
Entry, Viewer / Committee Member, with the Phase 1 matrix (`modules/identity/seed.py`).
Closing a financial year stays Super Admin only, as the matrix gives Mahal Admin "lock only".

## Known limits

- The per-IP throttle trusts the `X-Real-IP` header set by nginx. If the app is ever exposed
  without nginx in front, a client could change that header.
- MFA recovery codes are stored as HMAC hashes keyed by `DJANGO_SECRET_KEY`; rotating that key
  makes existing recovery codes stop working (users can generate new ones). MFA secrets use
  `FIELD_ENCRYPTION_KEY`; set it explicitly in production and back it up.
- Email delivery uses Django's mailers (`MAIL_BACKEND=smtp` and `MAIL_*` settings). No
  provider is configured yet; in development emails print to the log.
