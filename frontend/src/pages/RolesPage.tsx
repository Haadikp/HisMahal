import { useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../components/states/States';
import { Button } from '../components/ui/Button';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../components/ui/Field';
import { FormDialog } from '../components/ui/FormDialog';
import { useToast } from '../components/ui/Toast';
import { apiRequest, type ApiError } from '../lib/api';
import { useCan } from '../lib/auth';
import { labelOf } from '../lib/menu';
import { ACTIONS, type Action, type MenuRow, type Role, type RoleDetail } from '../lib/types';
import { useApiMutation } from '../lib/useApiMutation';

const FIELD_GROUPS = ['member_contact', 'aid_data'];

interface RoleForm {
  name: string;
  description: string;
  all_subcommittees: boolean;
  mfa_required: boolean;
  field_groups: string[];
  clone_from: string;
}
const EMPTY: RoleForm = {
  name: '',
  description: '',
  all_subcommittees: false,
  mfa_required: false,
  field_groups: [],
  clone_from: '',
};

function PermissionGrid({ role, menus }: { role: RoleDetail; menus: MenuRow[] }) {
  const { t, i18n } = useTranslation();
  const notify = useToast();
  const canEdit = useCan()('roles', 'edit') && !role.is_system;
  const [grid, setGrid] = useState<Record<string, Action[]>>(role.permissions);
  const save = useApiMutation<{ permissions: Record<string, Action[]> }, RoleDetail>(
    'PUT',
    `/roles/${role.id}/permissions`,
    [['roles']],
  );
  const pages = menus.filter((m) => m.route && m.is_active);
  const groupName = (m: MenuRow) => {
    const parent = menus.find((p) => p.id === m.parent_id);
    return parent ? `${labelOf(parent, i18n.language)} › ` : '';
  };
  const toggle = (code: string, action: Action, on: boolean) => {
    const current = new Set(grid[code] ?? []);
    if (on) {
      current.add(action);
      current.add('view'); // any other action needs view
    } else {
      current.delete(action);
      if (action === 'view') current.clear();
    }
    setGrid({ ...grid, [code]: ACTIONS.filter((a) => current.has(a)) });
  };

  return (
    <div>
      <h2 className="mb-2 text-lg font-semibold">{t('roles.permissions', { name: role.name })}</h2>
      {role.is_system && <p className="mb-2 text-sm text-slate-600">{t('roles.system')}</p>}
      <FormError message={save.formError ?? save.fieldErrors.permissions?.join(' ')} />
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">{t('roles.permissions', { name: role.name })}</caption>
          <thead className="bg-slate-100 text-slate-700">
            <tr>
              <th scope="col" className="px-3 py-2">
                {t('roles.menu')}
              </th>
              {ACTIONS.map((a) => (
                <th key={a} scope="col" className="px-2 py-2 text-center">
                  {t(`roles.actions.${a}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {pages.map((m) => {
              const label = `${groupName(m)}${labelOf(m, i18n.language)}`;
              return (
                <tr key={m.id}>
                  <th scope="row" className="px-3 py-2 font-normal">
                    {label}
                  </th>
                  {ACTIONS.map((a) => (
                    <td key={a} className="px-2 py-2 text-center">
                      <input
                        type="checkbox"
                        className="size-4"
                        aria-label={`${label}: ${t(`roles.actions.${a}`)}`}
                        disabled={!canEdit}
                        checked={role.is_system || (grid[m.code] ?? []).includes(a)}
                        onChange={(e) => toggle(m.code, a, e.target.checked)}
                      />
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {canEdit && (
        <Button
          className="mt-4"
          loading={save.isPending}
          loadingLabel={t('actions.saving')}
          onClick={() =>
            save.mutate(
              { permissions: Object.fromEntries(Object.entries(grid).filter(([, v]) => v.length)) },
              { onSuccess: () => notify(t('roles.permissionsSaved')) },
            )
          }
        >
          {t('roles.savePermissions')}
        </Button>
      )}
    </div>
  );
}

export function RolesPage() {
  const { t } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const roles = useQuery({ queryKey: ['roles'], queryFn: () => apiRequest<Role[]>('/roles') });
  const menus = useQuery({ queryKey: ['menus'], queryFn: () => apiRequest<MenuRow[]>('/menus') });
  const [selected, setSelected] = useState<string>();
  const detail = useQuery({
    queryKey: ['roles', selected],
    queryFn: () => apiRequest<RoleDetail>(`/roles/${selected}`),
    enabled: Boolean(selected),
  });
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Role | null>(null);
  const [form, setForm] = useState<RoleForm>(EMPTY);
  const [toDelete, setToDelete] = useState<Role | null>(null);
  const save = useApiMutation<Partial<RoleForm> & { version?: number }, RoleDetail>(
    editing ? 'PATCH' : 'POST',
    editing ? `/roles/${editing.id}` : '/roles',
    [['roles']],
  );
  const remove = useApiMutation<void, void>('DELETE', () => `/roles/${toDelete?.id}`, [['roles']]);

  const openForm = (role: Role | null) => {
    setEditing(role);
    setForm(
      role
        ? {
            name: role.name,
            description: role.description,
            all_subcommittees: role.all_subcommittees,
            mfa_required: role.mfa_required,
            field_groups: role.field_groups,
            clone_from: '',
          }
        : EMPTY,
    );
    save.reset();
    setFormOpen(true);
  };
  const submit = () => {
    const { clone_from, ...rest } = form;
    const body = editing
      ? { ...rest, version: editing.version }
      : { ...rest, ...(clone_from ? { clone_from } : {}) };
    save.mutate(body, {
      onSuccess: (r) => {
        setFormOpen(false);
        setSelected(r.id);
        notify(t(editing ? 'roles.updated' : 'roles.created'));
      },
    });
  };

  if (roles.isPending || menus.isPending) return <LoadingState />;
  if (roles.isError || menus.isError) {
    const err = (roles.error ?? menus.error) as ApiError;
    return (
      <ErrorState
        message={err.message}
        requestId={err.requestId}
        onRetry={() => {
          void roles.refetch();
          void menus.refetch();
        }}
      />
    );
  }

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('roles.title')}
        </h1>
        {can('roles', 'add') && (
          <Button onClick={() => openForm(null)}>
            <Plus className="size-4" aria-hidden="true" />
            {t('roles.add')}
          </Button>
        )}
      </div>
      <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
        <ul className="divide-y divide-slate-200 self-start rounded-lg border border-slate-200 bg-white">
          {roles.data.map((r) => (
            <li key={r.id} className="p-3">
              <button
                type="button"
                className="w-full text-left"
                aria-pressed={selected === r.id}
                onClick={() => setSelected(r.id)}
              >
                <span className="font-medium aria-pressed:text-brand-800">{r.name}</span>
                <span className="block text-xs text-slate-600">
                  {t('roles.users')}: {r.user_count}
                </span>
              </button>
              {selected === r.id && !r.is_system && (
                <div className="mt-2 flex gap-2">
                  {can('roles', 'edit') && (
                    <Button variant="secondary" onClick={() => openForm(r)}>
                      {t('roles.edit')}
                    </Button>
                  )}
                  {can('roles', 'delete') && (
                    <Button
                      variant="ghost"
                      className="text-red-700"
                      aria-label={`${t('actions.delete')} ${r.name}`}
                      onClick={() => {
                        remove.reset();
                        setToDelete(r);
                      }}
                    >
                      {t('actions.delete')}
                    </Button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
        <div className="min-w-0">
          {!selected ? (
            <EmptyState description={t('roles.select')} />
          ) : detail.isPending ? (
            <LoadingState />
          ) : detail.isError ? (
            <ErrorState
              message={detail.error.message}
              requestId={(detail.error as ApiError).requestId}
              onRetry={() => void detail.refetch()}
            />
          ) : (
            <PermissionGrid
              key={`${detail.data.id}-${detail.data.version}`}
              role={detail.data}
              menus={menus.data}
            />
          )}
        </div>
      </div>

      <FormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={t(editing ? 'roles.edit' : 'roles.add')}
        submitLabel={t('actions.save')}
        onSubmit={submit}
        busy={save.isPending}
      >
        <FormError message={save.formError} />
        <TextField
          label={t('roles.name')}
          required
          maxLength={80}
          value={form.name}
          error={save.fieldErrors.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <TextField
          label={t('roles.description')}
          maxLength={300}
          value={form.description}
          error={save.fieldErrors.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
        {!editing && (
          <SelectField
            label={t('roles.cloneFrom')}
            value={form.clone_from}
            onChange={(e) => setForm({ ...form, clone_from: e.target.value })}
          >
            <option value="">{t('roles.none')}</option>
            {roles.data
              .filter((r) => !r.is_system)
              .map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
          </SelectField>
        )}
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4"
            checked={form.all_subcommittees}
            onChange={(e) => setForm({ ...form, all_subcommittees: e.target.checked })}
          />
          {t('roles.allSubcommittees')}
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4"
            checked={form.mfa_required}
            onChange={(e) => setForm({ ...form, mfa_required: e.target.checked })}
          />
          {t('roles.mfaRequired')}
        </label>
        <fieldset className="flex flex-col gap-1">
          <legend className="text-sm font-medium text-slate-800">{t('roles.fieldGroups')}</legend>
          {FIELD_GROUPS.map((g) => (
            <label key={g} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4"
                checked={form.field_groups.includes(g)}
                onChange={(e) =>
                  setForm({
                    ...form,
                    field_groups: e.target.checked
                      ? [...form.field_groups, g]
                      : form.field_groups.filter((x) => x !== g),
                  })
                }
              />
              {t(`roles.fieldGroupLabels.${g}`)}
            </label>
          ))}
        </fieldset>
      </FormDialog>

      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(o) => !o && setToDelete(null)}
        title={t('roles.deleteTitle', { name: toDelete?.name ?? '' })}
        description={remove.formError ?? t('roles.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setToDelete(null);
              setSelected(undefined);
              notify(t('roles.deleted'));
            },
          })
        }
      />
    </section>
  );
}
