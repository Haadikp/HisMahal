import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { MenuRow, Role, RoleDetail, UserRow } from '../lib/types';
import { SUPER_ME } from '../test/fixtures';
import { mockApi, page, renderApp } from '../test/utils';

afterEach(() => vi.unstubAllGlobals());

const roleViewer: Role = {
  id: 'r-viewer',
  code: 'viewer',
  name: 'Viewer / Committee Member',
  description: '',
  is_system: false,
  all_subcommittees: false,
  mfa_required: false,
  field_groups: [],
  user_count: 1,
  version: 1,
};
const roleSuper: Role = {
  ...roleViewer,
  id: 'r-super',
  code: 'super_admin',
  name: 'Super Admin',
  is_system: true,
};

const fathima: UserRow = {
  id: 'u-1',
  username: 'clerk1',
  full_name: 'Fathima K',
  email: 'clerk1@example.org',
  phone: '+919847012345',
  language: 'en',
  role: { id: 'r-viewer', name: 'Viewer / Committee Member', code: 'viewer' },
  sub_committees: [{ id: 'sc-1', name: 'Juma Masjid', code: 'MSJ' }],
  is_active: true,
  is_superuser: false,
  must_reset_password: false,
  mfa_enabled: true,
  last_login: '2026-12-12T05:30:00Z',
  version: 2,
};

const menus: MenuRow[] = [
  {
    id: 'm-mahal',
    code: 'mahal',
    parent_id: null,
    label_en: 'Mahal',
    label_ml: 'മഹല്ല്',
    route: '',
    icon: '',
    order: 30,
    is_active: true,
    is_system: true,
    version: 1,
  },
  {
    id: 'm-sc',
    code: 'sub_committees',
    parent_id: 'm-mahal',
    label_en: 'Sub Committee',
    label_ml: '',
    route: '/sub-committees',
    icon: '',
    order: 2,
    is_active: true,
    is_system: true,
    version: 1,
  },
  {
    id: 'm-rep',
    code: 'reports',
    parent_id: null,
    label_en: 'Reports',
    label_ml: '',
    route: '/reports',
    icon: '',
    order: 50,
    is_active: true,
    is_system: true,
    version: 1,
  },
  {
    id: 'm-x',
    code: 'extra',
    parent_id: null,
    label_en: 'Extra',
    label_ml: '',
    route: '/reports',
    icon: '',
    order: 99,
    is_active: false,
    is_system: false,
    version: 3,
  },
];

const validation = (fields: Record<string, string[]>) => ({
  status: 422,
  body: {
    error: {
      code: 'validation_error',
      message: 'Some fields need attention.',
      fields,
      request_id: 'r',
    },
  },
});

describe('UsersPage', () => {
  it('lists users and adds one with a single request', async () => {
    const user = userEvent.setup();
    let posted = 0;
    const calls = mockApi((url, init) => {
      if (url.startsWith('/api/v1/users') && init.method === 'POST') {
        posted += 1;
        return posted === 1
          ? validation({ password: ['This password is too short.'] })
          : { status: 201, body: { ...fathima, id: 'u-2', username: 'clerk2' } };
      }
      if (url.startsWith('/api/v1/users')) return { status: 200, body: page([fathima]) };
      if (url.startsWith('/api/v1/roles')) return { status: 200, body: [roleSuper, roleViewer] };
      if (url.startsWith('/api/v1/sub-committees')) {
        return { status: 200, body: page([{ id: 'sc-1', name: 'Juma Masjid', code: 'MSJ' }]) };
      }
      return { status: 200, body: {} };
    });
    const { container } = await renderApp('/admin/users');
    expect(await screen.findByText('Fathima K')).toBeInTheDocument();
    expect(screen.getByText('MSJ')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Add user' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/^Username/), 'clerk2');
    await user.type(within(dialog).getByLabelText(/^Full name/), 'Ayisha P');
    await user.selectOptions(within(dialog).getByLabelText(/^Role/), 'r-viewer');
    await user.click(within(dialog).getByLabelText('Juma Masjid (MSJ)'));
    await user.type(within(dialog).getByLabelText(/^Temporary password/), 'short');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    expect(await within(dialog).findByText('This password is too short.')).toBeInTheDocument();
    await user.clear(within(dialog).getByLabelText(/^Temporary password/));
    await user.type(within(dialog).getByLabelText(/^Temporary password/), 'temporary pass 1234');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    const posts = calls.filter((c) => c.method === 'POST' && c.url === '/api/v1/users');
    expect(posts).toHaveLength(2);
    expect(posts[1].body).toEqual({
      full_name: 'Ayisha P',
      phone: '',
      language: 'en',
      role_id: 'r-viewer',
      sub_committee_ids: ['sc-1'],
      username: 'clerk2',
      password: 'temporary pass 1234',
    });
  });

  it('deactivates after confirmation and resets two-step login', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) => {
      if (url.includes('/deactivate'))
        return { status: 200, body: { ...fathima, is_active: false } };
      if (url.includes('/reset-mfa'))
        return { status: 200, body: { ...fathima, mfa_enabled: false } };
      if (url.startsWith('/api/v1/users')) return { status: 200, body: page([fathima]) };
      if (url.startsWith('/api/v1/roles')) return { status: 200, body: [roleViewer] };
      return { status: 200, body: page([]) };
    });
    await renderApp('/admin/users');
    await user.click(await screen.findByRole('button', { name: 'Deactivate Fathima K' }));
    const confirm = await screen.findByRole('alertdialog');
    expect(confirm).toHaveTextContent('signed out at once');
    await user.click(within(confirm).getByRole('button', { name: 'Deactivate' }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === '/api/v1/users/u-1/deactivate')).toBe(true),
    );

    await user.click(await screen.findByRole('button', { name: 'Reset two-step login Fathima K' }));
    const confirm2 = await screen.findByRole('alertdialog');
    await user.click(within(confirm2).getByRole('button', { name: 'Reset two-step login' }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === '/api/v1/users/u-1/reset-mfa')).toBe(true),
    );
  });

  it('hides the role and sub-committee fields when editing yourself', async () => {
    const user = userEvent.setup();
    const self: UserRow = {
      ...fathima,
      id: SUPER_ME.id,
      full_name: 'Root Admin',
      is_superuser: true,
    };
    mockApi((url) => {
      if (url.startsWith('/api/v1/users')) return { status: 200, body: page([self]) };
      if (url.startsWith('/api/v1/roles')) return { status: 200, body: [roleViewer] };
      return { status: 200, body: page([]) };
    });
    await renderApp('/admin/users');
    expect(screen.queryByRole('button', { name: 'Deactivate Root Admin' })).not.toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'Edit Root Admin' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).queryByLabelText(/^Role/)).not.toBeInTheDocument();
  });
});

