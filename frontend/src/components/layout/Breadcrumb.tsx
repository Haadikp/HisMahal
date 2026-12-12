import { Link, useRouterState } from '@tanstack/react-router';
import { ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { labelOf, trailFor, type MenuNode } from '../../lib/menu';

export function Breadcrumb({ tree }: { tree: MenuNode[] }) {
  const { t, i18n } = useTranslation();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const trail = pathname === '/' ? [] : trailFor(pathname, tree);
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
            <li key={item.code} className="flex items-center gap-1">
              <ChevronRight className="size-4" aria-hidden="true" />
              {last ? (
                <span aria-current="page" className="font-medium text-slate-900">
                  {labelOf(item, i18n.language)}
                </span>
              ) : (
                <span>{labelOf(item, i18n.language)}</span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
