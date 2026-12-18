import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { Me } from '../../lib/types';
import { SUPER_ME } from '../../test/fixtures';
import { mockApi, page, renderApp } from '../../test/utils';
import type { Report } from './ReportTable';

const consolidated: Report = {
  title: 'Consolidated statement',
  subtitle: 'Financial year 2026-27',
  columns: [
    { key: 'sub_committee', label: 'Sub-committee', type: 'text' },
    { key: 'cy_i', label: 'Current year 2026-27: Income', type: 'money' },
    { key: 'cy_e', label: 'Current year 2026-27: Expense', type: 'money' },
  ],
  rows: [{ sub_committee: 'Juma Masjid', cy_i: '125000.50', cy_e: '4000.00' }],
  row_count: 1,
  totals: { sub_committee: 'Total', cy_i: '125000.50', cy_e: '4000.00' },
  notes: [],
  strong_rows: [],
};

const incomeExpense: Report = {
  title: 'Income and expenditure statement',
  subtitle: 'All sub-committees, 01-04-2026 to 18-12-2026',
  columns: [
    { key: 'code', label: 'Code', type: 'text' },
    { key: 'head', label: 'Account head', type: 'text' },
    { key: 'amount', label: 'Amount (₹)', type: 'money' },
  ],
  rows: [
    { code: '', head: 'Income', amount: null },
    { code: 'INC-01', head: '    Friday collection', amount: '1950.50' },
  ],
  row_count: 2,
  totals: { code: '', head: 'Surplus', amount: '1250.50' },
  notes: [],
  strong_rows: [0],
};

const msj = {
  id: 'sc1',
  name: 'Juma Masjid',
  name_ml: '',
  kind: 'masjid',
  code: 'MSJ',
  is_active: true,
  is_deleted: false,
  version: 1,
  updated_at: '2026-12-18T10:00:00Z',
};

const VIEWER: Me = {
  ...SUPER_ME,
  is_superuser: false,
  permissions: { dashboard: ['view'], reports: ['view'], sub_committees: ['view'] },
};

afterEach(() => vi.unstubAllGlobals());

describe('DashboardPage', () => {
  it('shows the consolidated statement in rupees and passes axe', async () => {
    mockApi((url) => {
      if (url.startsWith('/api/v1/dashboard/consolidated'))
        return { status: 200, body: consolidated };
      return { status: 200, body: [] };
    });
    const { container } = await renderApp('/');
    const table = await screen.findByRole('table', { name: /Consolidated statement/ });
    expect(within(table).getAllByText('₹1,25,000.50')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'Excel' })).toHaveAttribute(
      'href',
      '/api/v1/dashboard/consolidated?format=xlsx',
    );
    expect((await axe(container)).violations).toEqual([]);
  });

  it('asks for a financial year when none exists', async () => {
    mockApi((url) => {
      if (url.startsWith('/api/v1/dashboard'))
        return {
          status: 422,
          body: {
            error: {
              code: 'validation_failed',
              message: 'Check the form.',
              fields: { fy: ['Add a financial year in Settings first.'] },
              request_id: 'r1',
            },
          },
        };
      return { status: 200, body: [] };
    });
    await renderApp('/');
    expect(
      await screen.findByText(/Add a financial year to see the statement/),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open financial years' })).toBeInTheDocument();
  });

  it('hides downloads from a viewer', async () => {
    mockApi(
      (url) => {
        if (url.startsWith('/api/v1/dashboard')) return { status: 200, body: consolidated };
        return { status: 200, body: [] };
      },
      { me: VIEWER },
    );
    await renderApp('/');
    await screen.findByRole('table');
    expect(screen.queryByRole('link', { name: 'PDF' })).not.toBeInTheDocument();
  });
});

