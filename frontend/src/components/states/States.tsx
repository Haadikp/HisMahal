import { AlertTriangle, Inbox, Loader2 } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { Button } from '../ui/Button';

export function LoadingState({ label }: { label?: string }) {
  const { t } = useTranslation();
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-3 p-8 text-slate-600">
      <Loader2 className="size-5 animate-spin" aria-hidden="true" />
      <span>{label ?? t('states.loading')}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title?: string;
  description?: ReactNode;
  action?: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center">
      <Inbox className="size-10 text-slate-400" aria-hidden="true" />
      <h2 className="text-lg font-semibold">{title ?? t('states.emptyTitle')}</h2>
      {description && <p className="max-w-prose text-slate-600">{description}</p>}
      {action}
    </div>
  );
}

export function ErrorState({
  message,
  requestId,
  onRetry,
}: {
  message?: string;
  requestId?: string;
  onRetry?: () => void;
}) {
  const { t } = useTranslation();
  return (
    <div
      role="alert"
      className="flex flex-col items-center gap-3 rounded-lg border border-red-200 bg-red-50 p-10 text-center"
    >
      <AlertTriangle className="size-10 text-red-700" aria-hidden="true" />
      <h2 className="text-lg font-semibold text-red-900">{t('states.errorTitle')}</h2>
      {message && <p className="max-w-prose text-red-900">{message}</p>}
      {requestId && <p className="text-xs text-red-800">Ref: {requestId}</p>}
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          {t('states.retry')}
        </Button>
      )}
    </div>
  );
}
