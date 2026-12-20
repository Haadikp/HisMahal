import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import { SUPER_ME, VIEWER_ME } from '../test/fixtures';
import { mockApi, page, renderApp } from '../test/utils';

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = '';
});

const err = (status: number, code: string, message: string, fields = {}) => ({
  status,
  body: { error: { code, message, fields, request_id: 'r' } },
});

describe('sign-in', () => {
  it('sends signed-out visitors to the login page and back after sign-in', async () => {
    const user = userEvent.setup();
    mockApi(() => ({ status: 200, body: page([]) }), { me: null });
    const { router, container } = await renderApp('/sub-committees');
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/login');
    expect((await axe(container)).violations).toEqual([]);

    // After a successful sign-in /me answers 200.
    vi.unstubAllGlobals();
    const calls = mockApi((url) =>
      url === '/api/v1/auth/login'
        ? { status: 200, body: { next: 'ok' } }
        : { status: 200, body: page([]) },
    );
    await user.type(screen.getByLabelText(/Username or email/), 'root');
    await user.type(screen.getByLabelText(/^Password/), 'a long passphrase');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/sub-committees'));
    expect(calls.find((c) => c.url === '/api/v1/auth/login')?.body).toEqual({
      username: 'root',
      password: 'a long passphrase',
    });
  });

  it('shows the generic error and asks for a code when two-step login is on', async () => {
    const user = userEvent.setup();
    let attempt = 0;
    const calls = mockApi(
      (url) => {
        if (url === '/api/v1/auth/login') {
          attempt += 1;
          return attempt === 1
            ? err(401, 'invalid_credentials', 'The username or password is incorrect.')
            : { status: 200, body: { next: 'mfa_required' } };
        }
        if (url === '/api/v1/auth/mfa') return err(401, 'invalid_code', 'The code is incorrect.');
        return { status: 200, body: {} };
      },
      { me: null },
    );
    await renderApp('/login');
    await user.type(screen.getByLabelText(/Username or email/), 'boss');
    await user.type(screen.getByLabelText(/^Password/), 'wrong password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('incorrect');
    await user.type(screen.getByLabelText(/^Password/), 'right password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('heading', { name: 'Two-step login' })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Code/), '123456');
    await user.click(screen.getByRole('button', { name: 'Verify' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The code is incorrect.');
    const login = calls.find((c) => c.url === '/api/v1/auth/login');
    expect(login?.body).toEqual({ username: 'boss', password: 'wrong password' });
  });

  it('sends a reset link and shows the same message for any email', async () => {
    const user = userEvent.setup();
    const calls = mockApi(
      () => ({ status: 202, body: { message: 'If an account uses this email, a link was sent.' } }),
      { me: null },
    );
    await renderApp('/forgot-password');
    await user.type(screen.getByLabelText(/^Email/), 'someone@example.org');
    await user.click(screen.getByRole('button', { name: 'Send reset link' }));
    expect(await screen.findByRole('status')).toHaveTextContent('If an account uses this email');
    expect(calls.at(-1)?.body).toEqual({ email: 'someone@example.org' });
  });

  it('resets the password from the emailed link and removes the token from the address', async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, '', '/reset-password#uid=abc&token=tok-123');
    const calls = mockApi(
      (url) =>
        url.endsWith('/confirm')
          ? { status: 200, body: { message: 'Your password has been changed.' } }
          : { status: 200, body: {} },
      { me: null },
    );
    await renderApp('/reset-password');
    expect(window.location.hash).toBe('');
    await user.type(screen.getByLabelText(/^New password/), 'fresh passphrase 9');
    await user.type(screen.getByLabelText(/^Confirm new password/), 'different one');
    await user.click(screen.getByRole('button', { name: 'Set password' }));
    expect(await screen.findByText('The two passwords do not match.')).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/^Confirm new password/));
    await user.type(screen.getByLabelText(/^Confirm new password/), 'fresh passphrase 9');
    await user.click(screen.getByRole('button', { name: 'Set password' }));
    expect(await screen.findByRole('status')).toHaveTextContent('changed');
    expect(calls.at(-1)?.body).toEqual({
      uid: 'abc',
      token: 'tok-123',
      new_password: 'fresh passphrase 9',
    });
  });

  it('shows an error when the reset link is incomplete', async () => {
    mockApi(undefined, { me: null });
    await renderApp('/reset-password');
    expect(await screen.findByRole('alert')).toHaveTextContent('incomplete');
  });
});

describe('gates and permissions', () => {
  it('holds a user on the password change screen', async () => {
    mockApi(() => ({ status: 200, body: page([]) }), {
      me: { ...VIEWER_ME, must_reset_password: true },
    });
    await renderApp('/sub-committees');
    expect(await screen.findByRole('heading', { name: 'Set a new password' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Sub Committees' })).not.toBeInTheDocument();
  });

  it('holds an admin on the two-step setup screen until confirmed', async () => {
    const user = userEvent.setup();
    const calls = mockApi(
      (url) => {
        if (url.endsWith('/me/mfa/setup')) {
          return {
            status: 200,
            body: {
              secret: 'JBSWY3DPEHPK3PXP',
              otpauth_uri: 'otpauth://totp/x',
              qr_svg: 'data:image/svg+xml;base64,PHN2Zy8+',
            },
          };
        }
        if (url.endsWith('/me/mfa/confirm')) {
          return { status: 200, body: { recovery_codes: ['abcde-fghij', 'klmno-pqrst'] } };
        }
        return { status: 200, body: {} };
      },
      { me: { ...SUPER_ME, mfa_enabled: false, mfa_setup_pending: true } },
    );
    const { container } = await renderApp('/');
    expect(
      await screen.findByRole('heading', { name: 'Set up two-step login' }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Start setup' }));
    expect(await screen.findByAltText('QR code for the authenticator app')).toBeInTheDocument();
    expect(screen.getByText('JBSWY3DPEHPK3PXP')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
    await user.type(screen.getByLabelText(/^Code/), '12a3456');
    expect(screen.getByLabelText(/^Code/)).toHaveValue('123456');
    await user.click(screen.getByRole('button', { name: 'Turn on' }));
    const list = await screen.findByRole('list', { name: 'Save your recovery codes' });
    expect(within(list).getByText('abcde-fghij')).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith('/confirm'))?.body).toEqual({ code: '123456' });
  });

  it('shows only the menus and actions the role allows', async () => {
    mockApi(() => ({ status: 200, body: page([]) }), {
      me: VIEWER_ME,
      menu: [
        {
          code: 'dashboard',
          label_en: 'Dashboard',
          label_ml: '',
          route: '/',
          icon: '',
          children: [],
        },
        {
          code: 'mahal',
          label_en: 'Mahal',
          label_ml: '',
          route: '',
          icon: '',
          children: [
            {
              code: 'sub_committees',
              label_en: 'Sub Committee',
              label_ml: '',
              route: '/sub-committees',
              icon: '',
              children: [],
            },
          ],
        },
      ],
    });
    await renderApp('/sub-committees');
    await screen.findAllByRole('link', { name: 'Dashboard' });
    const nav = screen.getAllByRole('navigation', { name: 'Main navigation' })[0];
    expect(within(nav).queryByRole('button', { name: 'Accounts' })).not.toBeInTheDocument();
    expect(await screen.findByText(/No sub-committees yet/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Add sub-committee' })).not.toBeInTheDocument();
  });

  it('signs out from the account menu', async () => {
    const user = userEvent.setup();
    const assign = vi.fn();
    vi.stubGlobal('location', { ...window.location, assign });
    const calls = mockApi(() => ({ status: 204 }));
    await renderApp('/');
    await user.click(await screen.findByRole('button', { name: 'Account menu' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Logout' }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith('/login'));
    expect(calls.some((c) => c.url === '/api/v1/auth/logout' && c.method === 'POST')).toBe(true);
  });
});
