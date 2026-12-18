import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import { mockApi, renderApp } from '../../test/utils';

const EMPTY_REPORT = {
  title: 'Consolidated statement',
  subtitle: '',
  columns: [{ key: 'sub_committee', label: 'Sub-committee', type: 'text' }],
  rows: [],
  row_count: 0,
  totals: null,
  notes: [],
  strong_rows: [],
};

beforeEach(() => {
  mockApi((url) => {
    if (url.startsWith('/api/v1/dashboard')) return { status: 200, body: EMPTY_REPORT };
    if (url.startsWith('/api/v1/financial-years')) return { status: 200, body: [] };
    return { status: 200, body: {} };
  });
});
afterEach(() => vi.unstubAllGlobals());

async function renderAt(path: string) {
  const utils = await renderApp(path);
  await screen.findAllByRole('link', { name: 'Dashboard' });
  return utils;
}

describe('AppShell', () => {
  it('shows the main navigation and breadcrumb', async () => {
    mockApi(() => ({ status: 200, body: { items: [], page: 1, page_size: 25, total: 0 } }));
    await renderAt('/accounts/income');
    const nav = screen.getAllByRole('navigation', { name: 'Main navigation' })[0];
    expect(within(nav).getByRole('link', { name: 'Income' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    const crumb = screen.getByRole('navigation', { name: 'Breadcrumb' });
    expect(within(crumb).getByText('Home')).toBeInTheDocument();
    expect(within(crumb).getByText('Accounts')).toBeInTheDocument();
    expect(within(crumb).getByText('Income')).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('heading', { level: 1, name: 'Income' })).toBeInTheDocument();
  });

  it('opens and closes sub-menus with the keyboard', async () => {
    const user = userEvent.setup();
    await renderAt('/');
    const nav = screen.getAllByRole('navigation', { name: 'Main navigation' })[0];
    const masters = within(nav).getByRole('button', { name: 'Masters' });
    expect(masters).toHaveAttribute('aria-expanded', 'false');
    masters.focus();
    await user.keyboard('{Enter}');
    expect(masters).toHaveAttribute('aria-expanded', 'true');
    expect(within(nav).getByRole('link', { name: 'Area' })).toBeInTheDocument();
  });

  it('opens the mobile drawer', async () => {
    const user = userEvent.setup();
    await renderAt('/');
    await user.click(screen.getByRole('button', { name: 'Open menu' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Close menu' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('shows a not-found page for unknown routes', async () => {
    await renderAt('/does-not-exist');
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });

  it('switches language to Malayalam', async () => {
    const user = userEvent.setup();
    await renderAt('/');
    await user.selectOptions(screen.getByLabelText('Language'), 'ml');
    expect(await screen.findByRole('heading', { level: 1, name: 'ഡാഷ്ബോർഡ്' })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('ഭാഷ'), 'en');
  });

  it('has no detectable accessibility violations', async () => {
    const { container } = await renderAt('/');
    const results = await axe(container);
    expect(results.violations).toEqual([]);
  });
});
