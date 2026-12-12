import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../components/states/States';
import { Button } from '../components/ui/Button';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../components/ui/Field';
import { FormDialog } from '../components/ui/FormDialog';
import { Pagination } from '../components/ui/Pagination';
import { useToast } from '../components/ui/Toast';
import { LANGUAGES } from '../i18n';
import { apiRequest, type ApiError } from '../lib/api';
import { useCan, useMe } from '../lib/auth';
import { formatDateTime } from '../lib/format';
import type { Page, Role, SubCommittee, UserRow } from '../lib/types';
import { useApiMutation } from '../lib/useApiMutation';

const LIST_KEY = ['users'];

interface FormState {
  username: string;
  full_name: string;
  email: string;
  phone: string;
  language: 'en' | 'ml';
  role_id: string;
  sub_committee_ids: string[];
  password: string;
}

const EMPTY: FormState = {
  username: '',
  full_name: '',
  email: '',
  phone: '',
  language: 'en',
  role_id: '',
  sub_committee_ids: [],
  password: '',
};

type Pending = { kind: 'deactivate' | 'mfa'; user: UserRow } | null;

export function UsersPage() {
  const { t } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const me = useMe().data;
  const [q, setQ] = useState('');
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<UserRow | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<FormState>(EMPTY);
  const [pending, setPending] = useState<Pending>(null);
  const [resetFor, setResetFor] = useState<UserRow | null>(null);
  const [tempPassword, setTempPassword] = useState('');

  const params = new URLSearchParams({ page: String(page), page_size: '25' });
  if (search) params.set('q', search);
  if (roleFilter) params.set('role', roleFilter);

  const list = useQuery({
    queryKey: [...LIST_KEY, params.toString()],
    queryFn: () => apiRequest<Page<UserRow>>(`/users?${params}`),
    placeholderData: keepPreviousData,
  });
  const roles = useQuery({ queryKey: ['roles'], queryFn: () => apiRequest<Role[]>('/roles') });
  const committees = useQuery({
    queryKey: ['sub-committees', 'all-active'],
    queryFn: () => apiRequest<Page<SubCommittee>>('/sub-committees?page_size=100&is_active=true'),
  });

  const save = useApiMutation<Partial<FormState> & { version?: number }, UserRow>(
    editing ? 'PATCH' : 'POST',
    editing ? `/users/${editing.id}` : '/users',
    [LIST_KEY],
  );
  const toggle = useApiMutation<{ id: string; active: boolean }, UserRow>(
    'POST',
    (b) => `/users/${b.id}/${b.active ? 'activate' : 'deactivate'}`,
    [LIST_KEY],
  );
  const resetMfa = useApiMutation<string, UserRow>('POST', (id) => `/users/${id}/reset-mfa`, [
    LIST_KEY,
  ]);
  const resetPassword = useApiMutation<{ password: string }, UserRow>(
    'POST',
    () => `/users/${resetFor?.id}/reset-password`,
    [LIST_KEY],
  );

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY);
    save.reset();
    setFormOpen(true);
  };
  const openEdit = (u: UserRow) => {
    setEditing(u);
    setForm({
      ...EMPTY,
      username: u.username,
      full_name: u.full_name,
      email: u.email,
      phone: u.phone,
      language: u.language,
      role_id: u.role?.id ?? '',
      sub_committee_ids: u.sub_committees.map((s) => s.id),
    });
    save.reset();
    setFormOpen(true);
  };
  const isSelf = editing !== null && editing.id === me?.id;
  const submit = () => {
    const base = {
      full_name: form.full_name,
      email: form.email || undefined,
      phone: form.phone,
      language: form.language,
    };
    const scope = isSelf
      ? {}
      : { role_id: form.role_id, sub_committee_ids: form.sub_committee_ids };
    const body = editing
      ? { ...base, ...scope, email: form.email || null, version: editing.version }
      : { ...base, ...scope, username: form.username, password: form.password };
    save.mutate(body as Partial<FormState>, {
      onSuccess: () => {
        setFormOpen(false);
        notify(t(editing ? 'users.updated' : 'users.created'));
      },
    });
  };
  const toggleScope = (id: string, on: boolean) =>
    setForm({
      ...form,
      sub_committee_ids: on
        ? [...form.sub_committee_ids, id]
        : form.sub_committee_ids.filter((x) => x !== id),
    });

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('users.title')}
        </h1>
        {can('users', 'add') && (
          <Button onClick={openCreate}>
            <Plus className="size-4" aria-hidden="true" />
            {t('users.add')}
          </Button>
        )}
      </div>

      <form
        role="search"
        className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[1fr_14rem_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(q.trim());
        }}
      >
        <TextField
          label={t('actions.search')}
          value={q}
          maxLength={60}
          onChange={(e) => setQ(e.target.value)}
        />
        <SelectField
          label={t('users.role')}
          value={roleFilter}
          onChange={(e) => {
            setPage(1);
            setRoleFilter(e.target.value);
          }}
        >
          <option value="">{t('users.allRoles')}</option>
          {roles.data?.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </SelectField>
        <Button type="submit" variant="secondary">
          {t('actions.search')}
        </Button>
      </form>

      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState
          message={list.error.message}
          requestId={(list.error as ApiError).requestId}
          onRetry={() => void list.refetch()}
        />
      ) : list.data.total === 0 ? (
        <EmptyState description={t('users.empty')} />
      ) : (
        <>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">{t('users.title')}</caption>
              <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('users.fullName')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('users.role')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('users.subCommittees')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('common.status')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('users.lastLogin')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t('common.actions')}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {list.data.items.map((u) => {
                  const name = u.full_name || u.username;
                  const self = u.id === me?.id;
                  const locked = u.is_superuser && !me?.is_superuser;
                  return (
                    <tr key={u.id} className="block p-4 md:table-row md:p-0">
                      <td className="block break-words md:table-cell md:px-4 md:py-3">
                        <span className="font-medium">{name}</span>
                        <span className="block text-slate-600">
                          {u.username}
                          {u.email && ` · ${u.email}`}
                        </span>
                      </td>
                      <td className="block md:table-cell md:px-4 md:py-3">
                        {u.role?.name ?? '—'}
                        <span className="block text-xs text-slate-600">
                          {t('users.mfa')}: {u.mfa_enabled ? t('users.on') : t('users.off')}
                        </span>
                      </td>
                      <td className="block md:table-cell md:px-4 md:py-3">
                        {u.sub_committees.map((s) => s.code).join(', ') || '—'}
                      </td>
                      <td className="block md:table-cell md:px-4 md:py-3">
                        {u.is_active ? t('common.active') : t('common.inactive')}
                      </td>
                      <td className="block md:table-cell md:px-4 md:py-3">
                        {u.last_login ? formatDateTime(u.last_login) : t('users.never')}
                      </td>
                      <td className="mt-2 block md:mt-0 md:table-cell md:px-4 md:py-3 md:text-right">
                        {!locked && (
                          <div className="flex flex-wrap gap-2 md:justify-end">
                            {can('users', 'edit') && (
                              <Button
                                aria-label={`${t('actions.edit')} ${name}`}
                                variant="secondary"
                                onClick={() => openEdit(u)}
                              >
                                {t('actions.edit')}
                              </Button>
                            )}
                            {can('users', 'edit') && (
                              <Button
                                aria-label={`${t('users.resetPassword')} ${name}`}
                                variant="ghost"
                                onClick={() => {
                                  setTempPassword('');
                                  resetPassword.reset();
                                  setResetFor(u);
                                }}
                              >
                                {t('users.resetPassword')}
                              </Button>
                            )}
                            {can('users', 'edit') && u.mfa_enabled && (
                              <Button
                                aria-label={`${t('users.resetMfa')} ${name}`}
                                variant="ghost"
                                onClick={() => setPending({ kind: 'mfa', user: u })}
                              >
                                {t('users.resetMfa')}
                              </Button>
                            )}
                            {!self && u.is_active && can('users', 'delete') && (
                              <Button
                                aria-label={`${t('users.deactivate')} ${name}`}
                                variant="ghost"
                                className="text-red-700"
                                onClick={() => setPending({ kind: 'deactivate', user: u })}
                              >
                                {t('users.deactivate')}
                              </Button>
                            )}
                            {!self && !u.is_active && can('users', 'edit') && (
                              <Button
                                aria-label={`${t('users.activate')} ${name}`}
                                variant="secondary"
                                loading={toggle.isPending && toggle.variables?.id === u.id}
                                onClick={() =>
                                  toggle.mutate(
                                    { id: u.id, active: true },
                                    {
                                      onSuccess: () => notify(t('users.activated')),
                                      onError: (e) => notify(e.message, 'error'),
                                    },
                                  )
                                }
                              >
                                {t('users.activate')}
                              </Button>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination
            page={list.data.page}
            pageSize={list.data.page_size}
            total={list.data.total}
            onPage={setPage}
          />
        </>
      )}

      <FormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={t(editing ? 'users.edit' : 'users.add')}
        submitLabel={t('actions.save')}
        onSubmit={submit}
        busy={save.isPending}
      >
        <FormError message={save.formError} />
        <TextField
          label={t('users.username')}
          required
          maxLength={40}
          autoComplete="off"
          disabled={editing !== null}
          value={form.username}
          error={save.fieldErrors.username}
          onChange={(e) => setForm({ ...form, username: e.target.value })}
        />
        <TextField
          label={t('users.fullName')}
          required
          maxLength={120}
          value={form.full_name}
          error={save.fieldErrors.full_name}
          onChange={(e) => setForm({ ...form, full_name: e.target.value })}
        />
        <TextField
          label={t('users.email')}
          type="email"
          maxLength={254}
          value={form.email}
          error={save.fieldErrors.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
        />
        <TextField
          label={t('users.phone')}
          type="tel"
          inputMode="tel"
          maxLength={16}
          value={form.phone}
          error={save.fieldErrors.phone}
          onChange={(e) => setForm({ ...form, phone: e.target.value })}
        />
        <SelectField
          label={t('users.language')}
          value={form.language}
          onChange={(e) => setForm({ ...form, language: e.target.value as 'en' | 'ml' })}
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </SelectField>
        {!isSelf && (
          <>
            <SelectField
              label={t('users.role')}
              required
              value={form.role_id}
              error={save.fieldErrors.role_id}
              onChange={(e) => setForm({ ...form, role_id: e.target.value })}
            >
              <option value="">—</option>
              {roles.data?.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </SelectField>
            <fieldset className="flex flex-col gap-1">
              <legend className="text-sm font-medium text-slate-800">
                {t('users.subCommittees')}
              </legend>
              <p className="text-xs text-slate-600">{t('users.subCommitteesHint')}</p>
              {committees.data?.items.map((c) => (
                <label key={c.id} className="flex min-h-8 items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="size-4"
                    checked={form.sub_committee_ids.includes(c.id)}
                    onChange={(e) => toggleScope(c.id, e.target.checked)}
                  />
                  {c.name} ({c.code})
                </label>
              ))}
              {save.fieldErrors.sub_committee_ids && (
                <p className="text-sm text-red-700">
                  {save.fieldErrors.sub_committee_ids.join(' ')}
                </p>
              )}
            </fieldset>
          </>
        )}
        {!editing && (
          <TextField
            label={t('users.tempPassword')}
            type="password"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={128}
            hint={t('users.tempPasswordHint')}
            value={form.password}
            error={save.fieldErrors.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
        )}
      </FormDialog>

      <FormDialog
        open={resetFor !== null}
        onOpenChange={(o) => !o && setResetFor(null)}
        title={`${t('users.resetPassword')}: ${resetFor?.full_name || resetFor?.username || ''}`}
        submitLabel={t('actions.save')}
        busy={resetPassword.isPending}
        onSubmit={() =>
          resetPassword.mutate(
            { password: tempPassword },
            {
              onSuccess: () => {
                setResetFor(null);
                notify(t('users.passwordReset'));
              },
            },
          )
        }
      >
        <FormError message={resetPassword.formError} />
        <TextField
          label={t('users.tempPassword')}
          type="password"
          autoComplete="new-password"
          required
          minLength={12}
          maxLength={128}
          hint={t('users.tempPasswordHint')}
          value={tempPassword}
          error={resetPassword.fieldErrors.password ?? resetPassword.fieldErrors.new_password}
          onChange={(e) => setTempPassword(e.target.value)}
        />
      </FormDialog>

      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(o) => !o && setPending(null)}
        title={
          pending?.kind === 'mfa'
            ? t('users.resetMfaTitle', { name: pending.user.full_name || pending.user.username })
            : t('users.deactivateTitle', {
                name: pending?.user.full_name || pending?.user.username || '',
              })
        }
        description={
          (pending?.kind === 'mfa' ? resetMfa.formError : toggle.formError) ??
          (pending?.kind === 'mfa' ? t('users.resetMfaBody') : t('users.deactivateBody'))
        }
        confirmLabel={pending?.kind === 'mfa' ? t('users.resetMfa') : t('users.deactivate')}
        busy={toggle.isPending || resetMfa.isPending}
        onConfirm={() => {
          if (!pending) return;
          if (pending.kind === 'mfa') {
            resetMfa.mutate(pending.user.id, {
              onSuccess: () => {
                setPending(null);
                notify(t('users.mfaReset'));
              },
            });
          } else {
            toggle.mutate(
              { id: pending.user.id, active: false },
              {
                onSuccess: () => {
                  setPending(null);
                  notify(t('users.deactivated'));
                },
              },
            );
          }
        }}
      />
    </section>
  );
}
