import { useQuery } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { API_BASE, ApiError, apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import type { AccountHead, BankAccount, Page } from '../../lib/types';
import { useSubCommittees } from '../accounts/shared';
import { useAreas, useEducationLevels } from '../families/shared';
import { ExportLinks, type Report, ReportTable } from './ReportTable';

type Filter =
  | 'period'
  | 'asOn'
  | 'sc'
  | 'scRequired'
  | 'bank'
  | 'head'
  | 'area'
  | 'status'
  | 'person';

interface Def {
  name: string;
  filters: Filter[];
  people?: 'family' | 'member';
}

const REPORTS: Def[] = [
  { name: 'income-expenditure', filters: ['period', 'sc'] },
  { name: 'receipts-payments', filters: ['period', 'sc'] },
  { name: 'trial-balance', filters: ['asOn', 'sc'] },
  { name: 'cash-book', filters: ['period', 'scRequired'] },
  { name: 'bank-book', filters: ['period', 'bank'] },
  { name: 'head-ledger', filters: ['period', 'head', 'sc'] },
  { name: 'committee-statement', filters: ['period'] },
  { name: 'family-list', filters: ['area', 'status'], people: 'family' },
  { name: 'member-list', filters: ['area', 'status', 'person'], people: 'member' },
];

const STATUSES = {
  family: ['active', 'migrated', 'dissolved'],
  member: ['active', 'deceased', 'migrated'],
} as const;

interface Values {
  date_from: string;
  date_to: string;
  as_on: string;
  sub_committee_id: string;
  bank_account_id: string;
  head_id: string;
  area_id: string;
  status: string;
  gender: string;
  age_min: string;
  age_max: string;
  education_level_id: string;
}

const EMPTY: Values = {
  date_from: '',
  date_to: '',
  as_on: '',
  sub_committee_id: '',
  bank_account_id: '',
  head_id: '',
  area_id: '',
  status: '',
  gender: '',
  age_min: '',
  age_max: '',
  education_level_id: '',
};

const KEYS: Record<Filter, (keyof Values)[]> = {
  period: ['date_from', 'date_to'],
  asOn: ['as_on'],
  sc: ['sub_committee_id'],
  scRequired: ['sub_committee_id'],
  bank: ['bank_account_id'],
  head: ['head_id'],
  area: ['area_id'],
  status: ['status'],
  person: ['gender', 'age_min', 'age_max', 'education_level_id'],
};

function queryString(def: Def, values: Values): string {
  const params = new URLSearchParams();
  for (const f of def.filters) for (const k of KEYS[f]) if (values[k]) params.set(k, values[k]);
  return params.toString();
}

/** FR-10.2: pick a report, set its filters, view it on screen and download it. */
export function ReportsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const available = REPORTS.filter((r) => {
    if (r.people) return can('families', 'view');
    if (r.name === 'bank-book') return can('banks', 'view');
    return true;
  });
  const [name, setName] = useState(available[0]?.name ?? '');
  const [values, setValues] = useState<Values>(EMPTY);
  const [applied, setApplied] = useState<{ name: string; qs: string } | null>(null);
  const def = available.find((r) => r.name === name);
  const has = (f: Filter) => Boolean(def?.filters.includes(f));

  const scs = useSubCommittees();
  const areas = useAreas();
  const levels = useEducationLevels();
  const heads = useQuery({
    queryKey: ['account-heads', false],
    queryFn: () => apiRequest<AccountHead[]>('/account-heads'),
    enabled: has('head'),
  });
  const banks = useQuery({
    queryKey: ['masters', 'bank-accounts', 'options', 'all'],
    queryFn: () => apiRequest<Page<BankAccount>>('/masters/bank-accounts?page_size=100'),
    enabled: has('bank'),
  });

  const report = useQuery({
    queryKey: ['reports', applied?.name, applied?.qs],
    queryFn: () => apiRequest<Report>(`/reports/${applied?.name}?${applied?.qs}`),
    enabled: applied !== null,
    retry: false,
  });
  const err = report.error instanceof ApiError ? report.error : null;
  const fieldErr = (k: keyof Values) => err?.fields[k];
  const canExport = def?.people ? can('families', 'export') : can('reports', 'export');

  const set = (k: keyof Values) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [k]: e.target.value }));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (def) setApplied({ name: def.name, qs: queryString(def, values) });
  };

  if (!def) return null;
  const shown = applied?.name === def.name ? applied : null;

  return (
    <section aria-labelledby="page-title" className="space-y-4">
      <h1 id="page-title" className="text-2xl font-semibold">
        {t('reports.title')}
      </h1>
      <form
        onSubmit={submit}
        className="grid gap-3 rounded-lg border bg-white p-4 sm:grid-cols-2 lg:grid-cols-4"
        aria-label={t('reports.filters')}
      >
        <SelectField
          label={t('reports.report')}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setValues((v) => ({ ...v, status: '' }));
          }}
        >
          {available.map((r) => (
            <option key={r.name} value={r.name}>
              {t(`reports.names.${r.name}`)}
            </option>
          ))}
        </SelectField>
        {has('period') && (
          <>
            <TextField
              type="date"
              label={t('reports.from')}
              value={values.date_from}
              onChange={set('date_from')}
              error={fieldErr('date_from')}
              hint={t('reports.periodHint')}
            />
            <TextField
              type="date"
              label={t('reports.to')}
              value={values.date_to}
              onChange={set('date_to')}
              error={fieldErr('date_to')}
            />
          </>
        )}
        {has('asOn') && (
          <TextField
            type="date"
            label={t('reports.asOn')}
            value={values.as_on}
            onChange={set('as_on')}
            error={fieldErr('as_on')}
            hint={t('reports.asOnHint')}
          />
        )}
        {(has('sc') || has('scRequired')) && (
          <SelectField
            label={t('reports.subCommittee')}
            required={has('scRequired')}
            value={values.sub_committee_id}
            onChange={set('sub_committee_id')}
            error={fieldErr('sub_committee_id')}
          >
            <option value="">{has('scRequired') ? t('reports.choose') : t('reports.allSc')}</option>
            {scs.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </SelectField>
        )}
        {has('bank') && (
          <SelectField
            label={t('reports.bankAccount')}
            required
            value={values.bank_account_id}
            onChange={set('bank_account_id')}
            error={fieldErr('bank_account_id')}
          >
            <option value="">{t('reports.choose')}</option>
            {banks.data?.items.map((b) => (
              <option key={b.id} value={b.id}>
                {`${b.bank_name} ${b.masked_number}`}
              </option>
            ))}
          </SelectField>
        )}
        {has('head') && (
          <SelectField
            label={t('reports.head')}
            required
            value={values.head_id}
            onChange={set('head_id')}
            error={fieldErr('head_id')}
          >
            <option value="">{t('reports.choose')}</option>
            {heads.data?.map((h) => (
              <option key={h.id} value={h.id}>
                {`${h.code} ${h.name}`}
              </option>
            ))}
          </SelectField>
        )}
        {has('area') && (
          <SelectField label={t('reports.area')} value={values.area_id} onChange={set('area_id')}>
            <option value="">{t('reports.allAreas')}</option>
            {areas.data?.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </SelectField>
        )}
        {has('status') && def.people && (
          <SelectField
            label={t('reports.status')}
            value={values.status}
            onChange={set('status')}
            error={fieldErr('status')}
          >
            <option value="">{t('reports.anyStatus')}</option>
            {STATUSES[def.people].map((s) => (
              <option key={s} value={s}>
                {t(`reports.statuses.${s}`)}
              </option>
            ))}
          </SelectField>
        )}
        {has('person') && (
          <>
            <SelectField
              label={t('families.gender')}
              value={values.gender}
              onChange={set('gender')}
              error={fieldErr('gender')}
            >
              <option value="">{t('common.all')}</option>
              <option value="male">{t('families.genders.male')}</option>
              <option value="female">{t('families.genders.female')}</option>
            </SelectField>
            <TextField
              label={t('memberSearch.ageMin')}
              type="number"
              min={0}
              max={130}
              value={values.age_min}
              onChange={set('age_min')}
              error={fieldErr('age_min')}
            />
            <TextField
              label={t('memberSearch.ageMax')}
              type="number"
              min={0}
              max={130}
              value={values.age_max}
              onChange={set('age_max')}
              error={fieldErr('age_max')}
            />
            <SelectField
              label={t('masters.education.levels')}
              value={values.education_level_id}
              onChange={set('education_level_id')}
            >
              <option value="">{t('common.all')}</option>
              {(levels.data ?? []).map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </SelectField>
          </>
        )}
        <div className="flex items-end">
          <Button type="submit">{t('reports.show')}</Button>
        </div>
      </form>

      {shown && report.isFetching && <LoadingState />}
      {shown && err && err.status === 422 && <FormError message={err.message} />}
      {shown && report.isError && err?.status !== 422 && (
        <ErrorState
          message={err?.message}
          requestId={err?.requestId}
          onRetry={() => void report.refetch()}
        />
      )}
      {shown && report.data && !report.isFetching && (
        <>
          {canExport && (
            <ExportLinks
              rowCount={report.data.row_count}
              href={(f) =>
                `${API_BASE}/reports/${shown.name}?${shown.qs}${shown.qs ? '&' : ''}format=${f}`
              }
            />
          )}
          <ReportTable report={report.data} />
        </>
      )}
    </section>
  );
}
