import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Eye, Plus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { FormDialog } from '../../components/ui/FormDialog';
import { Pagination } from '../../components/ui/Pagination';
import { useToast } from '../../components/ui/Toast';
import { apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import { formatDate, formatRupees } from '../../lib/format';
import type { BankAccount, BankAccountType, Page, SubCommittee } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';

const LIST_KEY = ['masters', 'bank-accounts'];
const TYPES: BankAccountType[] = ['savings', 'current', 'fixed', 'other'];

interface FormState {
  sub_committee_id: string;
  bank_name: string;
  branch: string;
  ifsc: string;
  account_no: string;
  account_type: BankAccountType;
  opening_balance: string;
  opening_date: string;
  is_active: boolean;
}

const EMPTY: FormState = {
  sub_committee_id: '',
  bank_name: '',
  branch: '',
  ifsc: '',
  account_no: '',
  account_type: 'savings',
  opening_balance: '0',
  opening_date: '',
  is_active: true,
};

export function BanksPage() {
  const { t } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const [q, setQ] = useState('');
  const [search, setSearch] = useState('');
  const [scFilter, setScFilter] = useState('');
  const [showDeleted, setShowDeleted] = useState(false);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<BankAccount | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<FormState>(EMPTY);
  const [toDelete, setToDelete] = useState<BankAccount | null>(null);
  const [revealed, setRevealed] = useState<Record<string, string>>({});

  const params = new URLSearchParams({ page: String(page), page_size: '25' });
  if (search) params.set('q', search);
  if (scFilter) params.set('sub_committee_id', scFilter);
  if (showDeleted) params.set('include_deleted', 'true');

  const list = useQuery({
    queryKey: [...LIST_KEY, params.toString()],
    queryFn: () => apiRequest<Page<BankAccount>>(`/masters/bank-accounts?${params}`),
    placeholderData: keepPreviousData,
  });
  const subCommittees = useQuery({
    queryKey: ['sub-committees', 'options'],
    queryFn: () => apiRequest<Page<SubCommittee>>('/sub-committees?page_size=100'),
  });

  const save = useApiMutation<Record<string, unknown>, BankAccount>(
    editing ? 'PATCH' : 'POST',
    editing ? `/masters/bank-accounts/${editing.id}` : '/masters/bank-accounts',
    [LIST_KEY],
  );
  const remove = useApiMutation<void, void>(
    'DELETE',
    () => `/masters/bank-accounts/${toDelete?.id}`,
    [LIST_KEY],
  );
  const restore = useApiMutation<string, BankAccount>(
    'POST',
    (id) => `/masters/bank-accounts/${id}/restore`,
    [LIST_KEY],
  );

  const reveal = async (acc: BankAccount) => {
    try {
      const out = await apiRequest<{ account_no: string }>(
        `/masters/bank-accounts/${acc.id}/account-number`,
      );
      setRevealed((r) => ({ ...r, [acc.id]: out.account_no }));
    } catch (err) {
      notify((err as Error).message);
    }
  };

  const openCreate = () => {
    setEditing(null);
    const scs = subCommittees.data?.items.filter((s) => !s.is_deleted) ?? [];
    setForm({ ...EMPTY, sub_committee_id: scs.length === 1 ? scs[0].id : '' });
    save.reset();
    setFormOpen(true);
  };
  const openEdit = (acc: BankAccount) => {
    setEditing(acc);
    setForm({
      sub_committee_id: acc.sub_committee.id,
      bank_name: acc.bank_name,
      branch: acc.branch,
      ifsc: acc.ifsc,
      account_no: '',
      account_type: acc.account_type,
      opening_balance: acc.opening_balance,
      opening_date: acc.opening_date ?? '',
      is_active: acc.is_active,
    });
    save.reset();
    setFormOpen(true);
  };
  const submit = () => {
    const body: Record<string, unknown> = {
      bank_name: form.bank_name,
      branch: form.branch,
      ifsc: form.ifsc,
      account_type: form.account_type,
      opening_balance: form.opening_balance.trim() || '0',
      opening_date: form.opening_date || null,
      is_active: form.is_active,
    };
    if (editing) {
      body.version = editing.version;
      // Leaving the number empty keeps the stored one.
      if (form.account_no.trim()) body.account_no = form.account_no;
    } else {
      body.sub_committee_id = form.sub_committee_id;
      body.account_no = form.account_no;
    }
    save.mutate(body, {
      onSuccess: () => {
        setFormOpen(false);
        notify(t(editing ? 'masters.banks.updated' : 'masters.banks.created'));
      },
    });
  };

  const scOptions = subCommittees.data?.items.filter((s) => !s.is_deleted) ?? [];

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('masters.banks.title')}
        </h1>
        {can('banks', 'add') && (
          <Button onClick={openCreate}>
            <Plus className="size-4" aria-hidden="true" />
            {t('masters.banks.add')}
          </Button>
        )}
      </div>

      <form
        role="search"
        className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[1fr_14rem_auto_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(q.trim());
        }}
      >
        <TextField
          label={t('actions.search')}
          hint={t('masters.banks.searchHint')}
          value={q}
          maxLength={60}
          onChange={(e) => setQ(e.target.value)}
        />
        <SelectField
          label={t('masters.banks.subCommittee')}
          value={scFilter}
          onChange={(e) => {
            setPage(1);
            setScFilter(e.target.value);
          }}
        >
          <option value="">{t('common.all')}</option>
          {scOptions.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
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
        <EmptyState description={t('masters.banks.empty')} />
      ) : (
        <>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">{t('masters.banks.title')}</caption>
              <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('masters.banks.bank')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('masters.banks.accountNo')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('masters.banks.subCommittee')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t('masters.banks.openingBalance')}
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
                {list.data.items.map((acc) => (
                  <tr key={acc.id} className="block p-4 md:table-row md:p-0">
                    <td className="block md:table-cell md:px-4 md:py-3">
                      <span className="font-medium">{acc.bank_name}</span>
                      <span className="block text-slate-600">
                        {[acc.branch, acc.ifsc].filter(Boolean).join(' · ')}
                      </span>
                    </td>
                    <td className="block font-mono md:table-cell md:px-4 md:py-3">
                      {revealed[acc.id] ?? acc.masked_number}
                      {can('banks', 'edit') && !revealed[acc.id] && !acc.is_deleted && (
                        <Button
                          variant="ghost"
                          className="ml-1 px-1"
                          aria-label={t('masters.banks.reveal', { bank: acc.bank_name })}
                          onClick={() => void reveal(acc)}
                        >
                          <Eye className="size-4" aria-hidden="true" />
                        </Button>
                      )}
                      <span className="block font-sans text-xs text-slate-600">
                        {t(`masters.banks.types.${acc.account_type}`)}
                      </span>
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {acc.sub_committee.name}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3 md:text-right">
                      {formatRupees(acc.opening_balance)}
                      {acc.opening_date && (
                        <span className="block text-xs text-slate-600">
                          {t('masters.banks.asOn', { date: formatDate(acc.opening_date) })}
                        </span>
                      )}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {acc.is_deleted
                        ? t('common.deleted')
                        : acc.is_active
                          ? t('common.active')
                          : t('common.inactive')}
                    </td>
                    <td className="mt-2 block md:mt-0 md:table-cell md:px-4 md:py-3 md:text-right">
                      <div className="flex flex-wrap gap-2 md:justify-end">
                        {acc.is_deleted ? (
                          can('banks', 'delete') && (
                            <Button
                              variant="secondary"
                              aria-label={`${t('actions.restore')} ${acc.bank_name} ${acc.masked_number}`}
                              loading={restore.isPending && restore.variables === acc.id}
                              onClick={() =>
                                restore.mutate(acc.id, {
                                  onSuccess: () => notify(t('masters.banks.restored')),
                                  onError: (err) => notify(err.message),
                                })
                              }
                            >
                              {t('actions.restore')}
                            </Button>
                          )
                        ) : (
                          <>
                            {can('banks', 'edit') && (
                              <Button
                                variant="secondary"
                                aria-label={`${t('actions.edit')} ${acc.bank_name} ${acc.masked_number}`}
                                onClick={() => openEdit(acc)}
                              >
                                {t('actions.edit')}
                              </Button>
                            )}
                            {can('banks', 'delete') && (
                              <Button
                                variant="ghost"
                                className="text-red-700"
                                aria-label={`${t('actions.delete')} ${acc.bank_name} ${acc.masked_number}`}
                                onClick={() => {
                                  remove.reset();
                                  setToDelete(acc);
                                }}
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
        title={t(editing ? 'masters.banks.edit' : 'masters.banks.add')}
        submitLabel={t('actions.save')}
        onSubmit={submit}
        busy={save.isPending}
      >
        <FormError message={save.formError} />
        <SelectField
          label={t('masters.banks.subCommittee')}
          required
          disabled={editing !== null}
          value={form.sub_committee_id}
          error={save.fieldErrors.sub_committee_id}
          onChange={(e) => setForm({ ...form, sub_committee_id: e.target.value })}
        >
          <option value="">{t('masters.banks.choose')}</option>
          {scOptions.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </SelectField>
        <TextField
          label={t('masters.banks.bank')}
          required
          maxLength={120}
          value={form.bank_name}
          error={save.fieldErrors.bank_name}
          onChange={(e) => setForm({ ...form, bank_name: e.target.value })}
        />
        <TextField
          label={t('masters.banks.branch')}
          maxLength={120}
          value={form.branch}
          error={save.fieldErrors.branch}
          onChange={(e) => setForm({ ...form, branch: e.target.value })}
        />
        <TextField
          label="IFSC"
          required
          maxLength={11}
          autoCapitalize="characters"
          hint={t('masters.banks.ifscHint')}
          value={form.ifsc}
          error={save.fieldErrors.ifsc}
          onChange={(e) => setForm({ ...form, ifsc: e.target.value.toUpperCase() })}
        />
        <TextField
          label={t('masters.banks.accountNo')}
          required={editing === null}
          inputMode="numeric"
          autoComplete="off"
          maxLength={22}
          hint={
            editing ? t('masters.banks.keepNumber', { masked: editing.masked_number }) : undefined
          }
          value={form.account_no}
          error={save.fieldErrors.account_no}
          onChange={(e) => setForm({ ...form, account_no: e.target.value })}
        />
        <SelectField
          label={t('masters.banks.type')}
          value={form.account_type}
          error={save.fieldErrors.account_type}
          onChange={(e) => setForm({ ...form, account_type: e.target.value as BankAccountType })}
        >
          {TYPES.map((k) => (
            <option key={k} value={k}>
              {t(`masters.banks.types.${k}`)}
            </option>
          ))}
        </SelectField>
        <TextField
          label={t('masters.banks.openingBalance')}
          inputMode="decimal"
          value={form.opening_balance}
          error={save.fieldErrors.opening_balance}
          onChange={(e) => setForm({ ...form, opening_balance: e.target.value })}
        />
        <TextField
          label={t('masters.banks.openingDate')}
          type="date"
          hint={t('masters.banks.openingDateHint')}
          value={form.opening_date}
          error={save.fieldErrors.opening_date}
          onChange={(e) => setForm({ ...form, opening_date: e.target.value })}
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
        title={t('masters.deleteTitle', {
          name: toDelete ? `${toDelete.bank_name} ${toDelete.masked_number}` : '',
        })}
        description={remove.formError ?? t('masters.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setToDelete(null);
              notify(t('masters.banks.deleted'));
            },
          })
        }
      />
    </section>
  );
}
