import * as Collapsible from '@radix-ui/react-collapsible';
import { Link, useRouterState } from '@tanstack/react-router';
import clsx from 'clsx';
import { ChevronDown } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { MenuItem } from '../../lib/menu';

function isActive(item: MenuItem, pathname: string): boolean {
  if (item.path) return item.path === '/' ? pathname === '/' : pathname.startsWith(item.path);
  return (item.children ?? []).some((child) => isActive(child, pathname));
}

const linkClass =
  'flex min-h-10 items-center rounded-md px-3 text-sm text-brand-50 hover:bg-brand-800 aria-[current=page]:bg-brand-600 aria-[current=page]:font-semibold';

function Group({
  item,
  pathname,
  onNavigate,
}: {
  item: MenuItem;
  pathname: string;
  onNavigate?: () => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(isActive(item, pathname));
  return (
    <Collapsible.Root open={open} onOpenChange={setOpen}>
      <Collapsible.Trigger
        className={clsx(linkClass, 'w-full justify-between')}
        aria-label={t(item.labelKey)}
      >
        <span>{t(item.labelKey)}</span>
        <ChevronDown
          aria-hidden="true"
          className={clsx('size-4 transition-transform', open && 'rotate-180')}
        />
      </Collapsible.Trigger>
      <Collapsible.Content>
        <ul className="mt-1 ml-3 space-y-1 border-l border-brand-700 pl-2">
          {item.children?.map((child) => (
            <li key={child.id}>
              <NavLink item={child} pathname={pathname} onNavigate={onNavigate} />
            </li>
          ))}
        </ul>
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

function NavLink({
  item,
  pathname,
  onNavigate,
}: {
  item: MenuItem;
  pathname: string;
  onNavigate?: () => void;
}) {
  const { t } = useTranslation();
  const current = item.path === pathname;
  return (
    <Link
      to={item.path ?? '/'}
      className={linkClass}
      aria-current={current ? 'page' : undefined}
      onClick={onNavigate}
    >
      {t(item.labelKey)}
    </Link>
  );
}

export function SidebarNav({ items, onNavigate }: { items: MenuItem[]; onNavigate?: () => void }) {
  const { t } = useTranslation();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  return (
    <nav aria-label={t('nav.main')} className="p-3">
      <ul className="space-y-1">
        {items.map((item) => (
          <li key={item.id}>
            {item.children ? (
              <Group item={item} pathname={pathname} onNavigate={onNavigate} />
            ) : (
              <NavLink item={item} pathname={pathname} onNavigate={onNavigate} />
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
