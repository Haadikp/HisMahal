import { useMutation, useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { useTranslation } from 'react-i18next';

import { Button } from '../../components/ui/Button';
import { FormError } from '../../components/ui/Field';
import { API_BASE, ApiError, apiRequest } from '../../lib/api';
import { formatDate, formatRupees } from '../../lib/format';

/** Downloads larger than this are built in the background (FR-10.4); PDFs are refused. */
export const MAX_SYNC_ROWS = 5000;

export interface ReportColumn {
  key: string;
  label: string;
  type: 'text' | 'money' | 'date' | 'int';
}

export type Cell = string | number | null;

export interface Report {
  title: string;
  subtitle: string;
  columns: ReportColumn[];
  rows: Record<string, Cell>[];
  row_count: number;
  totals: Record<string, Cell> | null;
  notes: string[];
  strong_rows: number[];
}

function show(value: Cell | undefined, col: ReportColumn): string {
  if (value === null || value === undefined || value === '') return '';
  if (col.type === 'money') return formatRupees(value);
  if (col.type === 'date') return formatDate(String(value));
  return String(value);
}

const numeric = (c: ReportColumn) => c.type === 'money' || c.type === 'int';

/** A report from the server, shown as one table. Leading spaces in text indent sub-rows. */
export function ReportTable({ report, caption }: { report: Report; caption?: string }) {
  const { t } = useTranslation();
  const strong = new Set(report.strong_rows);
  return (
    <div className="overflow-x-auto rounded-lg border bg-white">
      <table className="w-full text-sm">
        <caption className="px-3 py-2 text-left">
          <span className="block font-semibold">{caption ?? report.title}</span>
          {report.subtitle && <span className="text-slate-600">{report.subtitle}</span>}
        </caption>
        <thead className="bg-slate-50">
          <tr>
            {report.columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={clsx('px-3 py-2 font-medium', numeric(c) ? 'text-right' : 'text-left')}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {report.rows.length === 0 && (
            <tr>
              <td colSpan={report.columns.length} className="px-3 py-6 text-center text-slate-600">
                {t('reports.noRows')}
              </td>
            </tr>
          )}
          {report.rows.map((r, i) => (
            <tr key={i} className={clsx('border-t', strong.has(i) && 'bg-slate-50 font-semibold')}>
              {report.columns.map((c) => {
                const raw = r[c.key];
                const text = show(raw, c);
                const indent = typeof raw === 'string' ? raw.length - raw.trimStart().length : 0;
                return (
                  <td
                    key={c.key}
                    className={clsx(
                      'px-3 py-1.5',
                      numeric(c) ? 'text-right tabular-nums' : 'text-left',
                    )}
                    style={indent ? { paddingLeft: `${0.75 + indent * 0.25}rem` } : undefined}
                  >
                    {text.trimStart()}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
        {report.totals && (
          <tfoot>
            <tr className="border-t-2 font-semibold">
              {report.columns.map((c) => (
                <td
                  key={c.key}
                  className={clsx(
                    'px-3 py-2',
                    numeric(c) ? 'text-right tabular-nums' : 'text-left',
                  )}
                >
                  {show(report.totals?.[c.key], c)}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
      {report.notes.map((n) => (
        <p key={n} role="note" className="px-3 py-2 text-sm text-amber-800">
          {n}
        </p>
      ))}
    </div>
  );
}

interface Job {
  id: string;
  status: 'queued' | 'running' | 'done' | 'failed';
  row_count: number;
  error: string;
}

/** CSV or Excel over 5,000 rows: ask the server to build it, wait, then offer the file. */
function BackgroundExport({ href }: { href: (format: string) => string }) {
  const { t } = useTranslation();
  const start = useMutation<Job, ApiError, string>({
    mutationFn: (format) => apiRequest<Job>(href(format).replace(API_BASE, '')),
  });
  const job = useQuery({
    queryKey: ['report-jobs', start.data?.id],
    queryFn: () => apiRequest<Job>(`/report-jobs/${start.data?.id}`),
    enabled: Boolean(start.data),
    refetchInterval: (q) =>
      q.state.data?.status === 'done' || q.state.data?.status === 'failed' ? false : 3000,
  });
  const state = job.data ?? start.data;
  return (
    <div className="space-y-2">
      <p className="text-sm text-slate-700">{t('reports.bigReport')}</p>
      <div className="flex flex-wrap gap-2" role="group" aria-label={t('reports.download')}>
        <Button
          variant="secondary"
          onClick={() => start.mutate('csv')}
          disabled={
            start.isPending ||
            (state !== undefined && state.status !== 'done' && state.status !== 'failed')
          }
        >
          {t('reports.prepareCsv')}
        </Button>
        <Button
          variant="secondary"
          onClick={() => start.mutate('xlsx')}
          disabled={
            start.isPending ||
            (state !== undefined && state.status !== 'done' && state.status !== 'failed')
          }
        >
          {t('reports.prepareExcel')}
        </Button>
      </div>
      <FormError message={start.error?.message} />
      <div aria-live="polite">
        {state && (state.status === 'queued' || state.status === 'running') && (
          <p className="text-sm">{t('reports.preparing')}</p>
        )}
        {state?.status === 'done' && (
          <a
            href={`${API_BASE}/report-jobs/${state.id}/download`}
            className="font-medium text-brand-700 underline"
          >
            {t('reports.ready', { count: state.row_count })}
          </a>
        )}
        {state?.status === 'failed' && (
          <FormError message={state.error || t('reports.jobFailed')} />
        )}
      </div>
    </div>
  );
}

/** Links that download the same report as CSV, Excel or PDF. */
export function ExportLinks({
  href,
  rowCount = 0,
}: {
  href: (format: string) => string;
  rowCount?: number;
}) {
  const { t } = useTranslation();
  if (rowCount > MAX_SYNC_ROWS) return <BackgroundExport href={href} />;
  const formats: [string, string][] = [
    ['csv', t('reports.csv')],
    ['xlsx', t('reports.excel')],
    ['pdf', t('reports.pdf')],
  ];
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label={t('reports.download')}>
      {formats.map(([f, label]) => (
        <a
          key={f}
          href={href(f)}
          className="inline-flex min-h-10 items-center rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-800 hover:bg-slate-50"
        >
          {label}
        </a>
      ))}
    </div>
  );
}
