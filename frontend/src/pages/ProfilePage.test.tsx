import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import { SUPER_ME, VIEWER_ME } from '../test/fixtures';
import { mockApi, renderApp } from '../test/utils';

afterEach(() => vi.unstubAllGlobals());

const sessions = [
  {
    id: 1,
    ip: '10.0.0.1',
    user_agent: 'Firefox on Linux',
    created_at: '2026-12-12T04:00:00Z',
    last_seen_at: '2026-12-12T05:00:00Z',
    current: true,
  },
  {
    id: 2,
    ip: '10.0.0.2',
    user_agent: 'Chrome on Android',
    created_at: '2026-12-11T04:00:00Z',
    last_seen_at: '2026-12-11T05:00:00Z',
    current: false,
  },
];

describe('ProfilePage', () => {
  it('saves own details with the version', async () => {
    const user = userEvent.setup();
    const calls = mockApi(() => ({ status: 200, body: { ...VIEWER_ME, version: 2 } }), {
      me: VIEWER_ME,
    });
    const { container } = await renderApp('/profile');
    const name = await screen.findByRole('textbox', { name: /^Full name/ });
    expect(screen.getByRole('textbox', { name: 'Username' })).toBeDisabled();
    expect((await axe(container)).violations).toEqual([]);
    await user.clear(name);
    await user.type(name, 'Viewer Two');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({
        full_name: 'Viewer Two',
        phone: '',
        language: 'en',
        version: 1,
      }),
    );
  });

  it('lists sessions and signs out another device', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) =>
      url === '/api/v1/me/sessions' ? { status: 200, body: sessions } : { status: 204 },
    );
    await renderApp('/profile');
    await user.click(await screen.findByRole('tab', { name: 'Sessions' }));
    expect(await screen.findByText('This device')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Sign out Chrome on Android' }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === 'DELETE' && c.url === '/api/v1/me/sessions/2')).toBe(
        true,
      ),
    );
  });

  it('does not offer to turn off required two-step login', async () => {
    const user = userEvent.setup();
    mockApi(() => ({ status: 200, body: {} }), { me: SUPER_ME });
    await renderApp('/profile');
    await user.click(await screen.findByRole('tab', { name: 'Two-step login' }));
    const panel = await screen.findByRole('tabpanel');
    expect(within(panel).getByText('Two-step login is on.')).toBeInTheDocument();
    expect(
      within(panel).queryByRole('button', { name: 'Turn off two-step login' }),
    ).not.toBeInTheDocument();
    expect(within(panel).getByRole('button', { name: 'Get new recovery codes' })).toBeVisible();
  });
});
