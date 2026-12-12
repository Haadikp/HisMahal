import * as Dialog from '@radix-ui/react-dialog';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import { Outlet } from '@tanstack/react-router';
import clsx from 'clsx';
import { Menu, PanelLeftClose, PanelLeftOpen, UserCircle2, WifiOff, X } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { LANGUAGES } from '../../i18n';
import { MENU } from '../../lib/menu';
import { Breadcrumb } from './Breadcrumb';
import { SidebarNav } from './SidebarNav';
import { useOnline } from './useOnline';

export function AppShell() {
  const { t, i18n } = useTranslation();
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const online = useOnline();

  return (
    <div className="flex min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-white focus:px-4 focus:py-2"
      >
        {t('app.skipToContent')}
      </a>

      {/* Desktop sidebar (1024 px and up) */}
      <aside
        className={clsx(
          'no-print hidden shrink-0 bg-brand-900 text-white lg:block',
          collapsed ? 'lg:hidden' : 'w-64',
        )}
      >
        <div className="flex h-14 items-center px-4 text-lg font-semibold">{t('app.name')}</div>
        <SidebarNav items={MENU} />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-slate-200 bg-white px-3">
          {/* Mobile drawer trigger */}
          <Dialog.Root open={drawerOpen} onOpenChange={setDrawerOpen}>
            <Dialog.Trigger
              className="rounded-md p-2 hover:bg-slate-100 lg:hidden"
              aria-label={t('shell.openMenu')}
            >
              <Menu className="size-5" aria-hidden="true" />
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
              <Dialog.Content className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] overflow-y-auto bg-brand-900 text-white">
                <div className="flex h-14 items-center justify-between px-4">
                  <Dialog.Title className="text-lg font-semibold">{t('app.name')}</Dialog.Title>
                  <Dialog.Close
                    className="rounded-md p-2 hover:bg-brand-800"
                    aria-label={t('shell.closeMenu')}
                  >
                    <X className="size-5" aria-hidden="true" />
                  </Dialog.Close>
                </div>
                <Dialog.Description className="sr-only">{t('nav.main')}</Dialog.Description>
                <SidebarNav items={MENU} onNavigate={() => setDrawerOpen(false)} />
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>

          {/* Desktop collapse toggle */}
          <button
            type="button"
            className="hidden rounded-md p-2 hover:bg-slate-100 lg:inline-flex"
            aria-label={t('shell.toggleMenu')}
            aria-pressed={collapsed}
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? (
              <PanelLeftOpen className="size-5" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="size-5" aria-hidden="true" />
            )}
          </button>

          <span className="truncate font-semibold lg:hidden">{t('app.name')}</span>

          <div className="ml-auto flex items-center gap-2">
            <label className="sr-only" htmlFor="lang-select">
              {t('shell.language')}
            </label>
            <select
              id="lang-select"
              className="min-h-10 rounded-md border border-slate-300 bg-white px-2 text-sm"
              value={i18n.language}
              onChange={(e) => void i18n.changeLanguage(e.target.value)}
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
            <DropdownMenu.Root>
              <DropdownMenu.Trigger
                className="rounded-full p-1 hover:bg-slate-100"
                aria-label={t('shell.userMenu')}
              >
                <UserCircle2 className="size-8 text-slate-600" aria-hidden="true" />
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  align="end"
                  sideOffset={6}
                  className="z-50 min-w-44 rounded-md border border-slate-200 bg-white p-1 shadow-lg"
                >
                  <DropdownMenu.Item asChild>
                    <a
                      href="/profile"
                      className="block rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-slate-100"
                    >
                      {t('nav.profile')}
                    </a>
                  </DropdownMenu.Item>
                  <DropdownMenu.Item className="rounded px-3 py-2 text-sm outline-none data-[highlighted]:bg-slate-100">
                    {t('nav.logout')}
                  </DropdownMenu.Item>
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          </div>
        </header>

        {!online && (
          <div
            role="status"
            className="flex items-center gap-2 bg-amber-100 px-4 py-2 text-sm text-amber-900"
          >
            <WifiOff className="size-4" aria-hidden="true" />
            {t('shell.offline')}
          </div>
        )}

        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-6">
          <Breadcrumb />
          <Outlet />
        </main>
      </div>
    </div>
  );
}
