import * as Collapsible from '@radix-ui/react-collapsible';
import { Link, useRouterState } from '@tanstack/react-router';
import clsx from 'clsx';
import { ChevronDown } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { labelOf, type MenuNode } from '../../lib/menu';

function isActive(item: MenuNode, pathname: string): boolean {
  if (item.route) return item.route === '/' ? pathname === '/' : pathname.startsWith(item.route);
  return item.children.some((child) => isActive(child, pathname));
}

const linkClass =
  'flex min-h-10 items-center rounded-md px-3 text-sm text-brand-50 hover:bg-brand-800 aria-[current=page]:bg-brand-600 aria-[current=page]:font-semibold';

function Group({
  item,
  pathname,
  onNavigate,
}: {
  item: MenuNode;
  pathname: string;
  onNavigate?: () => void;
}) {
  const { i18n } = useTranslation();
  const label = labelOf(item, i18n.language);
  const [open, setOpen] = useState(isActive(item, pathname));
  return (
    <Collapsible.Root open={open} onOpenChange={setOpen}>
      <Collapsible.Trigger className={clsx(linkClass, 'w-full justify-between')} aria-label={label}>
        <span>{label}</span>
        <ChevronDown
          aria-hidden="true"
          className={clsx('size-4 transition-transform', open && 'rotate-180')}
        />
      </Collapsible.Trigger>
      <Collapsible.Content>
        <ul className="mt-1 ml-3 space-y-1 border-l border-brand-700 pl-2">
          {item.children.map((child) => (
            <li key={child.code}>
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
  item: MenuNode;
  pathname: string;
  onNavigate?: () => void;
}) {
  const { i18n } = useTranslation();
  const current = item.route === pathname;
  return (
    <Link
      to={item.route || '/'}
      className={linkClass}
      aria-current={current ? 'page' : undefined}
      onClick={onNavigate}
    >
      {labelOf(item, i18n.language)}
    </Link>
  );
}

export function SidebarNav({ items, onNavigate }: { items: MenuNode[]; onNavigate?: () => void }) {
  const { t } = useTranslation();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  return (
    <nav aria-label={t('nav.main')} className="p-3">
      <ul className="space-y-1">
        {items.map((item) => (
          <li key={item.code}>
            {!item.route ? (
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
