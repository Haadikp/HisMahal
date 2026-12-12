import { Link, useRouterState } from '@tanstack/react-router';
import { ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { trailFor } from '../../lib/menu';

export function Breadcrumb() {
  const { t } = useTranslation();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const trail = pathname === '/' ? [] : trailFor(pathname);
  return (
    <nav aria-label={t('shell.breadcrumb')} className="no-print mb-4 text-sm text-slate-600">
      <ol className="flex flex-wrap items-center gap-1">
        <li>
          <Link to="/" className="underline-offset-2 hover:underline">
            {t('nav.home')}
          </Link>
        </li>
        {trail.map((item, index) => {
          const last = index === trail.length - 1;
          return (
            <li key={item.id} className="flex items-center gap-1">
              <ChevronRight className="size-4" aria-hidden="true" />
              {last ? (
                <span aria-current="page" className="font-medium text-slate-900">
                  {t(item.labelKey)}
                </span>
              ) : (
                <span>{t(item.labelKey)}</span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
