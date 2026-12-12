import { useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorState, LoadingState } from '../components/states/States';
import { Button } from '../components/ui/Button';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../components/ui/Field';
import { FormDialog } from '../components/ui/FormDialog';
import { useToast } from '../components/ui/Toast';
import { apiRequest, type ApiError } from '../lib/api';
import { MY_MENU_KEY, useCan } from '../lib/auth';
import { labelOf } from '../lib/menu';
import type { MenuRow } from '../lib/types';
import { useApiMutation } from '../lib/useApiMutation';

interface MenuForm {
  code: string;
  parent_id: string;
  label_en: string;
  label_ml: string;
  route: string;
  icon: string;
  order: number;
  is_active: boolean;
}
const EMPTY: MenuForm = {
  code: '',
  parent_id: '',
  label_en: '',
  label_ml: '',
  route: '',
  icon: '',
  order: 0,
  is_active: true,
};

/** Parents first, each followed by its sub menus, in display order. */
function ordered(rows: MenuRow[]): { row: MenuRow; depth: number }[] {
  const tops = rows.filter((r) => !r.parent_id);
  return tops.flatMap((top) => [
    { row: top, depth: 0 },
    ...rows.filter((r) => r.parent_id === top.id).map((row) => ({ row, depth: 1 })),
  ]);
}

