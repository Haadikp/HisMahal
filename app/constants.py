"""Application-wide constants and enumerations."""
import enum


class MemberStatus(str, enum.Enum):
    ACTIVE = "active"
    DECEASED = "deceased"
    MIGRATED = "migrated"


class Gender(str, enum.Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"


class MaritalStatus(str, enum.Enum):
    SINGLE = "single"
    MARRIED = "married"
    DIVORCED = "divorced"
    WIDOWED = "widowed"


class PaymentMode(str, enum.Enum):
    CASH = "cash"
    CHEQUE = "cheque"
    BANK_TRANSFER = "bank_transfer"
    UPI = "upi"


class VoucherType(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"


class CertificateStatus(str, enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    ISSUED = "issued"
    REVOKED = "revoked"


class DonorType(str, enum.Enum):
    INDIVIDUAL = "individual"
    ORGANIZATION = "organization"


class BurialPlotStatus(str, enum.Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    RESERVED = "reserved"
    MAINTENANCE = "maintenance"


class AidStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DISBURSED = "disbursed"
    REJECTED = "rejected"


class SubCommitteeType(str, enum.Enum):
    MASJID = "masjid"
    MADRASSA = "madrassa"
    SCHOOL = "school"
    ASSOCIATION = "association"
    OTHER = "other"


# ── Password policy ──────────────────────────────────────────
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

# ── Pagination ───────────────────────────────────────────────
DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100

# ── Audit actions ────────────────────────────────────────────
ACTION_CREATE = "create"
ACTION_UPDATE = "update"
ACTION_DELETE = "delete"
ACTION_SOFT_DELETE = "soft_delete"
ACTION_RESTORE = "restore"
ACTION_LOGIN = "login"
ACTION_LOGIN_FAILED = "login_failed"
ACTION_LOGOUT = "logout"
ACTION_PASSWORD_CHANGE = "password_change"
ACTION_PASSWORD_RESET = "password_reset"
ACTION_LOCK_ACCOUNT = "lock_account"
ACTION_UNLOCK_ACCOUNT = "unlock_account"
ACTION_APPROVE = "approve"
ACTION_ISSUE = "issue"
ACTION_CANCEL = "cancel"
ACTION_REVOKE = "revoke"
ACTION_EXPORT = "export"

# ── System role names (must match seed data) ─────────────────
ROLE_SUPER_ADMIN = "Super Admin"
ROLE_MAHAL_ADMIN = "Mahal Admin"
ROLE_SC_SECRETARY = "SC Secretary"
ROLE_ACCOUNTANT = "Accountant"
ROLE_VIEWER = "Viewer"

GLOBAL_ROLES = {ROLE_SUPER_ADMIN, ROLE_MAHAL_ADMIN}
