import { keepPreviousData, useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { FormError, TextField } from '../../components/ui/Field';
import { FormDialog } from '../../components/ui/FormDialog';
import { Pagination } from '../../components/ui/Pagination';
import { useToast } from '../../components/ui/Toast';
import { apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import type { NamedMaster, Page } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';

export type ExtraField = 'ward_no' | 'order';

interface Props {
  /** Heading of this list (h1 for a page, h2 for a panel). */
  title: string;
  headingLevel?: 1 | 2;
  menu: string;
  /** GET for the list and POST to create. */
  listPath: string;
  /** PATCH / DELETE base for one item; restore is `${itemBase}/{id}/restore`. */
  itemBase: string;
  queryKey: readonly unknown[];
  extra?: ExtraField;
  /** Paginated lists get a search box and pages; panel lists return a plain array. */
  paginated?: boolean;
  emptyText: string;
  addLabel: string;
  selectedId?: string | null;
  onSelect?: (item: NamedMaster) => void;
}

interface FormState {
  name: string;
  name_ml: string;
  is_active: boolean;
  extra: string;
}

const EMPTY: FormState = { name: '', name_ml: '', is_active: true, extra: '' };

/** List + add/edit/delete/restore for the simple named masters (designations, areas, education). */
export function MasterList({
  title,
  headingLevel = 1,
  menu,
  listPath,
  itemBase,
  queryKey,
  extra,
  paginated = false,
  emptyText,
  addLabel,
  selectedId,
  onSelect,
}: Props) {
  const { t } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const [q, setQ] = useState('');
  const [search, setSearch] = useState('');
  const [showDeleted, setShowDeleted] = useState(false);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<NamedMaster | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<FormState>(EMPTY);
  const [toDelete, setToDelete] = useState<NamedMaster | null>(null);

  const params = new URLSearchParams();
  if (paginated) {
    params.set('page', String(page));
    params.set('page_size', '25');
  }
  if (search) params.set('q', search);
  if (showDeleted) params.set('include_deleted', 'true');
  const qs = params.toString();

  const list = useQuery({
    queryKey: [...queryKey, qs],
    queryFn: () =>
      apiRequest<Page<NamedMaster> | NamedMaster[]>(`${listPath}${qs ? `?${qs}` : ''}`),
    placeholderData: keepPreviousData,
  });

  const save = useApiMutation<Record<string, unknown>, NamedMaster>(
    editing ? 'PATCH' : 'POST',
    editing ? `${itemBase}/${editing.id}` : listPath,
    [queryKey],
  );
  const remove = useApiMutation<void, void>('DELETE', () => `${itemBase}/${toDelete?.id}`, [
    queryKey,
  ]);
  const restore = useApiMutation<string, NamedMaster>('POST', (id) => `${itemBase}/${id}/restore`, [
    queryKey,
  ]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY);
    save.reset();
    setFormOpen(true);
  };
  const openEdit = (item: NamedMaster) => {
    setEditing(item);
    const value = extra ? item[extra] : null;
    setForm({
      name: item.name,
      name_ml: item.name_ml,
      is_active: item.is_active,
      extra: value === null || value === undefined ? '' : String(value),
    });
    save.reset();
    setFormOpen(true);
  };
  const submit = () => {
    const body: Record<string, unknown> = {
      name: form.name,
      name_ml: form.name_ml,
      is_active: form.is_active,
    };
    if (extra === 'ward_no') body.ward_no = form.extra.trim() ? Number(form.extra) : null;
    if (extra === 'order') body.order = form.extra.trim() ? Number(form.extra) : 0;
    if (editing) body.version = editing.version;
    save.mutate(body, {
      onSuccess: () => {
        setFormOpen(false);
        notify(t(editing ? 'masters.updated' : 'masters.created', { name: form.name.trim() }));
      },
    });
  };

  const items = list.data ? (Array.isArray(list.data) ? list.data : list.data.items) : [];
  const Heading = headingLevel === 1 ? 'h1' : 'h2';
  const headingId = `${listPath.replace(/[^a-z]/gi, '-')}-title`;

  return (
    <section aria-labelledby={headingId} className={headingLevel === 2 ? 'min-w-0' : undefined}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <Heading
          id={headingId}
          className={headingLevel === 1 ? 'text-2xl font-semibold' : 'text-lg font-semibold'}
        >
          {title}
        </Heading>
        {can(menu, 'add') && (
          <Button onClick={openCreate}>
            <Plus className="size-4" aria-hidden="true" />
            {addLabel}
          </Button>
        )}
      </div>

      <form
        role="search"
        aria-label={title}
        className={clsx(
          'mb-3 grid gap-3 rounded-lg border border-slate-200 bg-white p-3',
          paginated && 'sm:grid-cols-[1fr_auto_auto] sm:items-end',
        )}
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(q.trim());
        }}
      >
        {paginated && (
          <TextField
            label={t('actions.search')}
            value={q}
            maxLength={60}
            onChange={(e) => setQ(e.target.value)}
          />
        )}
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
        {paginated && (
          <Button type="submit" variant="secondary">
            {t('actions.search')}
          </Button>
        )}
      </form>

      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState
          message={list.error.message}
          requestId={(list.error as { requestId?: string }).requestId}
          onRetry={() => void list.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState description={emptyText} />
      ) : (
        <>
          <ul className="divide-y divide-slate-200 overflow-hidden rounded-lg border border-slate-200 bg-white">
            {items.map((item) => {
              const selected = selectedId === item.id;
              return (
                <li
                  key={item.id}
                  className={clsx(
                    'flex flex-wrap items-center justify-between gap-2 px-4 py-3',
                    selected && 'bg-brand-50',
                  )}
                >
                  <div className="min-w-0 flex-1">
                    {onSelect && !item.is_deleted ? (
                      <button
                        type="button"
                        aria-pressed={selected}
                        className="text-left font-medium text-brand-800 underline-offset-2 hover:underline"
                        onClick={() => onSelect(item)}
                      >
                        {item.name}
                      </button>
                    ) : (
                      <span className="font-medium">{item.name}</span>
                    )}
                    {item.name_ml && (
                      <span lang="ml" className="block text-sm text-slate-600">
                        {item.name_ml}
                      </span>
                    )}
                    <span className="block text-xs text-slate-600">
                      {extra === 'ward_no' && item.ward_no
                        ? `${t('masters.wardNo')} ${item.ward_no} · `
                        : ''}
                      {item.is_deleted
                        ? t('common.deleted')
                        : item.is_active
                          ? t('common.active')
                          : t('common.inactive')}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {item.is_deleted ? (
                      can(menu, 'delete') && (
                        <Button
                          aria-label={`${t('actions.restore')} ${item.name}`}
                          variant="secondary"
                          loading={restore.isPending && restore.variables === item.id}
                          onClick={() =>
                            restore.mutate(item.id, {
                              onSuccess: () => notify(t('masters.restored', { name: item.name })),
                              onError: (err) => notify(err.message),
                            })
                          }
                        >
                          {t('actions.restore')}
                        </Button>
                      )
                    ) : (
                      <>
                        {can(menu, 'edit') && (
                          <Button
                            aria-label={`${t('actions.edit')} ${item.name}`}
                            variant="secondary"
                            onClick={() => openEdit(item)}
                          >
                            {t('actions.edit')}
                          </Button>
                        )}
                        {can(menu, 'delete') && (
                          <Button
                            aria-label={`${t('actions.delete')} ${item.name}`}
                            variant="ghost"
                            className="text-red-700"
                            onClick={() => {
                              remove.reset();
                              setToDelete(item);
                            }}
                          >
                            {t('actions.delete')}
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          {paginated && list.data && !Array.isArray(list.data) && (
            <Pagination
              page={list.data.page}
              pageSize={list.data.page_size}
              total={list.data.total}
              onPage={setPage}
            />
          )}
        </>
      )}

      <FormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={editing ? `${t('actions.edit')}: ${editing.name}` : addLabel}
        submitLabel={t('actions.save')}
        onSubmit={submit}
        busy={save.isPending}
      >
        <FormError message={save.formError} />
        <TextField
          label={t('masters.name')}
          required
          maxLength={120}
          value={form.name}
          error={save.fieldErrors.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <TextField
          label={t('masters.nameMl')}
          lang="ml"
          maxLength={120}
          value={form.name_ml}
          error={save.fieldErrors.name_ml}
          onChange={(e) => setForm({ ...form, name_ml: e.target.value })}
        />
        {extra && (
          <TextField
            label={t(extra === 'ward_no' ? 'masters.wardNo' : 'masters.order')}
            type="number"
            inputMode="numeric"
            min={extra === 'ward_no' ? 1 : 0}
            max={999}
            hint={t(extra === 'ward_no' ? 'masters.wardHint' : 'masters.orderHint')}
            value={form.extra}
            error={save.fieldErrors[extra]}
            onChange={(e) => setForm({ ...form, extra: e.target.value })}
          />
        )}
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
        title={t('masters.deleteTitle', { name: toDelete?.name ?? '' })}
        description={remove.formError ?? t('masters.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              notify(t('masters.deleted', { name: toDelete?.name ?? '' }));
              setToDelete(null);
            },
          })
        }
      />
    </section>
  );
}
