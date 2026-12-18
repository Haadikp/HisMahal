import { useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { FormDialog } from '../../components/ui/FormDialog';
import { useToast } from '../../components/ui/Toast';
import { apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import { formatDate, formatRupees, todayIso } from '../../lib/format';
import type { AccountHead, Kind, OpeningRow } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';
import { useSubCommittees } from './shared';

const KEY = ['account-heads'];

interface Form {
  code: string;
  name: string;
  name_ml: string;
  kind: Kind;
  sub_committee_id: string;
  is_active: boolean;
}

/** Account heads as a tree (FR-7.1) and opening balances (FR-7.6). */
export function HeadsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const [showDeleted, setShowDeleted] = useState(false);
  const [editing, setEditing] = useState<AccountHead | null>(null);
  const [parent, setParent] = useState<AccountHead | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<Form>({
    code: '',
    name: '',
    name_ml: '',
    kind: 'income',
    sub_committee_id: '',
    is_active: true,
  });
  const [toDelete, setToDelete] = useState<AccountHead | null>(null);
  const scs = useSubCommittees();

  const heads = useQuery({
    queryKey: [...KEY, showDeleted],
    queryFn: () =>
      apiRequest<AccountHead[]>(`/account-heads${showDeleted ? '?include_deleted=true' : ''}`),
  });
  const save = useApiMutation<Record<string, unknown>, AccountHead>(
    editing ? 'PATCH' : 'POST',
    editing ? `/account-heads/${editing.id}` : '/account-heads',
    [KEY],
  );
  const remove = useApiMutation<void, void>('DELETE', () => `/account-heads/${toDelete?.id}`, [
    KEY,
  ]);
  const restore = useApiMutation<string, AccountHead>(
    'POST',
    (id) => `/account-heads/${id}/restore`,
    [KEY],
  );

  const openAdd = (p: AccountHead | null, kind: Kind) => {
    setEditing(null);
    setParent(p);
    setForm({
      code: p ? `${p.code}-` : '',
      name: '',
      name_ml: '',
      kind: p?.kind ?? kind,
      sub_committee_id: p?.sub_committee?.id ?? (scs.data?.length === 1 ? scs.data[0].id : ''),
      is_active: true,
    });
    save.reset();
    setOpen(true);
  };
  const openEdit = (h: AccountHead) => {
    setEditing(h);
    setParent(null);
    setForm({
      code: h.code,
      name: h.name,
      name_ml: h.name_ml,
      kind: h.kind,
      sub_committee_id: h.sub_committee?.id ?? '',
      is_active: h.is_active,
    });
    save.reset();
    setOpen(true);
  };
  const submit = () => {
    const body: Record<string, unknown> = editing
      ? {
          version: editing.version,
          code: form.code,
          name: form.name,
          name_ml: form.name_ml,
          is_active: form.is_active,
        }
      : {
          code: form.code,
          name: form.name,
          name_ml: form.name_ml,
          kind: form.kind,
          is_active: form.is_active,
          parent_id: parent?.id ?? null,
          sub_committee_id: form.sub_committee_id || null,
        };
    save.mutate(body, {
      onSuccess: () => {
        setOpen(false);
        notify(t(editing ? 'accounts.headUpdated' : 'accounts.headAdded'));
      },
    });
  };

  const children = new Map<string | null, AccountHead[]>();
  for (const h of heads.data ?? []) {
    const list = children.get(h.parent_id) ?? [];
    list.push(h);
    children.set(h.parent_id, list);
  }

  const renderTree = (parentId: string | null, depth: number, kind?: Kind): ReactNode[] =>
    (children.get(parentId) ?? [])
      .filter((h) => !kind || h.kind === kind)
      .map((h) => (
        <li key={h.id}>
          <div
            className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-2"
            style={{ paddingLeft: `${depth * 1.5}rem` }}
          >
            <div className="min-w-0">
              <span className="font-mono text-sm text-slate-600">{h.code}</span>{' '}
              <span className="font-medium">{h.name}</span>
              {h.name_ml && (
                <span lang="ml" className="ml-2 text-sm text-slate-600">
                  {h.name_ml}
                </span>
              )}
              <span className="ml-2 text-xs text-slate-600">
                {h.sub_committee ? h.sub_committee.name : t('accounts.global')}
                {!h.is_active && ` · ${t('common.inactive')}`}
                {h.is_deleted && ` · ${t('common.deleted')}`}
              </span>
            </div>
            <div className="flex flex-wrap gap-1">
              {h.is_deleted ? (
                can('account_heads', 'delete') && (
                  <Button
                    variant="secondary"
                    aria-label={`${t('actions.restore')} ${h.name}`}
                    onClick={() =>
                      restore.mutate(h.id, {
                        onSuccess: () => notify(t('accounts.headRestored')),
                        onError: (e) => notify(e.message),
                      })
                    }
                  >
                    {t('actions.restore')}
                  </Button>
                )
              ) : (
                <>
                  {can('account_heads', 'add') && h.level < 3 && (
                    <Button
                      variant="ghost"
                      aria-label={t('accounts.addSubHeadOf', { name: h.name })}
                      onClick={() => openAdd(h, h.kind)}
                    >
                      {t('accounts.addSubHead')}
                    </Button>
                  )}
                  {can('account_heads', 'edit') && (
                    <Button
                      variant="secondary"
                      aria-label={`${t('actions.edit')} ${h.name}`}
                      onClick={() => openEdit(h)}
                    >
                      {t('actions.edit')}
                    </Button>
                  )}
                  {can('account_heads', 'delete') && (
                    <Button
                      variant="ghost"
                      className="text-red-700"
                      aria-label={`${t('actions.delete')} ${h.name}`}
                      onClick={() => {
                        remove.reset();
                        setToDelete(h);
                      }}
                    >
                      {t('actions.delete')}
                    </Button>
                  )}
                </>
              )}
            </div>
          </div>
          {children.has(h.id) && <ul>{renderTree(h.id, depth + 1)}</ul>}
        </li>
      ));

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t('accounts.headsTitle')}</h1>
        {can('account_heads', 'add') && (
          <div className="flex gap-2">
            <Button onClick={() => openAdd(null, 'income')}>
              <Plus className="size-4" aria-hidden="true" />
              {t('accounts.addIncomeHead')}
            </Button>
            <Button onClick={() => openAdd(null, 'expense')}>
              <Plus className="size-4" aria-hidden="true" />
              {t('accounts.addExpenseHead')}
            </Button>
          </div>
        )}
      </div>
      <label className="mb-3 flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="size-4"
          checked={showDeleted}
          onChange={(e) => setShowDeleted(e.target.checked)}
        />
        {t('common.showDeleted')}
      </label>
      {heads.isPending ? (
        <LoadingState />
      ) : heads.isError ? (
        <ErrorState message={heads.error.message} onRetry={() => void heads.refetch()} />
      ) : heads.data.length === 0 ? (
        <EmptyState description={t('accounts.headsEmpty')} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {(['income', 'expense'] as const).map((kind) => (
            <section
              key={kind}
              aria-labelledby={`heads-${kind}`}
              className="rounded-lg border border-slate-200 bg-white p-4"
            >
              <h2 id={`heads-${kind}`} className="mb-2 text-lg font-semibold">
                {t(`accounts.kinds.${kind}`)}
              </h2>
              <ul>{renderTree(null, 0, kind)}</ul>
            </section>
          ))}
        </div>
      )}

      <OpeningBalances />

      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title={
          editing
            ? `${t('actions.edit')}: ${editing.name}`
            : parent
              ? t('accounts.addSubHeadOf', { name: parent.name })
              : t(form.kind === 'income' ? 'accounts.addIncomeHead' : 'accounts.addExpenseHead')
        }
        submitLabel={t('actions.save')}
        busy={save.isPending}
        onSubmit={submit}
      >
        <FormError message={save.formError} />
        <TextField
          label={t('accounts.code')}
          required
          maxLength={12}
          hint={t('accounts.codeHint')}
          value={form.code}
          error={save.fieldErrors.code}
          onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
        />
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
        {!editing && (
          <SelectField
            label={t('accounts.belongsTo')}
            value={form.sub_committee_id}
            disabled={Boolean(parent?.sub_committee)}
            hint={t('accounts.belongsHint')}
            error={save.fieldErrors.sub_committee_id}
            onChange={(e) => setForm({ ...form, sub_committee_id: e.target.value })}
          >
            <option value="">{t('accounts.global')}</option>
            {(scs.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </SelectField>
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
        onOpenChange={(o) => !o && setToDelete(null)}
        title={t('masters.deleteTitle', { name: toDelete?.name ?? '' })}
        description={remove.formError ?? t('masters.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setToDelete(null);
              notify(t('accounts.headDeleted'));
            },
          })
        }
      />
    </div>
  );
}

function OpeningBalances() {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const key = ['accounts', 'openings'];
  const rows = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<OpeningRow[]>('/accounts/openings'),
  });
  const [editing, setEditing] = useState<OpeningRow | null>(null);
  const [amount, setAmount] = useState('');
  const [on, setOn] = useState('');
  const save = useApiMutation<Record<string, unknown>, OpeningRow>(
    'PUT',
    '/accounts/openings/cash',
    [key],
  );
  return (
    <section aria-labelledby="openings" className="mt-8">
      <h2 id="openings" className="mb-1 text-lg font-semibold">
        {t('accounts.openingsTitle')}
      </h2>
      <p className="mb-3 max-w-prose text-sm text-slate-600">{t('accounts.openingsIntro')}</p>
      {rows.isPending ? (
        <LoadingState />
      ) : rows.isError ? (
        <ErrorState message={rows.error.message} onRetry={() => void rows.refetch()} />
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">{t('accounts.openingsTitle')}</caption>
            <thead className="bg-slate-100">
              <tr>
                <th scope="col" className="px-4 py-2">
                  {t('masters.banks.subCommittee')}
                </th>
                <th scope="col" className="px-4 py-2">
                  {t('accounts.account')}
                </th>
                <th scope="col" className="px-4 py-2 text-right">
                  {t('accounts.amount')}
                </th>
                <th scope="col" className="px-4 py-2">
                  {t('families.statusDate')}
                </th>
                <th scope="col" className="px-4 py-2">
                  <span className="sr-only">{t('common.actions')}</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {rows.data.map((r) => (
                <tr key={`${r.sub_committee.id}-${r.label}`}>
                  <td className="px-4 py-2">{r.sub_committee.name}</td>
                  <td className="px-4 py-2">{r.kind === 'cash' ? t('accounts.cash') : r.label}</td>
                  <td className="px-4 py-2 text-right">{formatRupees(r.amount)}</td>
                  <td className="px-4 py-2">{r.opening_date ? formatDate(r.opening_date) : '—'}</td>
                  <td className="px-4 py-2 text-right">
                    {r.kind === 'cash' && can('account_heads', 'edit') && (
                      <Button
                        variant="secondary"
                        aria-label={t('accounts.setCashOpening', { name: r.sub_committee.name })}
                        onClick={() => {
                          save.reset();
                          setAmount(r.amount);
                          setOn(r.opening_date ?? todayIso());
                          setEditing(r);
                        }}
                      >
                        {t('actions.edit')}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <FormDialog
        open={editing !== null}
        onOpenChange={(o) => !o && setEditing(null)}
        title={t('accounts.setCashOpening', { name: editing?.sub_committee.name ?? '' })}
        submitLabel={t('actions.save')}
        busy={save.isPending}
        onSubmit={() =>
          save.mutate(
            {
              sub_committee_id: editing?.sub_committee.id,
              amount: amount || '0',
              opening_date: on,
            },
            {
              onSuccess: () => {
                setEditing(null);
                notify(t('common.saved'));
              },
            },
          )
        }
      >
        <FormError message={save.formError} />
        <TextField
          label={t('accounts.amount')}
          inputMode="decimal"
          value={amount}
          error={save.fieldErrors.amount}
          onChange={(e) => setAmount(e.target.value)}
        />
        <TextField
          label={t('families.statusDate')}
          type="date"
          value={on}
          error={save.fieldErrors.opening_date}
          onChange={(e) => setOn(e.target.value)}
        />
      </FormDialog>
    </section>
  );
}
