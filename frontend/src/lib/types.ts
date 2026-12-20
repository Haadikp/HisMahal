export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export type SubCommitteeKind = 'masjid' | 'madrassa' | 'school' | 'association' | 'other';

export interface SubCommittee {
  id: string;
  name: string;
  name_ml: string;
  kind: SubCommitteeKind;
  code: string;
  is_active: boolean;
  is_deleted: boolean;
  version: number;
  updated_at: string;
}

export interface MahalProfile {
  name: string;
  name_ml: string;
  registration_no: string;
  address: string;
  pin_code: string;
  phone: string;
  email: string;
  fy_start_month: number;
  amount_lock_days: number | null;
  has_logo: boolean;
  version: number;
}

export interface FinancialYear {
  id: string;
  label: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
  is_closed: boolean;
}

export interface PeriodLock {
  id: number;
  sub_committee_id: string;
  sub_committee_code: string;
  month: string;
  locked_by: string;
  locked_at: string;
  reason: string;
}

export interface NumberingFormat {
  doc_type: 'income' | 'expense' | 'receipt' | 'certificate' | 'family';
  pattern: string;
  example: string;
}

export type Action = 'view' | 'add' | 'edit' | 'delete' | 'export' | 'approve';
export const ACTIONS: Action[] = ['view', 'add', 'edit', 'delete', 'export', 'approve'];

export interface Ref {
  id: string;
  name: string;
  code: string;
}

export interface Me {
  id: string;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  language: 'en' | 'ml';
  is_superuser: boolean;
  role: Ref | null;
  must_reset_password: boolean;
  mfa_enabled: boolean;
  mfa_required: boolean;
  mfa_setup_pending: boolean;
  permissions: Record<string, Action[]>;
  field_groups: string[];
  version: number;
}

export type LoginStep = 'ok' | 'mfa_required' | 'mfa_setup_required' | 'password_change_required';

export interface MfaSetup {
  secret: string;
  otpauth_uri: string;
  qr_svg: string;
}

export interface UserSessionRow {
  id: number;
  ip: string | null;
  user_agent: string;
  created_at: string;
  last_seen_at: string;
  current: boolean;
}

export interface UserRow {
  id: string;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  language: 'en' | 'ml';
  role: Ref | null;
  sub_committees: Ref[];
  is_active: boolean;
  is_superuser: boolean;
  must_reset_password: boolean;
  mfa_enabled: boolean;
  last_login: string | null;
  version: number;
}

export interface Role {
  id: string;
  code: string;
  name: string;
  description: string;
  is_system: boolean;
  all_subcommittees: boolean;
  mfa_required: boolean;
  field_groups: string[];
  user_count: number;
  version: number;
}

export interface RoleDetail extends Role {
  permissions: Record<string, Action[]>;
}

export interface MenuRow {
  id: string;
  code: string;
  parent_id: string | null;
  label_en: string;
  label_ml: string;
  route: string;
  icon: string;
  order: number;
  is_active: boolean;
  is_system: boolean;
  version: number;
}

export interface NamedMaster {
  id: string;
  name: string;
  name_ml: string;
  is_active: boolean;
  is_deleted: boolean;
  version: number;
  updated_at: string;
  ward_no?: number | null;
  order?: number;
  level_id?: string;
  category_id?: string;
}

export type BankAccountType = 'savings' | 'current' | 'fixed' | 'other';

export interface BankAccount {
  id: string;
  sub_committee: { id: string; name: string; code: string };
  bank_name: string;
  branch: string;
  ifsc: string;
  masked_number: string;
  account_type: BankAccountType;
  opening_balance: string;
  opening_date: string | null;
  is_active: boolean;
  is_deleted: boolean;
  version: number;
}

