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