describe('RolesPage', () => {
  it('edits the permission grid and saves it', async () => {
    const user = userEvent.setup();
    const detail: RoleDetail = { ...roleViewer, permissions: { reports: ['view'] } };
    const calls = mockApi((url, init) => {
      if (url === '/api/v1/roles/r-viewer/permissions' && init.method === 'PUT') {
        return { status: 200, body: { ...detail, version: 2 } };
      }
      if (url === '/api/v1/roles/r-viewer') return { status: 200, body: detail };
      if (url === '/api/v1/roles/r-super')
        return { status: 200, body: { ...roleSuper, permissions: {} } };
      if (url === '/api/v1/roles') return { status: 200, body: [roleSuper, roleViewer] };
      if (url === '/api/v1/menus') return { status: 200, body: menus };
      return { status: 200, body: {} };
    });
    const { container } = await renderApp('/admin/roles');
    await user.click(await screen.findByRole('button', { name: /^Viewer/ }));
    const exportBox = await screen.findByRole('checkbox', { name: 'Reports: Export' });
    expect(screen.getByRole('checkbox', { name: 'Reports: View' })).toBeChecked();
    // Granting "Add" on a page also grants "View".
    await user.click(screen.getByRole('checkbox', { name: 'Mahal › Sub Committee: Add' }));
    expect(screen.getByRole('checkbox', { name: 'Mahal › Sub Committee: View' })).toBeChecked();
    await user.click(exportBox);
    expect((await axe(container)).violations).toEqual([]);
    await user.click(screen.getByRole('button', { name: 'Save permissions' }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({
        permissions: { reports: ['view', 'export'], sub_committees: ['view', 'add'] },
      }),
    );

    // The Super Admin role is shown locked.
    await user.click(screen.getByRole('button', { name: /^Super Admin/ }));
    expect(await screen.findByText(/cannot be changed/)).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Reports: Delete' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Save permissions' })).not.toBeInTheDocument();
  });

  it('creates a role copied from another', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (url === '/api/v1/roles' && init.method === 'POST') {
        return {
          status: 201,
          body: { ...roleViewer, id: 'r-new', name: 'Auditor', permissions: {} },
        };
      }
      if (url === '/api/v1/roles') return { status: 200, body: [roleViewer] };
      if (url === '/api/v1/menus') return { status: 200, body: menus };
      return { status: 200, body: { ...roleViewer, permissions: {} } };
    });
    await renderApp('/admin/roles');
    await user.click(await screen.findByRole('button', { name: 'Add role' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/^Name/), 'Auditor');
    await user.selectOptions(within(dialog).getByLabelText(/Copy permissions from/), 'r-viewer');
    await user.click(within(dialog).getByLabelText('Aid data'));
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'POST')?.body).toEqual({
        name: 'Auditor',
        description: '',
        all_subcommittees: false,
        mfa_required: false,
        field_groups: ['aid_data'],
        clone_from: 'r-viewer',
      }),
    );
  });
});

describe('MenusPage', () => {
  it('lists menus as a tree and edits a label', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (url === '/api/v1/menus/routes') {
        return {
          status: 200,
          body: [
            { route: '', label: '(group)' },
            { route: '/reports', label: 'Reports' },
          ],
        };
      }
      if (url === '/api/v1/menus/m-rep' && init.method === 'PATCH') {
        return { status: 200, body: { ...menus[2], label_ml: 'റിപ്പോർട്ടുകൾ', version: 2 } };
      }
      if (url === '/api/v1/menus') return { status: 200, body: menus };
      return { status: 200, body: {} };
    });
    const { container } = await renderApp('/admin/menus');
    expect(await screen.findByRole('cell', { name: /Sub Committee/ })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete Reports' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete Extra' })).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Edit Reports' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByLabelText(/^Code/)).toBeDisabled();
    expect(within(dialog).getByLabelText(/^Page/)).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Label \(Malayalam\)/), 'റിപ്പോർട്ടുകൾ');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({
        label_en: 'Reports',
        label_ml: 'റിപ്പോർട്ടുകൾ',
        icon: '',
        order: 50,
        is_active: true,
        parent_id: null,
        version: 1,
      }),
    );
  });
});
