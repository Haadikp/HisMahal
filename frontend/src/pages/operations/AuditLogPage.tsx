import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { SelectField, TextField } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { API_BASE, ApiError, apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import { formatDateTime } from '../../lib/format';
import type { Page } from '../../lib/types';

export interface AuditEvent {
  id: number;
  at: string;
  actor: string;
  action: string;
  table: string;
  record_id: string;
  old_values: Record<string, unknown> | null;
  new_values: Record<string, unknown> | null;
  note: string;
  ip: string | null;
  request_id: string;
}

const ACTIONS = [
  'create',
  'update',
  'delete',
  'restore',
  'approve',
  'cancel',
  'lock',
  'unlock',
  'login',
  'login_failed',
  'logout',
  'export',
  'other',
];

interface Filters {
  user: string;
  table: string;
  record_id: string;
  action: string;
  date_from: string;
  date_to: string;
  q: string;
}

const EMPTY: Filters = {
  user: '',
  table: '',
  record_id: '',
  action: '',
  date_from: '',
  date_to: '',
  q: '',
};

function Values({ label, values }: { label: string; values: Record<string, unknown> | null }) {
  if (!values || Object.keys(values).length === 0) return null;
  return (
    <div>
      <p className="font-medium">{label}</p>
      <dl className="grid grid-cols-[max-content_1fr] gap-x-3 text-sm">
        {Object.entries(values).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-600">{k}</dt>
            <dd className="break-all">{typeof v === 'string' ? v : JSON.stringify(v)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** FR-14.1: who did what, when. Read-only; nobody can change the log. */
export function AuditLogPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [form, setForm] = useState<Filters>(EMPTY);
  const [applied, setApplied] = useState<Filters>(EMPTY);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<number | null>(null);

  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(applied)) if (v.trim()) params.set(k, v.trim());
  const filterQs = params.toString();
  params.set('page', String(page));
  params.set('page_size', '50');

  const tables = useQuery({
    queryKey: ['audit-events', 'tables'],
    queryFn: () => apiRequest<string[]>('/audit-events/tables'),
  });
  const list = useQuery({
    queryKey: ['audit-events', params.toString()],
    queryFn: () => apiRequest<Page<AuditEvent>>(`/audit-events?${params.toString()}`),
    placeholderData: keepPreviousData,
  });
  const err = list.error instanceof ApiError ? list.error : null;

  const set = (k: keyof Filters) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setApplied(form);
  };

  return (
    <section aria-labelledby="page-title" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('audit.title')}
        </h1>
        {can('audit_log', 'export') && (
          <a
            href={`${API_BASE}/audit-events/export.csv${filterQs ? `?${filterQs}` : ''}`}
            className="inline-flex min-h-10 items-center rounded-md border border-slate-300 bg-white px-3 text-sm font-medium hover:bg-slate-50"
          >
            {t('audit.export')}
          </a>
        )}
      </div>
      <p className="text-sm text-slate-600">{t('audit.intro')}</p>
      <form
        onSubmit={submit}
        aria-label={t('audit.filters')}
        className="grid gap-3 rounded-lg border bg-white p-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        <TextField label={t('audit.user')} value={form.user} onChange={set('user')} />
        <SelectField label={t('audit.module')} value={form.table} onChange={set('table')}>
          <option value="">{t('audit.any')}</option>
          {tables.data?.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </SelectField>
        <SelectField label={t('audit.action')} value={form.action} onChange={set('action')}>
          <option value="">{t('audit.any')}</option>
          {ACTIONS.map((a) => (
            <option key={a} value={a}>
              {t(`audit.actions.${a}`)}
            </option>
          ))}
        </SelectField>
        <TextField label={t('audit.record')} value={form.record_id} onChange={set('record_id')} />
        <TextField
          type="date"
          label={t('audit.from')}
          value={form.date_from}
          onChange={set('date_from')}
        />
        <TextField
          type="date"
          label={t('audit.to')}
          value={form.date_to}
          onChange={set('date_to')}
        />
        <TextField label={t('audit.note')} value={form.q} onChange={set('q')} />
        <div className="flex items-end">
          <Button type="submit">{t('audit.search')}</Button>
        </div>
      </form>

      {list.isPending && <LoadingState />}
      {list.isError && (
        <ErrorState
          message={err?.message}
          requestId={err?.requestId}
          onRetry={() => void list.refetch()}
        />
      )}
      {list.data && list.data.items.length === 0 && <EmptyState description={t('audit.empty')} />}
      {list.data && list.data.items.length > 0 && (
        <>
          <div className="overflow-x-auto rounded-lg border bg-white">
            <table className="w-full text-sm">
              <caption className="sr-only">{t('audit.title')}</caption>
              <thead className="bg-slate-50 text-left">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">
                    {t('audit.when')}
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    {t('audit.user')}
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    {t('audit.action')}
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    {t('audit.module')}
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    {t('audit.note')}
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    <span className="sr-only">{t('audit.details')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((e) => (
                  <AuditRow
                    key={e.id}
                    e={e}
                    open={open === e.id}
                    onToggle={() => setOpen(open === e.id ? null : e.id)}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={list.data.page}
            pageSize={list.data.page_size}
            total={list.data.total}
            onPage={setPage}
          />
        </>
      )}
    </section>
  );
}

function AuditRow({ e, open, onToggle }: { e: AuditEvent; open: boolean; onToggle: () => void }) {
  const { t } = useTranslation();
  const hasDetails = Boolean(e.old_values || e.new_values || e.record_id || e.ip);
  return (
    <>
      <tr className="border-t align-top">
        <td className="px-3 py-2 whitespace-nowrap">{formatDateTime(e.at)}</td>
        <td className="px-3 py-2">{e.actor || t('audit.system')}</td>
        <td className="px-3 py-2">{t(`audit.actions.${e.action}`, { defaultValue: e.action })}</td>
        <td className="px-3 py-2">{e.table}</td>
        <td className="px-3 py-2">{e.note}</td>
        <td className="px-3 py-2 text-right">
          {hasDetails && (
            <Button variant="ghost" aria-expanded={open} onClick={onToggle}>
              {open ? t('audit.hide') : t('audit.show')}
            </Button>
          )}
        </td>
      </tr>
      {open && (
        <tr className="bg-slate-50">
          <td colSpan={6} className="space-y-2 px-3 py-3">
            <p className="text-sm text-slate-700">
              {t('audit.record')}: {e.record_id || '—'} · IP: {e.ip || '—'} · {t('audit.requestId')}
              : {e.request_id || '—'}
            </p>
            <div className="grid gap-4 md:grid-cols-2">
              <Values label={t('audit.before')} values={e.old_values} />
              <Values label={t('audit.after')} values={e.new_values} />
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
