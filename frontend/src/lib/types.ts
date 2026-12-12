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
