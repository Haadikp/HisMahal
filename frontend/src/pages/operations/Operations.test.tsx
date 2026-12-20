import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { Me } from '../../lib/types';
import { SUPER_ME } from '../../test/fixtures';
import { mockApi, renderApp } from '../../test/utils';
import type { AuditEvent } from './AuditLogPage';
import type { BackupStatus } from './BackupPage';

const event: AuditEvent = {
  id: 7,
  at: '2026-12-18T05:00:00Z',
  actor: 'treas1',
  action: 'update',
  table: 'vouchers',
  record_id: 'v1',
  old_values: { amount: '300.00' },
  new_values: { amount: '450.00' },
  note: 'amount corrected',
  ip: '10.0.0.5',
  request_id: 'req-1',
};

const auditPage = { items: [event], page: 1, page_size: 50, total: 1 };

const MAHAL_ADMIN: Me = {
  ...SUPER_ME,
  is_superuser: false,
  permissions: { dashboard: ['view'], audit_log: ['view'], backup: ['view'] },
};

afterEach(() => vi.unstubAllGlobals());

describe('AuditLogPage', () => {
  it('lists events, shows before and after, and passes axe', async () => {
    const user = userEvent.setup();
    mockApi((url) => {
      if (url === '/api/v1/audit-events/tables') return { status: 200, body: ['vouchers'] };
      return { status: 200, body: auditPage };
    });
    const { container } = await renderApp('/audit-log');
    expect(await screen.findByText('amount corrected')).toBeInTheDocument();
    expect(screen.getByText('18-12-2026 10:30')).toBeInTheDocument(); // India time
    expect((await axe(container)).violations).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Details' }));
    expect(screen.getByText('300.00')).toBeInTheDocument();
    expect(screen.getByText('450.00')).toBeInTheDocument();
  });

  it('sends filters and offers CSV to Super Admin', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) => {
      if (url === '/api/v1/audit-events/tables') return { status: 200, body: ['vouchers'] };
      return { status: 200, body: auditPage };
    });
    await renderApp('/audit-log');
    await screen.findByRole('option', { name: 'vouchers' });
    await user.selectOptions(screen.getByLabelText(/^Table/), 'vouchers');
    await user.type(screen.getByRole('textbox', { name: 'User' }), 'treas1');
    await user.click(screen.getByRole('button', { name: 'Search' }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.url.includes('table=vouchers&') && c.url.includes('user=treas1')),
      ).toBe(true),
    );
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute(
      'href',
      '/api/v1/audit-events/export.csv?user=treas1&table=vouchers',
    );
  });

  it('hides CSV without the export right', async () => {
    mockApi(
      (url) =>
        url === '/api/v1/audit-events/tables'
          ? { status: 200, body: [] }
          : { status: 200, body: auditPage },
      { me: MAHAL_ADMIN },
    );
    await renderApp('/audit-log');
    await screen.findByText('amount corrected');
    expect(screen.queryByRole('link', { name: 'Download CSV' })).not.toBeInTheDocument();
  });
});

const status: BackupStatus = {
  configured: true,
  last: {
    status: 'failed',
    kind: 'nightly',
    started_at: '2026-12-18T20:00:00Z',
    finished_at: '2026-12-18T20:00:05Z',
    database: '',
    database_bytes: 0,
    files_bytes: 0,
    message: 'pg_dump failed',
  },
  last_ok: {
    status: 'ok',
    kind: 'nightly',
    started_at: '2026-12-16T20:00:00Z',
    finished_at: '2026-12-16T20:01:00Z',
    database: 'mahal-20261217-013000.db.age',
    database_bytes: 220565,
    files_bytes: 1024,
    message: 'Backup completed',
  },
  files: [
    {
      tier: 'daily',
      name: 'mahal-20261217-013000.db.age',
      size: 220565,
      modified_at: '2026-12-16T20:01:00Z',
    },
  ],
  pending: 0,
  stale: true,
};

describe('BackupPage', () => {
  it('shows the last runs, warns when stale, and starts a backup', async () => {
    const user = userEvent.setup();
    const calls = mockApi((_url, init) => {
      if (init.method === 'POST') return { status: 202, body: { request_id: 'abc' } };
      return { status: 200, body: status };
    });
    const { container } = await renderApp('/settings/backup');
    expect(await screen.findByRole('alert')).toHaveTextContent('more than 26 hours');
    expect(screen.getByText(/failed \(pg_dump failed\)/)).toBeInTheDocument();
    expect(screen.getByText('215 KB')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Back up now' }));
    const dialog = await screen.findByRole('alertdialog');
    await user.click(within(dialog).getByRole('button', { name: 'Back up now' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true));
    expect(calls.find((c) => c.method === 'POST')?.url).toBe('/api/v1/backups');
  });

  it('does not offer "Back up now" to others', async () => {
    mockApi(() => ({ status: 200, body: { ...status, stale: false } }), { me: MAHAL_ADMIN });
    await renderApp('/settings/backup');
    await screen.findByText('Last good backup');
    expect(screen.queryByRole('button', { name: 'Back up now' })).not.toBeInTheDocument();
  });

  it('explains when backups are not set up', async () => {
    mockApi(() => ({
      status: 200,
      body: { configured: false, last: null, last_ok: null, files: [], pending: 0, stale: false },
    }));
    await renderApp('/settings/backup');
    expect(await screen.findByText('Backups are not set up on this server')).toBeInTheDocument();
  });
});

describe('Legal pages', () => {
  it('shows the privacy notice with the mahal contact, signed out', async () => {
    mockApi(
      () => ({
        status: 200,
        body: {
          name: 'Kottakkal Juma Masjid',
          name_ml: '',
          address: 'Kottakkal',
          pin_code: '676503',
          phone: '+914832700000',
          email: 'office@example.org',
        },
      }),
      { me: null },
    );
    const { container } = await renderApp('/privacy');
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Privacy and cookie notice' }),
    ).toBeInTheDocument();
    expect(await screen.findByText('office@example.org')).toBeInTheDocument();
    expect(screen.getByText(/only the cookies it needs/)).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
  });

  it('links privacy and terms from the sign-in page', async () => {
    mockApi(() => ({ status: 200, body: {} }), { me: null });
    await renderApp('/login');
    expect(await screen.findByRole('link', { name: 'Privacy' })).toHaveAttribute(
      'href',
      '/privacy',
    );
    expect(screen.getByRole('link', { name: 'Terms' })).toHaveAttribute('href', '/terms');
  });
});
