import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { FormDialog } from '../../components/ui/FormDialog';
import { Pagination } from '../../components/ui/Pagination';
import { useToast } from '../../components/ui/Toast';
import { API_BASE, apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import { formatDateTime } from '../../lib/format';
import type { DataRequest, Page } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';

const KEY = ['data-requests'];

/** FR-4.7: requests are raised from a member's row on the family page and approved here. */
export function DataRequestsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const [status, setStatus] = useState('pending');
  const [page, setPage] = useState(1);
  const [deciding, setDeciding] = useState<{ req: DataRequest; approve: boolean } | null>(null);
  const [note, setNote] = useState('');

  const params = new URLSearchParams({ page: String(page), page_size: '25' });
  if (status) params.set('status', status);
  const list = useQuery({
    queryKey: [...KEY, params.toString()],
    queryFn: () => apiRequest<Page<DataRequest>>(`/data-requests?${params}`),
    placeholderData: keepPreviousData,
  });
  const decide = useApiMutation<Record<string, unknown>, DataRequest>(
    'POST',
    () => `/data-requests/${deciding?.req.id}/${deciding?.approve ? 'approve' : 'reject'}`,
    [KEY],
  );

  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-1 text-2xl font-semibold">
        {t('dataRequests.title')}
      </h1>
      <p className="mb-4 max-w-prose text-sm text-slate-600">{t('dataRequests.intro')}</p>
      <div className="mb-4 max-w-xs">
        <SelectField
          label={t('common.status')}
          value={status}
          onChange={(e) => {
            setPage(1);
            setStatus(e.target.value);
          }}
        >
          <option value="">{t('common.all')}</option>
          {(['pending', 'done', 'rejected'] as const).map((s) => (
            <option key={s} value={s}>
              {t(`dataRequests.statuses.${s}`)}
            </option>
          ))}
        </SelectField>
      </div>
      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState message={list.error.message} onRetry={() => void list.refetch()} />
      ) : list.data.total === 0 ? (
        <EmptyState description={t('dataRequests.empty')} />
      ) : (
        <>
          <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            {list.data.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-start justify-between gap-2 px-4 py-3">
                <div className="min-w-0">
                  <p className="font-medium">
                    {t(`dataRequests.kinds.${r.kind}`)}: {r.member_name} ({r.family_no})
                  </p>
                  <p className="text-sm text-slate-600">
                    {r.reason} · {r.requested_by} · {formatDateTime(r.requested_at)}
                  </p>
                  <p className="text-sm">
                    {t(`dataRequests.statuses.${r.status}`)}
                    {r.decided_by && ` · ${r.decided_by}`}
                    {r.decided_at && ` · ${formatDateTime(r.decided_at)}`}
                    {r.decision_note && ` · ${r.decision_note}`}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {r.status === 'pending' && can('data_requests', 'approve') && (
                    <>
                      <Button
                        variant={r.kind === 'erase' ? 'danger' : 'primary'}
                        aria-label={`${t('dataRequests.approve')} ${r.member_name}`}
                        onClick={() => {
                          decide.reset();
                          setNote('');
                          setDeciding({ req: r, approve: true });
                        }}
                      >
                        {t('dataRequests.approve')}
                      </Button>
                      <Button
                        variant="secondary"
                        aria-label={`${t('dataRequests.reject')} ${r.member_name}`}
                        onClick={() => {
                          decide.reset();
                          setNote('');
                          setDeciding({ req: r, approve: false });
                        }}
                      >
                        {t('dataRequests.reject')}
                      </Button>
                    </>
                  )}
                  {r.kind === 'export' && r.status === 'done' && (
                    <a
                      className="inline-flex min-h-10 items-center rounded-md border border-slate-300 bg-white px-4 text-sm font-medium"
                      href={`${API_BASE}/data-requests/${r.id}/export`}
                    >
                      {t('dataRequests.download')}
                    </a>
                  )}
                  {r.kind === 'export' && r.status === 'done' && (
                    <a
                      className="inline-flex min-h-10 items-center rounded-md border border-slate-300 bg-white px-4 text-sm font-medium"
                      href={`${API_BASE}/data-requests/${r.id}/export?format=pdf`}
                    >
                      {t('dataRequests.downloadPdf')}
                    </a>
                  )}
                </div>
              </li>
            ))}
          </ul>
          <Pagination
            page={list.data.page}
            pageSize={list.data.page_size}
            total={list.data.total}
            onPage={setPage}
          />
        </>
      )}

      <FormDialog
        open={deciding !== null}
        onOpenChange={(o) => !o && setDeciding(null)}
        title={
          deciding
            ? t(deciding.approve ? 'dataRequests.approveTitle' : 'dataRequests.rejectTitle', {
                name: deciding.req.member_name,
              })
            : ''
        }
        submitLabel={t(deciding?.approve ? 'dataRequests.approve' : 'dataRequests.reject')}
        busy={decide.isPending}
        onSubmit={() =>
          decide.mutate(
            { note },
            {
              onSuccess: () => {
                setDeciding(null);
                notify(t('dataRequests.decided'));
              },
            },
          )
        }
      >
        {deciding?.approve && deciding.req.kind === 'erase' && (
          <p
            role="alert"
            className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-900"
          >
            {t('dataRequests.eraseWarning')}
          </p>
        )}
        <FormError message={decide.formError} />
        <TextField
          label={t('dataRequests.note')}
          maxLength={500}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </FormDialog>
    </section>
  );
}
