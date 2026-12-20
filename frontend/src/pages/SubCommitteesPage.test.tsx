import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';

import type { SubCommittee } from '../lib/types';
import { mockApi, page, renderApp } from '../test/utils';

const masjid: SubCommittee = {
  id: '11111111-1111-1111-1111-111111111111',
  name: 'Juma Masjid',
  name_ml: 'ജുമാ മസ്ജിദ്',
  kind: 'masjid',
  code: 'MSJ',
  is_active: true,
  is_deleted: false,
  version: 1,
  updated_at: '2026-12-12T10:00:00Z',
};

afterEach(() => vi.unstubAllGlobals());

describe('SubCommitteesPage', () => {
  it('lists sub-committees and passes axe', async () => {
    mockApi(() => ({ status: 200, body: page([masjid]) }));
    const { container } = await renderApp('/sub-committees');
    expect(await screen.findByRole('cell', { name: /^Juma Masjid/ })).toBeInTheDocument();
    expect(screen.getByText('ജുമാ മസ്ജിദ്')).toBeInTheDocument();
    expect((await axe(container)).violations).toEqual([]);
  });

  it('shows the empty state with an add action', async () => {
    mockApi(() => ({ status: 200, body: page([]) }));
    await renderApp('/sub-committees');
    expect(await screen.findByText(/No sub-committees yet/)).toBeInTheDocument();
  });

  it('shows an error state with retry', async () => {
    let fail = true;
    mockApi(() =>
      fail
        ? {
            status: 500,
            body: {
              error: { code: 'server_error', message: 'Boom', fields: {}, request_id: 'r9' },
            },
          }
        : { status: 200, body: page([masjid]) },
    );
    await renderApp('/sub-committees');
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByText('Boom')).toBeInTheDocument();
    expect(within(alert).getByText('Ref: r9')).toBeInTheDocument();
    fail = false;
    await userEvent.click(within(alert).getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('cell', { name: /^Juma Masjid/ })).toBeInTheDocument();
  });

  it('creates with one request even on double click and shows server field errors', async () => {
    const user = userEvent.setup();
    let posts = 0;
    const calls = mockApi((_url, init) => {
      if (init.method === 'POST') {
        posts += 1;
        return posts === 1
          ? {
              status: 422,
              body: {
                error: {
                  code: 'validation_error',
                  message: 'Some fields need attention.',
                  fields: { code: ['Use 2 to 6 letters, for example MSJ.'] },
                  request_id: 'x',
                },
              },
            }
          : { status: 201, body: { ...masjid, id: '2', name: 'Madrassa', code: 'MDR' } };
      }
      return { status: 200, body: page([masjid]) };
    });
    await renderApp('/sub-committees');
    await user.click(await screen.findByRole('button', { name: 'Add sub-committee' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Madrassa');
    await user.type(within(dialog).getByLabelText(/Short code/), 'M1');
    await user.click(within(dialog).getByRole('button', { name: 'Save' }));
    const codeInput = within(dialog).getByLabelText(/Short code/);
    await waitFor(() => expect(codeInput).toHaveAttribute('aria-invalid', 'true'));
    expect(within(dialog).getByText('Use 2 to 6 letters, for example MSJ.')).toBeInTheDocument();

    await user.clear(codeInput);
    await user.type(codeInput, 'mdr');
    expect(codeInput).toHaveValue('MDR');
    const save = within(dialog).getByRole('button', { name: 'Save' });
    await user.dblClick(save);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const postCalls = calls.filter((c) => c.method === 'POST');
    expect(postCalls).toHaveLength(2); // the rejected one and exactly one successful create
    expect(postCalls[1].body).toMatchObject({ name: 'Madrassa', code: 'MDR', kind: 'masjid' });
    expect(postCalls[0].headers['Idempotency-Key']).not.toBe(
      postCalls[1].headers['Idempotency-Key'],
    );
    expect(await screen.findByText('Sub-committee added.')).toBeInTheDocument();
  });

  it('asks for confirmation before deleting', async () => {
    const user = userEvent.setup();
    const calls = mockApi((_url, init) =>
      init.method === 'DELETE' ? { status: 204 } : { status: 200, body: page([masjid]) },
    );
    await renderApp('/sub-committees');
    await user.click(await screen.findByRole('button', { name: 'Delete Juma Masjid' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(within(dialog).getByText('Delete Juma Masjid?')).toBeInTheDocument();
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false);
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === 'DELETE' && c.url.endsWith(masjid.id))).toBe(true),
    );
  });

  it('sends search and filters to the server', async () => {
    const user = userEvent.setup();
    const calls = mockApi(() => ({ status: 200, body: page([masjid]) }));
    await renderApp('/sub-committees');
    await user.type(await screen.findByLabelText('Search'), 'juma');
    await user.click(screen.getAllByRole('button', { name: 'Search' })[0]);
    await waitFor(() => expect(calls.at(-1)?.url).toContain('q=juma'));
  });
});
