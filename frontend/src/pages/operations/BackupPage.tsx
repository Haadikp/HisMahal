import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { FormError } from '../../components/ui/Field';
import { useToast } from '../../components/ui/Toast';
import { ApiError, apiRequest } from '../../lib/api';
import { useMe } from '../../lib/auth';
import { formatDateTime } from '../../lib/format';
import { useApiMutation } from '../../lib/useApiMutation';

interface RunStatus {
  status: 'ok' | 'failed';
  kind: string;
  started_at: string;
  finished_at: string;
  database: string;
  database_bytes: number;
  files_bytes: number;
  message: string;
}

export interface BackupStatus {
  configured: boolean;
  last: RunStatus | null;
  last_ok: RunStatus | null;
  files: { tier: string; name: string; size: number; modified_at: string }[];
  pending: number;
  stale: boolean;
}

const KEY = ['backups'];

function size(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** FR-14.2: when the last backup ran, what is kept, and an on-demand backup (Super Admin). */
export function BackupPage() {
  const { t } = useTranslation();
  const me = useMe();
  const notify = useToast();
  const [confirm, setConfirm] = useState(false);
  const status = useQuery({
    queryKey: KEY,
    queryFn: () => apiRequest<BackupStatus>('/backups'),
    refetchInterval: (q) => ((q.state.data?.pending ?? 0) > 0 ? 15_000 : false),
  });
  const run = useApiMutation<void, { request_id: string }>('POST', '/backups', [KEY]);
  const err = status.error instanceof ApiError ? status.error : null;
  return (
    <section aria-labelledby="page-title" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('backup.title')}
        </h1>
        {me.data?.is_superuser && status.data?.configured && (
          <Button onClick={() => setConfirm(true)} disabled={(status.data?.pending ?? 0) > 0}>
            {t('backup.runNow')}
          </Button>
        )}
      </div>
      <p className="text-sm text-slate-600">{t('backup.intro')}</p>
      {status.isPending && <LoadingState />}
      {status.isError && (
        <ErrorState
          message={err?.message}
          requestId={err?.requestId}
          onRetry={() => void status.refetch()}
        />
      )}
      {status.data && !status.data.configured && (
        <EmptyState title={t('backup.notConfigured')} description={t('backup.notConfiguredBody')} />
      )}
      {status.data?.configured && (
        <>
          <FormError message={run.formError} />
          {status.data.stale && (
            <p role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-red-900">
              {t('backup.stale')}
            </p>
          )}
          {status.data.pending > 0 && (
            <p role="status" className="rounded-md border bg-white p-3">
              {t('backup.pending')}
            </p>
          )}
          <dl className="grid gap-3 rounded-lg border bg-white p-4 sm:grid-cols-2">
            <div>
              <dt className="text-sm text-slate-600">{t('backup.lastOk')}</dt>
              <dd className="font-medium">
                {status.data.last_ok ? formatDateTime(status.data.last_ok.finished_at) : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-slate-600">{t('backup.lastRun')}</dt>
              <dd className="font-medium">
                {status.data.last
                  ? `${formatDateTime(status.data.last.finished_at)}: ${
                      status.data.last.status === 'ok'
                        ? t('backup.ok')
                        : `${t('backup.failed')} (${status.data.last.message})`
                    }`
                  : '—'}
              </dd>
            </div>
          </dl>
          {status.data.files.length === 0 ? (
            <EmptyState description={t('backup.none')} />
          ) : (
            <div className="overflow-x-auto rounded-lg border bg-white">
              <table className="w-full text-sm">
                <caption className="px-3 py-2 text-left font-semibold">{t('backup.kept')}</caption>
                <thead className="bg-slate-50 text-left">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">
                      {t('backup.file')}
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      {t('backup.tier')}
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      {t('backup.when')}
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      {t('backup.size')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {status.data.files.map((f) => (
                    <tr key={`${f.tier}/${f.name}`} className="border-t">
                      <td className="px-3 py-2 font-mono text-xs">{f.name}</td>
                      <td className="px-3 py-2">{t(`backup.tiers.${f.tier}`)}</td>
                      <td className="px-3 py-2">{formatDateTime(f.modified_at)}</td>
                      <td className="px-3 py-2 text-right">{size(f.size)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="text-sm text-slate-600">{t('backup.restoreHint')}</p>
        </>
      )}
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('backup.runNow')}
        description={t('backup.confirm')}
        confirmLabel={t('backup.runNow')}
        tone="primary"
        busy={run.isPending}
        onConfirm={() =>
          run.mutate(undefined, {
            onSuccess: () => {
              setConfirm(false);
              notify(t('backup.requested'));
            },
            onError: () => setConfirm(false),
          })
        }
      />
    </section>
  );
}