describe('ReportsPage', () => {
  it('runs a report with filters and offers downloads', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) => {
      if (url.startsWith('/api/v1/reports/')) return { status: 200, body: incomeExpense };
      return { status: 200, body: page([msj]) };
    });
    const { container } = await renderApp('/reports');
    await screen.findByRole('option', { name: 'Juma Masjid' });
    await user.selectOptions(screen.getByLabelText(/^Sub-committee/), 'sc1');
    await user.type(screen.getByLabelText(/^From/), '2026-04-01');
    await user.click(screen.getByRole('button', { name: 'Show report' }));
    const table = await screen.findByRole('table', { name: /Income and expenditure/ });
    expect(within(table).getByText('Friday collection')).toBeInTheDocument();
    expect(within(table).getByText('₹1,250.50')).toBeInTheDocument();
    const req = calls.find((c) => c.url.startsWith('/api/v1/reports/'));
    expect(req?.url).toBe(
      '/api/v1/reports/income-expenditure?date_from=2026-04-01&sub_committee_id=sc1',
    );
    expect(screen.getByRole('link', { name: 'CSV' })).toHaveAttribute(
      'href',
      '/api/v1/reports/income-expenditure?date_from=2026-04-01&sub_committee_id=sc1&format=csv',
    );
    expect((await axe(container)).violations).toEqual([]);
  });

  it('shows the field error from the server', async () => {
    const user = userEvent.setup();
    mockApi((url) => {
      if (url.startsWith('/api/v1/reports/'))
        return {
          status: 422,
          body: {
            error: {
              code: 'validation_failed',
              message: 'Check the form.',
              fields: { date_to: ['Must be on or after the start date.'] },
              request_id: 'r2',
            },
          },
        };
      return { status: 200, body: page([msj]) };
    });
    await renderApp('/reports');
    await user.type(await screen.findByLabelText(/^From/), '2026-05-01');
    await user.type(screen.getByLabelText(/^To\s*$/), '2026-04-01');
    await user.click(screen.getByRole('button', { name: 'Show report' }));
    expect(await screen.findByText('Must be on or after the start date.')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Check the form.');
  });

  it('offers a viewer only financial reports, without downloads', async () => {
    const user = userEvent.setup();
    mockApi(
      (url) => {
        if (url.startsWith('/api/v1/reports/')) return { status: 200, body: incomeExpense };
        return { status: 200, body: page([msj]) };
      },
      { me: VIEWER },
    );
    await renderApp('/reports');
    const picker = await screen.findByRole('combobox', { name: 'Report' });
    const names = within(picker)
      .getAllByRole('option')
      .map((o) => o.textContent);
    expect(names).not.toContain('Family list');
    expect(names).not.toContain('Bank book');
    await user.click(screen.getByRole('button', { name: 'Show report' }));
    await screen.findByRole('table');
    await waitFor(() =>
      expect(screen.queryByRole('link', { name: 'CSV' })).not.toBeInTheDocument(),
    );
  });
});

describe('Large report downloads', () => {
  it('prepares a big CSV in the background and offers the file', async () => {
    const user = userEvent.setup();
    let polls = 0;
    mockApi((url) => {
      if (url.includes('format=csv'))
        return { status: 202, body: { id: 'j1', status: 'queued', row_count: 0, error: '' } };
      if (url === '/api/v1/report-jobs/j1') {
        polls += 1;
        return { status: 200, body: { id: 'j1', status: 'done', row_count: 12000, error: '' } };
      }
      if (url.startsWith('/api/v1/reports/'))
        return { status: 200, body: { ...incomeExpense, row_count: 12000 } };
      return { status: 200, body: page([msj]) };
    });
    await renderApp('/reports');
    await user.click(await screen.findByRole('button', { name: 'Show report' }));
    expect(await screen.findByText(/more than 5,000 rows/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'PDF' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Prepare CSV' }));
    const link = await screen.findByRole('link', { name: 'Download ready (12000 rows)' });
    expect(link).toHaveAttribute('href', '/api/v1/report-jobs/j1/download');
    expect(polls).toBeGreaterThan(0);
  });
});
