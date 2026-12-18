import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { DataRequest, Family, Member } from '../../lib/types';
import { mockApi, page, renderApp } from '../../test/utils';

const FID = '11111111-2222-3333-4444-555555555555';

const head: Member = {
  id: 'm-head',
  family_id: FID,
  name: 'Muhammed Ali K',
  relation: 'head',
  gender: 'male',
  dob: '1970-05-10',
  age: 56,
  marital_status: 'married',
  phone: '+919847012345',
  email: '',
  education: null,
  occupation: 'Teacher',
  blood_group: '',
  status: 'active',
  status_date: null,
  migrated_to: '',
  is_head: true,
  is_anonymised: false,
  is_deleted: false,
  version: 1,
};
const son: Member = {
  ...head,
  id: 'm-son',
  name: 'Shameer',
  relation: 'son',
  dob: '1995-03-03',
  age: 31,
  is_head: false,
  occupation: '',
};

const family: Family = {
  id: FID,
  family_no: 'F00001',
  house_name: 'Puthanpurayil',
  house_no: '12/345',
  area: { id: 'a1', name: 'Kottakkal' },
  ward_no: 4,
  head_name: 'Muhammed Ali K',
  member_count: 2,
  phone: '',
  status: 'active',
  is_deleted: false,
  address: 'Near Juma Masjid',
  pin_code: '676503',
  landline: '',
  notes: '',
  version: 1,
  created_at: '2026-12-18T10:00:00Z',
  members: [head, son],
};

const areas = page([
  {
    id: 'a1',
    name: 'Kottakkal',
    name_ml: '',
    is_active: true,
    is_deleted: false,
    version: 1,
    updated_at: '2026-12-18T10:00:00Z',
  },
]);

afterEach(() => vi.unstubAllGlobals());

describe('FamiliesPage', () => {
  it('lists families with links and passes axe', async () => {
    mockApi((url) =>
      url.startsWith('/api/v1/masters/areas')
        ? { status: 200, body: areas }
        : { status: 200, body: page([family]) },
    );
    const { container } = await renderApp('/families');
    const link = await screen.findByRole('link', { name: 'F00001' });
    expect(link).toHaveAttribute('href', `/families/${FID}`);
    expect(screen.getByRole('link', { name: 'Export CSV' })).toHaveAttribute(
      'href',
      '/api/v1/families/export.csv?',
    );
    expect((await axe(container)).violations).toEqual([]);
  });
});

