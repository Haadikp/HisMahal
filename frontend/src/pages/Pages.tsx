import { Link, useRouterState } from '@tanstack/react-router';
import { useTranslation } from 'react-i18next';

import { EmptyState } from '../components/states/States';
import { useMyMenu } from '../lib/auth';
import { labelOf, PAGE_MODULES, trailFor } from '../lib/menu';

export function DashboardPage() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold">
        {t('nav.dashboard')}
      </h1>
      <EmptyState description={t('states.comingSoon', { module: 'M10' })} />
    </section>
  );
}

/** Placeholder for menu pages whose module is not built yet. */
export function ComingSoonPage() {
  const { t, i18n } = useTranslation();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const menu = useMyMenu();
  const item = trailFor(pathname, menu.data ?? []).at(-1);
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold">
        {item ? labelOf(item, i18n.language) : ''}
      </h1>
      <EmptyState description={t('states.comingSoon', { module: PAGE_MODULES[pathname] ?? '' })} />
    </section>
  );
}

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold">
        {t('states.notFoundTitle')}
      </h1>
      <EmptyState
        description={t('states.notFoundBody')}
        action={
          <Link to="/" className="font-medium text-brand-700 underline">
            {t('states.goHome')}
          </Link>
        }
      />
    </section>
  );
}
