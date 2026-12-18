import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { AccountHead, SubCommittee, Voucher } from '../../lib/types';
import { mockApi, page, renderApp } from '../../test/utils';

const msj: SubCommittee = {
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

const inc: AccountHead = {
  id: 'h1',
  parent_id: null,
  sub_committee: null,
  code: 'INC',
  name: 'Income',
  name_ml: '',
  kind: 'income',
  level: 1,
  is_active: true,
  is_deleted: false,
  version: 1,
};
const friday: AccountHead = {
  ...inc,
  id: 'h2',
  parent_id: 'h1',
  code: 'INC-01',
  name: 'Friday collection',
  level: 2,
};
const power: AccountHead = { ...inc, id: 'h3', code: 'EXP', name: 'Electricity', kind: 'expense' };

const voucher: Voucher = {
  id: 'v1',
  voucher_type: 'income',
  voucher_no: 'MSJ/2026-27/INC/0001',
  voucher_date: '2026-12-18',
  sub_committee: { id: 'sc1', name: 'Juma Masjid', code: 'MSJ' },
  financial_year: '2026-27',
  head: { id: 'h2', name: 'Friday collection' },
  head_code: 'INC-01',
  amount: '1500.50',
  amount_in_words: 'Rupees One Thousand Five Hundred and Fifty Paise Only',
  mode: 'cash',
  bank_account: null,
  reference_no: '',
  party_name: 'Collection box',
  narration: '',
  status: 'posted',
  cancelled_reason: '',
  cancelled_at: null,
  created_by: 'treas1',
  created_at: '2026-12-18T10:00:00Z',
  version: 1,
  attachments: [],
};

afterEach(() => vi.unstubAllGlobals());

describe('HeadsPage', () => {
  it('shows income and expense trees with nesting and passes axe', async () => {
    mockApi((url) => {
      if (url.startsWith('/api/v1/account-heads'))
        return { status: 200, body: [inc, friday, power] };
      if (url.startsWith('/api/v1/accounts/openings'))
        return {
          status: 200,
          body: [
            {
              sub_committee: msj,
              kind: 'cash',
              label: 'Cash',
              amount: '1200.00',
              opening_date: '2026-04-01',
            },
          ],
        };
      return { status: 200, body: page([msj]) };
    });
    const { container } = await renderApp('/accounts/heads');
    const income = await screen.findByRole('region', { name: 'Income' });
    expect(within(income).getByText('Friday collection')).toBeInTheDocument();
    expect(within(income).queryByText('Electricity')).not.toBeInTheDocument();
    expect(
      within(screen.getByRole('region', { name: 'Expense' })).getByText('Electricity'),
    ).toBeInTheDocument();
    expect(screen.getByText('₹1,200.00')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
  });

  it('adds a sub-head under the chosen parent', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (init.method === 'POST') return { status: 201, body: friday };
      if (url.startsWith('/api/v1/account-heads')) return { status: 200, body: [inc] };
      if (url.startsWith('/api/v1/accounts/openings')) return { status: 200, body: [] };
      return { status: 200, body: page([msj]) };
    });
    await renderApp('/accounts/heads');
    await user.click(await screen.findByRole('button', { name: 'Add sub-head under Income' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByLabelText(/^Code/)).toHaveValue('INC-');
    await user.type(within(dialog).getByLabelText(/^Code/), '01');
    await user.type(within(dialog).getByLabelText(/^Name\s*\*?$/), 'Friday collection');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true));
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({
      code: 'INC-01',
      kind: 'income',
      parent_id: 'h1',
    });
  });
});

describe('IncomePage', () => {
  it('records income, then offers print and add another', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (init.method === 'POST') return { status: 201, body: voucher };
      if (url.startsWith('/api/v1/account-heads')) return { status: 200, body: [friday] };
      if (url.startsWith('/api/v1/vouchers')) return { status: 200, body: page([]) };
      return { status: 200, body: page([msj]) };
    });
    await renderApp('/accounts/income');
    await user.click(await screen.findByRole('button', { name: 'Add income' }));
    const dialog = await screen.findByRole('dialog');
    // The only sub-committee is pre-selected.
    await waitFor(() => expect(within(dialog).getByLabelText(/^Sub-committee/)).toHaveValue('sc1'));
    await user.type(within(dialog).getByLabelText(/^Amount/), '1500.50');
    await user.selectOptions(await within(dialog).findByLabelText(/^Account head/), 'h2');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    expect(await within(dialog).findByText(/Saved as MSJ\/2026-27\/INC\/0001/)).toBeInTheDocument();
    expect(within(dialog).getByRole('link', { name: 'Print PDF' })).toHaveAttribute(
      'href',
      '/api/v1/vouchers/v1/pdf',
    );
    const post = calls.find((c) => c.method === 'POST');
    expect(post?.url).toBe('/api/v1/vouchers?type=income');
    expect(post?.body).toMatchObject({
      sub_committee_id: 'sc1',
      head_id: 'h2',
      amount: '1500.50',
      mode: 'cash',
      bank_account_id: null,
    });
    await user.click(within(dialog).getByRole('button', { name: 'Add another' }));
    expect(within(dialog).getByLabelText(/^Amount/)).toHaveValue('');
  });

  it('asks for a bank account when the mode is not cash', async () => {
    const user = userEvent.setup();
    mockApi((url) => {
      if (url.startsWith('/api/v1/masters/bank-accounts'))
        return {
          status: 200,
          body: page([{ id: 'b1', bank_name: 'SBI', masked_number: 'XXXX1234' }]),
        };
      if (url.startsWith('/api/v1/account-heads')) return { status: 200, body: [friday] };
      if (url.startsWith('/api/v1/vouchers')) return { status: 200, body: page([]) };
      return { status: 200, body: page([msj]) };
    });
    await renderApp('/accounts/income');
    await user.click(await screen.findByRole('button', { name: 'Add income' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).queryByLabelText(/^Bank account/)).not.toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText(/^Mode/), 'upi');
    expect(await within(dialog).findByRole('option', { name: 'SBI XXXX1234' })).toBeInTheDocument();
    expect(within(dialog).getByLabelText(/^Reference/)).toBeInTheDocument();
  });

  it('cancels a voucher with a reason', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) => {
      if (url.endsWith('/cancel'))
        return {
          status: 200,
          body: { ...voucher, status: 'cancelled', cancelled_reason: 'Entered twice' },
        };
      if (url === '/api/v1/vouchers/v1') return { status: 200, body: voucher };
      if (url.startsWith('/api/v1/vouchers')) return { status: 200, body: page([voucher]) };
      return { status: 200, body: page([msj]) };
    });
    const { container } = await renderApp('/accounts/income');
    expect((await axe(container)).violations).toEqual([]);
    await user.click(await screen.findByRole('button', { name: 'MSJ/2026-27/INC/0001' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/Rupees One Thousand Five Hundred/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Cancel voucher' }));
    await user.type(within(dialog).getByLabelText(/^Reason for cancelling/), 'Entered twice');
    await user.click(within(dialog).getByRole('button', { name: 'Cancel this voucher' }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/cancel'))).toBe(true));
    expect(calls.find((c) => c.url.endsWith('/cancel'))?.body).toEqual({ reason: 'Entered twice' });
  });
});
