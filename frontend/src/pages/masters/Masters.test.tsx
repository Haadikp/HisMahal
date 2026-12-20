import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { BankAccount, Me, NamedMaster } from '../../lib/types';
import { SUPER_ME } from '../../test/fixtures';
import { mockApi, page, renderApp } from '../../test/utils';

const president: NamedMaster = {
  id: 'd1',
  name: 'President',
  name_ml: 'പ്രസിഡന്റ്',
  is_active: true,
  is_deleted: false,
  version: 1,
  updated_at: '2026-12-18T10:00:00Z',
};

const inUse = {
  status: 409,
  body: {
    error: {
      code: 'in_use',
      message: 'In use by 3 members. Deactivate it instead.',
      fields: {},
      request_id: 'r1',
    },
  },
};

const sbi: BankAccount = {
  id: 'b1',
  sub_committee: { id: 'sc1', name: 'Juma Masjid', code: 'MSJ' },
  bank_name: 'State Bank of India',
  branch: 'Malappuram',
  ifsc: 'SBIN0001234',
  masked_number: 'XXXX7890',
  account_type: 'savings',
  opening_balance: '150000.50',
  opening_date: '2026-04-01',
  is_active: true,
  is_deleted: false,
  version: 1,
};

afterEach(() => vi.unstubAllGlobals());

describe('DesignationsPage', () => {
  it('lists, passes axe, and shows the server reason when delete is refused', async () => {
    const user = userEvent.setup();
    mockApi((_url, init) =>
      init.method === 'DELETE' ? inUse : { status: 200, body: page([president]) },
    );
    const { container } = await renderApp('/masters/designations');
    expect(await screen.findByText('President')).toBeInTheDocument();
    expect(screen.getByText('പ്രസിഡന്റ്')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Delete President' }));
    const dialog = await screen.findByRole('alertdialog');
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }));
    expect(
      await within(dialog).findByText('In use by 3 members. Deactivate it instead.'),
    ).toBeInTheDocument();
  });

  it('creates a designation and shows a duplicate error on the name field', async () => {
    const user = userEvent.setup();
    const calls = mockApi((_url, init) =>
      init.method === 'POST'
        ? {
            status: 409,
            body: {
              error: {
                code: 'duplicate',
                message: 'A designation with this name already exists.',
                fields: { name: ['Already exists.'] },
                request_id: 'r2',
              },
            },
          }
        : { status: 200, body: page([president]) },
    );
    await renderApp('/masters/designations');
    await user.click(await screen.findByRole('button', { name: 'Add designation' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/^Name\s*\*?$/), 'president');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    expect(await within(dialog).findByText('Already exists.')).toBeInTheDocument();
    const post = calls.find((c) => c.method === 'POST');
    expect(post?.url).toBe('/api/v1/masters/designations');
    expect(post?.body).toEqual({ name: 'president', name_ml: '', is_active: true });
  });

  it('hides write buttons from a read-only user', async () => {
    const readOnly: Me = {
      ...SUPER_ME,
      is_superuser: false,
      permissions: { designations: ['view'] },
    };
    mockApi(() => ({ status: 200, body: page([president]) }), { me: readOnly });
    await renderApp('/masters/designations');
    expect(await screen.findByText('President')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Add designation' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit President' })).not.toBeInTheDocument();
  });
});

describe('AreasPage', () => {
  it('sends the ward number as a number', async () => {
    const user = userEvent.setup();
    const calls = mockApi((_url, init) =>
      init.method === 'POST'
        ? { status: 201, body: { ...president, id: 'a1', name: 'Kottakkal', ward_no: 5 } }
        : { status: 200, body: page([]) },
    );
    await renderApp('/masters/areas');
    await user.click(await screen.findByRole('button', { name: 'Add area' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/^Name\s*\*?$/), 'Kottakkal');
    await user.type(within(dialog).getByLabelText(/^Ward no/), '5');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true));
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ ward_no: 5 });
  });
});

describe('EducationPage', () => {
  it('loads categories for the chosen level, then specs for the chosen category', async () => {
    const user = userEvent.setup();
    const degree = { ...president, id: 'l1', name: 'Degree', name_ml: '', order: 1 };
    const bcom = { ...degree, id: 'c1', name: 'B.Com', level_id: 'l1' };
    const finance = { ...degree, id: 's1', name: 'Finance', category_id: 'c1' };
    mockApi((url) => {
      if (url.startsWith('/api/v1/masters/education/levels/l1/categories'))
        return { status: 200, body: [bcom] };
      if (url.startsWith('/api/v1/masters/education/categories/c1/specs'))
        return { status: 200, body: [finance] };
      return { status: 200, body: [degree] };
    });
    const { container } = await renderApp('/masters/education');
    expect(await screen.findByText('Choose a level to see its courses.')).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'Degree' }));
    expect(
      await screen.findByRole('heading', { name: 'Courses under Degree' }),
    ).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'B.Com' }));
    expect(await screen.findByText('Finance')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Degree' })).toHaveAttribute('aria-pressed', 'true');
    expect((await axe(container)).violations).toEqual([]);
  });
});

describe('BanksPage', () => {
  it('shows only the masked number until the user asks to reveal it', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) => {
      if (url.includes('/account-number'))
        return { status: 200, body: { account_no: '301234567890' } };
      if (url.startsWith('/api/v1/sub-committees')) return { status: 200, body: page([]) };
      return { status: 200, body: page([sbi]) };
    });
    const { container } = await renderApp('/masters/banks');
    expect(await screen.findByText('XXXX7890')).toBeInTheDocument();
    expect(screen.getByText('₹1,50,000.50')).toBeInTheDocument();
    expect(screen.queryByText('301234567890')).not.toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
    await user.click(
      screen.getByRole('button', { name: 'Show full account number of State Bank of India' }),
    );
    expect(await screen.findByText('301234567890')).toBeInTheDocument();
    expect(calls.filter((c) => c.url.includes('/account-number'))).toHaveLength(1);
  });

  it('edits without resending the number when the field is left empty', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (init.method === 'PATCH') return { status: 200, body: { ...sbi, version: 2 } };
      if (url.startsWith('/api/v1/sub-committees')) return { status: 200, body: page([]) };
      return { status: 200, body: page([sbi]) };
    });
    await renderApp('/masters/banks');
    await user.click(
      await screen.findByRole('button', { name: 'Edit State Bank of India XXXX7890' }),
    );
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/Stored number ends in XXXX7890/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    const body = calls.find((c) => c.method === 'PATCH')?.body as Record<string, unknown>;
    expect(body).not.toHaveProperty('account_no');
    expect(body).not.toHaveProperty('sub_committee_id');
    expect(body.version).toBe(1);
  });
});