describe('FamilyNewPage', () => {
  it('warns about a possible duplicate, then saves on confirmation', async () => {
    const user = userEvent.setup();
    const posts: unknown[] = [];
    const { router } = await (async () => {
      mockApi((url, init) => {
        if (url.startsWith('/api/v1/masters/areas')) return { status: 200, body: areas };
        if (url.startsWith('/api/v1/masters/education')) return { status: 200, body: [] };
        if (url.startsWith('/api/v1/families/check-duplicates'))
          return {
            status: 200,
            body: [
              {
                id: 'other',
                family_no: 'F00009',
                house_name: 'Puthanpurayil',
                head_name: 'Muhammed Ali',
                reason: 'Same phone number',
              },
            ],
          };
        if (init.method === 'POST') {
          posts.push(JSON.parse(init.body as string));
          return posts.length === 1
            ? {
                status: 409,
                body: {
                  error: {
                    code: 'possible_duplicate',
                    message: 'This may already be registered.',
                    fields: {},
                    request_id: 'r',
                  },
                },
              }
            : { status: 201, body: family };
        }
        return { status: 200, body: family };
      });
      return renderApp('/families/new');
    })();
    await user.type(await screen.findByLabelText(/^House name/), 'Puthanpurayil');
    await user.selectOptions(screen.getByLabelText(/^Area/), 'a1');
    await user.type(screen.getByLabelText(/^Name/), 'Muhammed Ali K');
    await user.selectOptions(screen.getByLabelText(/^Gender/), 'male');
    await user.type(screen.getByLabelText(/^Mobile/), '9847012345');
    await user.click(screen.getByRole('button', { name: 'Save' }));

    const alert = await screen.findByRole('alert');
    expect(within(alert).getByRole('link', { name: 'F00009 Puthanpurayil' })).toBeInTheDocument();
    await user.click(
      within(alert).getByRole('button', { name: 'It is a different family, save anyway' }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(`/families/${FID}`));
    expect(posts[0]).toMatchObject({
      house_name: 'Puthanpurayil',
      area_id: 'a1',
      confirm_duplicate: false,
      head: { name: 'Muhammed Ali K', gender: 'male', phone: '9847012345' },
    });
    expect(posts[1]).toMatchObject({ confirm_duplicate: true });
  });
});

describe('FamilyDetailPage', () => {
  it('shows members, switches tabs, and changes the head in one action', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url, init) => {
      if (url.endsWith('/change-head') && init.method === 'POST')
        return { status: 200, body: family };
      if (url.endsWith('/history')) return { status: 200, body: [] };
      return { status: 200, body: family };
    });
    const { container } = await renderApp(`/families/${FID}`);
    expect(
      await screen.findByRole('heading', { name: 'F00001 · Puthanpurayil' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Members' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Shameer')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Change head of family' }));
    const dialog = await screen.findByRole('dialog');
    await user.selectOptions(within(dialog).getByLabelText(/^New head/), 'm-son');
    await user.selectOptions(within(dialog).getByLabelText(/becomes the new head/), 'father');
    await user.click(within(dialog).getByRole('button', { name: 'Change head of family' }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/change-head'))).toBe(true));
    expect(calls.find((c) => c.url.endsWith('/change-head'))?.body).toEqual({
      member_id: 'm-son',
      old_head_relation: 'father',
    });

    await user.click(screen.getByRole('tab', { name: 'Details' }));
    expect(await screen.findByText('Near Juma Masjid')).toBeInTheDocument();
  });

  it('does not send a masked phone back when editing without contact access', async () => {
    const user = userEvent.setup();
    const masked = { ...family, members: [{ ...head, phone: 'XXXXXX2345' }, son] };
    const calls = mockApi(
      (url, init) => {
        if (init.method === 'PATCH') return { status: 200, body: head };
        if (url.startsWith('/api/v1/masters/education')) return { status: 200, body: [] };
        return { status: 200, body: masked };
      },
      {
        me: {
          id: 'u2',
          username: 'acct',
          full_name: 'Accountant',
          email: 'a@example.org',
          phone: '',
          language: 'en',
          is_superuser: false,
          role: { id: 'r', name: 'Accountant', code: 'accountant' },
          must_reset_password: false,
          mfa_enabled: false,
          mfa_required: false,
          mfa_setup_pending: false,
          permissions: { families: ['view', 'add', 'edit'] },
          field_groups: [],
          version: 1,
        },
      },
    );
    await renderApp(`/families/${FID}`);
    await user.click(await screen.findByRole('button', { name: 'Edit Muhammed Ali K' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/Saved as XXXXXX2345/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    const body = calls.find((c) => c.method === 'PATCH')?.body as Record<string, unknown>;
    expect(body).not.toHaveProperty('phone');
    expect(body).not.toHaveProperty('relation');
    expect(body.version).toBe(1);
  });
});

describe('MemberSearchPage', () => {
  it('waits for a search, then shows results', async () => {
    const user = userEvent.setup();
    const calls = mockApi((url) => {
      if (url.startsWith('/api/v1/members?'))
        return {
          status: 200,
          body: page([
            {
              id: 'm-son',
              name: 'Shameer',
              relation: 'son',
              gender: 'male',
              age: 31,
              phone: 'XXXXXX2345',
              status: 'active',
              is_head: false,
              family_id: FID,
              family_no: 'F00001',
              house_name: 'Puthanpurayil',
              area: 'Kottakkal',
              education: '',
            },
          ]),
        };
      if (url.startsWith('/api/v1/masters/areas')) return { status: 200, body: areas };
      return { status: 200, body: [] };
    });
    const { container } = await renderApp('/masters/member-search');
    expect(await screen.findByText(/Type a name or choose filters/)).toBeInTheDocument();
    expect(calls.some((c) => c.url.startsWith('/api/v1/members?'))).toBe(false);
    await user.type(screen.getByLabelText(/^Search/), 'shameer');
    await user.click(screen.getAllByRole('button', { name: 'Search' })[0]);
    expect(await screen.findByText('Shameer')).toBeInTheDocument();
    expect(calls.find((c) => c.url.startsWith('/api/v1/members?'))?.url).toContain('q=shameer');
    expect((await axe(container)).violations).toEqual([]);
  });
});

describe('DataRequestsPage', () => {
  it('warns before approving an erase request', async () => {
    const user = userEvent.setup();
    const req: DataRequest = {
      id: 'dr1',
      member_id: 'm-son',
      member_name: 'Shameer',
      family_no: 'F00001',
      kind: 'erase',
      status: 'pending',
      reason: 'Letter dated 01-12-2026',
      requested_by: 'clerk1',
      requested_at: '2026-12-18T10:00:00Z',
      decided_by: null,
      decided_at: null,
      decision_note: '',
    };
    const calls = mockApi((_url, init) =>
      init.method === 'POST'
        ? { status: 200, body: { ...req, status: 'done' } }
        : { status: 200, body: page([req]) },
    );
    await renderApp('/settings/data-requests');
    await user.click(await screen.findByRole('button', { name: 'Approve Shameer' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('alert')).toHaveTextContent(/removed for good/);
    await user.click(within(dialog).getByRole('button', { name: 'Approve' }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === '/api/v1/data-requests/dr1/approve')).toBe(true),
    );
  });
});
