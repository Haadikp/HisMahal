import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { mockApi, page, renderApp } from '../test/utils';

const profile = {
  name: 'Valiya Juma Masjid Mahal',
  name_ml: '',
  registration_no: '',
  address: '',
  pin_code: '',
  phone: '',
  email: '',
  fy_start_month: 4,
  amount_lock_days: null,
  has_logo: false,
  version: 3,
};
const lock = {
  id: 7,
  sub_committee_id: 'a',
  sub_committee_code: 'MSJ',
  month: '2026-05-01',
  locked_by: 'root1',
  locked_at: '2026-06-01T00:00:00Z',
  reason: '',
};

afterEach(() => vi.unstubAllGlobals());

describe('SettingsPage', () => {
  it('saves the profile with its version', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (url.endsWith('/settings/mahal') && init.method === 'PATCH') {
        return { status: 200, body: { ...profile, version: 4 } };
      }
      return { status: 200, body: profile };
    });
    await renderApp('/settings');
    const name = await screen.findByRole('textbox', { name: 'Mahal name' });
    await user.clear(name);
    await user.type(name, 'New Name');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    const patch = calls.find((c) => c.method === 'PATCH');
    expect(patch?.body).toMatchObject({ name: 'New Name', version: 3 });
    expect(patch?.body).not.toHaveProperty('has_logo');
    expect(await screen.findByText('Saved.')).toBeInTheDocument();
  });

  it('shows a conflict message when someone else saved first', async () => {
    const user = userEvent.setup();
    mockApi((_url, init) =>
      init.method === 'PATCH'
        ? {
            status: 409,
            body: {
              error: {
                code: 'stale_version',
                message: 'This record was changed by someone else. Reload it and try again.',
                fields: {},
                request_id: 'r',
              },
            },
          }
        : { status: 200, body: profile },
    );
    await renderApp('/settings');
    await screen.findByRole('textbox', { name: 'Mahal name' });
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText(/changed by someone else/)).toBeInTheDocument();
  });

  it('requires a reason to unlock a month', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (url.includes('/unlock')) {
        const reason = (JSON.parse(init.body as string) as { reason: string }).reason;
        return reason.length < 10
          ? {
              status: 422,
              body: {
                error: {
                  code: 'validation_error',
                  message: 'x',
                  fields: { reason: ['Explain why in at least 10 characters.'] },
                  request_id: 'r',
                },
              },
            }
          : { status: 204 };
      }
      if (url.includes('/financial-years')) return { status: 200, body: [] };
      if (url.includes('/period-locks')) return { status: 200, body: [lock] };
      if (url.includes('/sub-committees')) return { status: 200, body: page([]) };
      return { status: 200, body: profile };
    });
    await renderApp('/settings/years');
    await user.click(await screen.findByRole('tab', { name: 'Period locks' }));
    await user.click(await screen.findByRole('button', { name: /Unlock MSJ/ }));
    const dialog = await screen.findByRole('dialog');
    const reason = within(dialog).getByLabelText(/Why is this month/);
    await user.type(reason, 'short');
    await user.click(within(dialog).getByRole('button', { name: 'Unlock' }));
    expect(
      await within(dialog).findByText('Explain why in at least 10 characters.'),
    ).toBeInTheDocument();
    await user.type(reason, ' but now it is long enough');
    await user.click(within(dialog).getByRole('button', { name: 'Unlock' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(calls.filter((c) => c.url.includes('/unlock'))).toHaveLength(2);
  });
});
