import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorState, LoadingState } from '../../components/states/States';
import { SelectField } from '../../components/ui/Field';
import { API_BASE, ApiError, apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import type { FinancialYear } from '../../lib/types';
import { ExportLinks, type Report, ReportTable } from './ReportTable';

// Menu pages are registered from a list, so their paths are typed as plain strings.
const YEARS_PATH: string = '/settings/years';
const REPORTS_PATH: string = '/reports';

/** FR-10.1: income and expense of each sub-committee the user can see, for the previous and
 * current financial year and month. */
export function DashboardPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [fy, setFy] = useState('');
  const years = useQuery({
    queryKey: ['financial-years'],
    queryFn: () => apiRequest<FinancialYear[]>('/financial-years'),
    enabled: can('financial_years', 'view'),
  });
  const query = fy ? `?fy=${fy}` : '';
  const report = useQuery({
    queryKey: ['dashboard', 'consolidated', fy],
    queryFn: () => apiRequest<Report>(`/dashboard/consolidated${query}`),
  });
  const err = report.error instanceof ApiError ? report.error : null;
  const needsYear = err?.fields.fy !== undefined;

  return (
    <section aria-labelledby="page-title" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('nav.dashboard')}
        </h1>
        <div className="flex flex-wrap items-end gap-3">
          {(years.data?.length ?? 0) > 1 && (
            <div className="w-44">
              <SelectField
                label={t('reports.financialYear')}
                value={fy}
                onChange={(e) => setFy(e.target.value)}
              >
                <option value="">{t('reports.currentYear')}</option>
                {years.data?.map((y) => (
                  <option key={y.id} value={y.id}>
                    {y.label}
                  </option>
                ))}
              </SelectField>
            </div>
          )}
          {can('reports', 'export') && report.data && (
            <ExportLinks
              href={(f) => `${API_BASE}/dashboard/consolidated?format=${f}${fy ? `&fy=${fy}` : ''}`}
            />
          )}
        </div>
      </div>
      {report.isPending && <LoadingState />}
      {needsYear && (
        <p role="status" className="rounded-md border bg-white p-4 text-slate-700">
          {t('reports.noYear')}{' '}
          {can('financial_years', 'view') && (
            <Link to={YEARS_PATH} className="font-medium text-brand-700 underline">
              {t('reports.addYear')}
            </Link>
          )}
        </p>
      )}
      {report.isError && !needsYear && (
        <ErrorState
          message={err?.message}
          requestId={err?.requestId}
          onRetry={() => void report.refetch()}
        />
      )}
      {report.data && <ReportTable report={report.data} />}
      {can('reports', 'view') && (
        <p className="text-sm">
          <Link to={REPORTS_PATH} className="font-medium text-brand-700 underline">
            {t('reports.moreReports')}
          </Link>
        </p>
      )}
    </section>
  );
}
