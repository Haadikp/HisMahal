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
import { apiRequest } from '../lib/api';
import { useCan } from '../lib/auth';
import type { Page, SubCommittee, SubCommitteeKind } from '../lib/types';
import { useApiMutation } from '../lib/useApiMutation';

const KINDS: SubCommitteeKind[] = ['masjid', 'madrassa', 'school', 'association', 'other'];
const LIST_KEY = ['sub-committees'];

interface FormState {
  name: string;
  name_ml: string;
  kind: SubCommitteeKind;
  code: string;
  is_active: boolean;
}

const EMPTY: FormState = { name: '', name_ml: '', kind: 'masjid', code: '', is_active: true };

export function SubCommitteesPage() {
  const { t } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const [q, setQ] = useState('');
  const [search, setSearch] = useState('');
  const [kind, setKind] = useState('');
  const [showDeleted, setShowDeleted] = useState(false);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<SubCommittee | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<FormState>(EMPTY);
  const [toDelete, setToDelete] = useState<SubCommittee | null>(null);

  const params = new URLSearchParams({ page: String(page), page_size: '25' });
  if (search) params.set('q', search);
  if (kind) params.set('kind', kind);
  if (showDeleted) params.set('include_deleted', 'true');

  const list = useQuery({
    queryKey: [...LIST_KEY, params.toString()],
    queryFn: () => apiRequest<Page<SubCommittee>>(`/sub-committees?${params}`),
    placeholderData: keepPreviousData,
  });

  const save = useApiMutation<FormState & { version?: number }, SubCommittee>(
    editing ? 'PATCH' : 'POST',
    editing ? `/sub-committees/${editing.id}` : '/sub-committees',
    [LIST_KEY],
  );
  const remove = useApiMutation<void, void>('DELETE', () => `/sub-committees/${toDelete?.id}`, [
    LIST_KEY,
  ]);
  const restore = useApiMutation<string, SubCommittee>(
    'POST',
    (id) => `/sub-committees/${id}/restore`,
    [LIST_KEY],
  );

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY);
    save.reset();
    setFormOpen(true);
  };
  const openEdit = (sc: SubCommittee) => {
    setEditing(sc);
    setForm({
      name: sc.name,
      name_ml: sc.name_ml,
      kind: sc.kind,
      code: sc.code,
      is_active: sc.is_active,
    });
    save.reset();
    setFormOpen(true);
  };
  const submit = () => {
    const body = editing ? { ...form, version: editing.version } : form;
    save.mutate(body, {
      onSuccess: () => {
        setFormOpen(false);
        notify(t(editing ? 'subCommittees.updated' : 'subCommittees.created'));
      },
    });
  };

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('subCommittees.title')}
        </h1>
        {can('sub_committees', 'add') && (
          <Button onClick={openCreate}>
            <Plus className="size-4" aria-hidden="true" />
            {t('subCommittees.add')}
          </Button>
        )}
      </div>

      <form
        role="search"
        className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[1fr_12rem_auto_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(q.trim());
        }}
      >
        <TextField
          label={t('actions.search')}
          value={q}
          maxLength={100}
          onChange={(e) => setQ(e.target.value)}
        />
        <SelectField
          label={t('subCommittees.kind')}
          value={kind}
          onChange={(e) => {
            setPage(1);
            setKind(e.target.value);
          }}
        >
          <option value="">{t('common.all')}</option>
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {t(`subCommittees.kinds.${k}`)}
            </option>
          ))}
        </SelectField>
        <label className="flex min-h-10 items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4"
            checked={showDeleted}
            onChange={(e) => {
              setPage(1);
              setShowDeleted(e.target.checked);
            }}
          />
          {t('common.showDeleted')}
        </label>
        <Button type="submit" variant="secondary">
          {t('actions.search')}
        </Button>
      </form>

      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState
          message={list.error.message}
          requestId={(list.error as { requestId?: string }).requestId}
          onRetry={() => void list.refetch()}
        />
      ) : list.data.total === 0 ? (
        <EmptyState
          description={t('subCommittees.empty')}
          action={
            can('sub_committees', 'add') ? (
              <Button onClick={openCreate}>{t('subCommittees.add')}</Button>
            ) : undefined
          }
        />
      ) : (
        <>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">{t('subCommittees.title')}</caption>
              <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('subCommittees.name')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('subCommittees.code')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('subCommittees.kind')}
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
                {list.data.items.map((sc) => (
                  <tr key={sc.id} className="block p-4 md:table-row md:p-0">
                    <td className="block break-words md:table-cell md:px-4 md:py-3">
                      <span className="font-medium">{sc.name}</span>
                      {sc.name_ml && (
                        <span lang="ml" className="block text-slate-600">
                          {sc.name_ml}
                        </span>
                      )}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      <span className="text-slate-600 md:hidden">{t('subCommittees.code')}: </span>
                      {sc.code}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {t(`subCommittees.kinds.${sc.kind}`)}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {sc.is_deleted
                        ? t('common.deleted')
                        : sc.is_active
                          ? t('common.active')
                          : t('common.inactive')}
                    </td>
                    <td className="mt-2 block md:mt-0 md:table-cell md:px-4 md:py-3 md:text-right">
                      <div className="flex flex-wrap gap-2 md:justify-end">
                        {sc.is_deleted ? (
                          can('sub_committees', 'delete') && (
                            <Button
                              aria-label={`${t('actions.restore')} ${sc.name}`}
                              variant="secondary"
                              loading={restore.isPending && restore.variables === sc.id}
                              onClick={() =>
                                restore.mutate(sc.id, {
                                  onSuccess: () => notify(t('subCommittees.restored')),
                                })
                              }
                            >
                              {t('actions.restore')}
                            </Button>
                          )
                        ) : (
                          <>
                            {can('sub_committees', 'edit') && (
                              <Button
                                aria-label={`${t('actions.edit')} ${sc.name}`}
                                variant="secondary"
                                onClick={() => openEdit(sc)}
                              >
                                {t('actions.edit')}
                              </Button>
                            )}
                            {can('sub_committees', 'delete') && (
                              <Button
                                aria-label={`${t('actions.delete')} ${sc.name}`}
                                variant="ghost"
                                className="text-red-700"
                                onClick={() => setToDelete(sc)}
                              >
                                {t('actions.delete')}
                              </Button>
                            )}
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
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
        title={t(editing ? 'subCommittees.edit' : 'subCommittees.add')}
        submitLabel={t('actions.save')}
        onSubmit={submit}
        busy={save.isPending}
      >
        <FormError message={save.formError} />
        <TextField
          label={t('subCommittees.name')}
          required
          maxLength={120}
          value={form.name}
          error={save.fieldErrors.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <TextField
          label={t('subCommittees.nameMl')}
          lang="ml"
          maxLength={120}
          value={form.name_ml}
          error={save.fieldErrors.name_ml}
          onChange={(e) => setForm({ ...form, name_ml: e.target.value })}
        />
        <SelectField
          label={t('subCommittees.kind')}
          required
          value={form.kind}
          error={save.fieldErrors.kind}
          onChange={(e) => setForm({ ...form, kind: e.target.value as SubCommitteeKind })}
        >
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {t(`subCommittees.kinds.${k}`)}
            </option>
          ))}
        </SelectField>
        <TextField
          label={t('subCommittees.code')}
          required
          maxLength={6}
          autoCapitalize="characters"
          hint={t('subCommittees.codeHint')}
          value={form.code}
          error={save.fieldErrors.code}
          onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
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
        onOpenChange={(open) => !open && setToDelete(null)}
        title={t('subCommittees.deleteTitle', { name: toDelete?.name ?? '' })}
        description={remove.formError ?? t('subCommittees.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setToDelete(null);
              notify(t('subCommittees.deleted'));
            },
          })
        }
      />
    </section>
  );
}