export type FamilyStatus = 'active' | 'migrated' | 'dissolved';
export type MemberStatus = 'active' | 'deceased' | 'migrated';
export type Gender = 'male' | 'female';
export type Marital = 'single' | 'married' | 'widowed' | 'divorced';
export const RELATIONS = [
  'head',
  'spouse',
  'son',
  'daughter',
  'father',
  'mother',
  'brother',
  'sister',
  'grandson',
  'granddaughter',
  'grandfather',
  'grandmother',
  'son_in_law',
  'daughter_in_law',
  'other',
] as const;
export type Relation = (typeof RELATIONS)[number];
export const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'] as const;

export interface EducationRef {
  spec_id: string;
  spec: string;
  category_id: string;
  category: string;
  level_id: string;
  level: string;
}

export interface Member {
  id: string;
  family_id: string;
  name: string;
  relation: Relation;
  gender: Gender;
  dob: string | null;
  age: number | null;
  marital_status: Marital;
  phone: string;
  email: string;
  education: EducationRef | null;
  occupation: string;
  blood_group: string;
  status: MemberStatus;
  status_date: string | null;
  migrated_to: string;
  is_head: boolean;
  is_anonymised: boolean;
  is_deleted: boolean;
  version: number;
}

export interface FamilyListItem {
  id: string;
  family_no: string;
  house_name: string;
  house_no: string;
  area: { id: string; name: string };
  ward_no: number | null;
  head_name: string | null;
  member_count: number;
  phone: string;
  status: FamilyStatus;
  is_deleted: boolean;
}

export interface Family extends FamilyListItem {
  address: string;
  pin_code: string;
  landline: string;
  notes: string;
  version: number;
  created_at: string;
  members: Member[];
}

export interface DuplicateMatch {
  id: string;
  family_no: string;
  house_name: string;
  head_name: string | null;
  reason: string;
}

export interface MemberRow {
  id: string;
  name: string;
  relation: Relation;
  gender: Gender;
  age: number | null;
  phone: string;
  status: MemberStatus;
  is_head: boolean;
  family_id: string;
  family_no: string;
  house_name: string;
  area: string;
  education: string;
}

export interface Consent {
  id: string;
  given_by: { id: string; name: string };
  given_at: string;
  purpose: string;
  covers: { id: string; name: string }[];
  guardian_for: { id: string; name: string }[];
  withdrawn_at: string | null;
  withdrawn_note: string;
}

export interface HistoryRow {
  at: string;
  actor: string | null;
  action: string;
  table: string;
  record_id: string;
  changes: Record<string, unknown> | null;
}

export interface DataRequest {
  id: string;
  member_id: string;
  member_name: string;
  family_no: string;
  kind: 'export' | 'erase';
  status: 'pending' | 'done' | 'rejected';
  reason: string;
  requested_by: string;
  requested_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string;
}

export type Kind = 'income' | 'expense';
export type VoucherMode = 'cash' | 'bank' | 'upi' | 'cheque';

export interface AccountHead {
  id: string;
  parent_id: string | null;
  sub_committee: { id: string; name: string; code: string } | null;
  code: string;
  name: string;
  name_ml: string;
  kind: Kind;
  level: number;
  is_active: boolean;
  is_deleted: boolean;
  version: number;
}

export interface Voucher {
  id: string;
  voucher_type: Kind;
  voucher_no: string;
  voucher_date: string;
  sub_committee: { id: string; name: string; code: string };
  financial_year: string;
  head: { id: string; name: string };
  head_code: string;
  amount: string;
  amount_in_words: string;
  mode: VoucherMode;
  bank_account: { id: string; bank_name: string; masked_number: string } | null;
  reference_no: string;
  party_name: string;
  narration: string;
  status: 'posted' | 'cancelled';
  cancelled_reason: string;
  cancelled_at: string | null;
  created_by: string;
  created_at: string;
  version: number;
  attachments: { id: string; original_name: string; content_type: string; size: number }[];
}

export interface OpeningRow {
  sub_committee: { id: string; name: string; code: string };
  kind: 'cash' | 'bank';
  label: string;
  amount: string;
  opening_date: string | null;
}
