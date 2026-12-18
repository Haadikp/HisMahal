import clsx from 'clsx';
import { useTranslation } from 'react-i18next';

import { formatDate, formatRupees } from '../../lib/format';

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

/** Links that download the same report as CSV, Excel or PDF. */
export function ExportLinks({ href }: { href: (format: string) => string }) {
  const { t } = useTranslation();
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