export function MenusPage() {
  const { t, i18n } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const menus = useQuery({ queryKey: ['menus'], queryFn: () => apiRequest<MenuRow[]>('/menus') });
  const routes = useQuery({
    queryKey: ['menus', 'routes'],
    queryFn: () => apiRequest<{ route: string; label: string }[]>('/menus/routes'),
  });
  const [editing, setEditing] = useState<MenuRow | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<MenuForm>(EMPTY);
  const [toDelete, setToDelete] = useState<MenuRow | null>(null);
  const invalidate = [['menus'], MY_MENU_KEY];
  const save = useApiMutation<Record<string, unknown>, MenuRow>(
    editing ? 'PATCH' : 'POST',
    editing ? `/menus/${editing.id}` : '/menus',
    invalidate,
  );
  const remove = useApiMutation<void, void>('DELETE', () => `/menus/${toDelete?.id}`, invalidate);

  const openForm = (row: MenuRow | null) => {
    setEditing(row);
    setForm(
      row
        ? {
            code: row.code,
            parent_id: row.parent_id ?? '',
            label_en: row.label_en,
            label_ml: row.label_ml,
            route: row.route,
            icon: row.icon,
            order: row.order,
            is_active: row.is_active,
          }
        : EMPTY,
    );
    save.reset();
    setFormOpen(true);
  };
  const submit = () => {
    const { code, parent_id, route, ...rest } = form;
    const common = { ...rest, parent_id: parent_id || null };
    const body = editing
      ? { ...common, ...(editing.is_system ? {} : { route }), version: editing.version }
      : { ...common, code, route };
    save.mutate(body, {
      onSuccess: () => {
        setFormOpen(false);
        notify(t(editing ? 'menus.updated' : 'menus.created'));
      },
    });
  };

  if (menus.isPending) return <LoadingState />;
  if (menus.isError) {
    return (
      <ErrorState
        message={menus.error.message}
        requestId={(menus.error as ApiError).requestId}
        onRetry={() => void menus.refetch()}
      />
    );
  }
  const groups = menus.data.filter((m) => !m.parent_id && !m.route && m.id !== editing?.id);

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('menus.title')}
        </h1>
        {can('menus', 'add') && (
          <Button onClick={() => openForm(null)}>
            <Plus className="size-4" aria-hidden="true" />
            {t('menus.add')}
          </Button>
        )}
      </div>
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">{t('menus.title')}</caption>
          <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
            <tr>
              <th scope="col" className="px-4 py-3">
                {t('menus.labelEn')}
              </th>
              <th scope="col" className="px-4 py-3">
                {t('menus.code')}
              </th>
              <th scope="col" className="px-4 py-3">
                {t('menus.route')}
              </th>
              <th scope="col" className="px-4 py-3">
                {t('common.status')}
              </th>
              <th scope="col" className="px-4 py-3 text-right">
                {t('common.actions')}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {ordered(menus.data).map(({ row, depth }) => {
              const label = labelOf(row, i18n.language);
              return (
                <tr key={row.id} className="block p-4 md:table-row md:p-0">
                  <td className="block md:table-cell md:px-4 md:py-3">
                    <span className={depth ? 'pl-6' : 'font-semibold'}>{label}</span>
                    {row.is_system && (
                      <span className="ml-2 rounded bg-slate-200 px-2 py-0.5 text-xs">
                        {t('menus.system')}
                      </span>
                    )}
                  </td>
                  <td className="block font-mono text-xs md:table-cell md:px-4 md:py-3">
                    {row.code}
                  </td>
                  <td className="block md:table-cell md:px-4 md:py-3">
                    {row.route || t('menus.group')}
                  </td>
                  <td className="block md:table-cell md:px-4 md:py-3">
                    {row.is_active ? t('common.active') : t('common.inactive')}
                  </td>
                  <td className="mt-2 block md:mt-0 md:table-cell md:px-4 md:py-3 md:text-right">
                    <div className="flex flex-wrap gap-2 md:justify-end">
                      {can('menus', 'edit') && (
                        <Button
                          variant="secondary"
                          aria-label={`${t('actions.edit')} ${label}`}
                          onClick={() => openForm(row)}
                        >
                          {t('actions.edit')}
                        </Button>
                      )}
                      {can('menus', 'delete') && !row.is_system && (
                        <Button
                          variant="ghost"
                          className="text-red-700"
                          aria-label={`${t('actions.delete')} ${label}`}
                          onClick={() => {
                            remove.reset();
                            setToDelete(row);
                          }}
                        >
                          {t('actions.delete')}
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <FormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={t(editing ? 'menus.edit' : 'menus.add')}
        submitLabel={t('actions.save')}
        onSubmit={submit}
        busy={save.isPending}
      >
        <FormError message={save.formError} />
        <TextField
          label={t('menus.code')}
          required
          maxLength={40}
          disabled={editing !== null}
          hint={t('menus.codeHint')}
          value={form.code}
          error={save.fieldErrors.code}
          onChange={(e) => setForm({ ...form, code: e.target.value.toLowerCase() })}
        />
        <TextField
          label={t('menus.labelEn')}
          required
          maxLength={60}
          value={form.label_en}
          error={save.fieldErrors.label_en}
          onChange={(e) => setForm({ ...form, label_en: e.target.value })}
        />
        <TextField
          label={t('menus.labelMl')}
          lang="ml"
          maxLength={60}
          value={form.label_ml}
          error={save.fieldErrors.label_ml}
          onChange={(e) => setForm({ ...form, label_ml: e.target.value })}
        />
        <SelectField
          label={t('menus.route')}
          value={form.route}
          disabled={editing?.is_system}
          error={save.fieldErrors.route}
          onChange={(e) => setForm({ ...form, route: e.target.value })}
        >
          {(routes.data ?? [{ route: form.route, label: form.route }]).map((r) => (
            <option key={r.route} value={r.route}>
              {r.route ? `${r.label} (${r.route})` : t('menus.group')}
            </option>
          ))}
        </SelectField>
        <SelectField
          label={t('menus.parent')}
          value={form.parent_id}
          error={save.fieldErrors.parent_id}
          onChange={(e) => setForm({ ...form, parent_id: e.target.value })}
        >
          <option value="">{t('menus.topLevel')}</option>
          {groups.map((g) => (
            <option key={g.id} value={g.id}>
              {labelOf(g, i18n.language)}
            </option>
          ))}
        </SelectField>
        <TextField
          label={t('menus.order')}
          type="number"
          min={0}
          max={999}
          value={form.order}
          error={save.fieldErrors.order}
          onChange={(e) => setForm({ ...form, order: Number(e.target.value) })}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4"
            checked={form.is_active}
            onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
          />
          {t('common.active')}
        </label>
      </FormDialog>

      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(o) => !o && setToDelete(null)}
        title={t('menus.deleteTitle', { name: toDelete ? labelOf(toDelete, i18n.language) : '' })}
        description={remove.formError ?? t('menus.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setToDelete(null);
              notify(t('menus.deleted'));
            },
          })
        }
      />
    </section>
  );
}
