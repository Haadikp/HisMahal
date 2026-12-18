import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { FileText, Paperclip, Plus } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { FormDialog } from '../../components/ui/FormDialog';
import { Pagination } from '../../components/ui/Pagination';
import { useToast } from '../../components/ui/Toast';
import { API_BASE, ApiError, apiRequest, uploadFile } from '../../lib/api';
import { useCan } from '../../lib/auth';
import { formatDate, formatRupees, todayIso } from '../../lib/format';
import type { AccountHead, BankAccount, Kind, Page, Voucher, VoucherMode } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';
import { useSubCommittees } from './shared';

const MODES: VoucherMode[] = ['cash', 'bank', 'upi', 'cheque'];

interface Form {
  sub_committee_id: string;
  voucher_date: string;
  head_id: string;
  amount: string;
  mode: VoucherMode;
  bank_account_id: string;
  reference_no: string;
  party_name: string;
  narration: string;
}

export function IncomePage() {
  return <VouchersPage kind="income" />;
}

export function ExpensePage() {
  return <VouchersPage kind="expense" />;
}

/** Income or expense vouchers (FR-7.2 to FR-7.5). */
function VouchersPage({ kind }: { kind: Kind }) {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const scs = useSubCommittees();
  const key = ['vouchers', kind];
  const [filters, setFilters] = useState({
    sub_committee_id: '',
    date_from: '',
    date_to: '',
    q: '',
  });
  const [applied, setApplied] = useState(filters);
  const [page, setPage] = useState(1);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Voucher | null>(null);
  const [viewing, setViewing] = useState<Voucher | null>(null);
  const [form, setForm] = useState<Form>(() => emptyForm(''));
  const [created, setCreated] = useState<Voucher | null>(null);
  const menu = kind;

  const params = new URLSearchParams({ type: kind, page: String(page), page_size: '25' });
  for (const [k, v] of Object.entries(applied)) if (v) params.set(k, v);
  const list = useQuery({
    queryKey: [...key, params.toString()],
    queryFn: () => apiRequest<Page<Voucher>>(`/vouchers?${params}`),
    placeholderData: keepPreviousData,
  });

  const save = useApiMutation<Record<string, unknown>, Voucher>(
    editing ? 'PATCH' : 'POST',
    editing ? `/vouchers/${editing.id}` : `/vouchers?type=${kind}`,
    [key],
  );

  function emptyForm(sc: string): Form {
    return {
      sub_committee_id: sc,
      voucher_date: todayIso(),
      head_id: '',
      amount: '',
      mode: 'cash',
      bank_account_id: '',
      reference_no: '',
      party_name: '',
      narration: '',
    };
  }
  const defaultSc = () => (scs.data?.length === 1 ? scs.data[0].id : '');
  const openCreate = () => {
    setEditing(null);
    setCreated(null);
    setForm(emptyForm(defaultSc()));
    save.reset();
    setFormOpen(true);
  };
  const openEdit = (v: Voucher) => {
    setViewing(null);
    setEditing(v);
    setCreated(null);
    setForm({
      sub_committee_id: v.sub_committee.id,
      voucher_date: v.voucher_date,
      head_id: v.head.id,
      amount: v.amount,
      mode: v.mode,
      bank_account_id: v.bank_account?.id ?? '',
      reference_no: v.reference_no,
      party_name: v.party_name,
      narration: v.narration,
    });
    save.reset();
    setFormOpen(true);
  };
  const submit = () => {
    const body: Record<string, unknown> = {
      voucher_date: form.voucher_date,
      head_id: form.head_id || null,
      amount: form.amount.trim() || null,
      mode: form.mode,
      bank_account_id: form.mode === 'cash' ? null : form.bank_account_id || null,
      reference_no: form.reference_no,
      party_name: form.party_name,
      narration: form.narration,
    };
    if (editing) body.version = editing.version;
    else body.sub_committee_id = form.sub_committee_id;
    save.mutate(body, {
      onSuccess: (v) => {
        if (editing) {
          setFormOpen(false);
          notify(t('accounts.voucherUpdated', { no: v.voucher_no }));
        } else {
          setCreated(v);
        }
      },
    });
  };

  const title = t(kind === 'income' ? 'accounts.incomeTitle' : 'accounts.expenseTitle');
  const addLabel = t(kind === 'income' ? 'accounts.addIncome' : 'accounts.addExpense');

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {title}
        </h1>
        {can(menu, 'add') && (
          <Button onClick={openCreate}>
            <Plus className="size-4" aria-hidden="true" />
            {addLabel}
          </Button>
        )}
      </div>

      <form
        role="search"
        className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-[14rem_10rem_10rem_1fr_auto] lg:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setApplied(filters);
        }}
      >
        <SelectField
          label={t('masters.banks.subCommittee')}
          value={filters.sub_committee_id}
          onChange={(e) => setFilters({ ...filters, sub_committee_id: e.target.value })}
        >
          <option value="">{t('common.all')}</option>
          {(scs.data ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </SelectField>
        <TextField
          label={t('accounts.from')}
          type="date"
          value={filters.date_from}
          onChange={(e) => setFilters({ ...filters, date_from: e.target.value })}
        />
        <TextField
          label={t('accounts.to')}
          type="date"
          value={filters.date_to}
          onChange={(e) => setFilters({ ...filters, date_to: e.target.value })}
        />
        <TextField
          label={t('actions.search')}
          hint={t('accounts.searchHint')}
          maxLength={60}
          value={filters.q}
          onChange={(e) => setFilters({ ...filters, q: e.target.value })}
        />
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
        <EmptyState description={t('accounts.noVouchers')} />
      ) : (
        <>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">{title}</caption>
              <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('accounts.voucherNo')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('accounts.date')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('accounts.head')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t(kind === 'income' ? 'accounts.receivedFrom' : 'accounts.paidTo')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t('accounts.amount')}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {list.data.items.map((v) => (
                  <tr
                    key={v.id}
                    className={clsx(
                      'block p-4 md:table-row md:p-0',
                      v.status === 'cancelled' && 'text-slate-500',
                    )}
                  >
                    <td className="block md:table-cell md:px-4 md:py-3">
                      <button
                        type="button"
                        className={clsx(
                          'font-medium text-brand-800 underline-offset-2 hover:underline',
                          v.status === 'cancelled' && 'line-through',
                        )}
                        onClick={() => setViewing(v)}
                      >
                        {v.voucher_no}
                      </button>
                      {v.status === 'cancelled' && (
                        <span className="ml-2 text-xs text-red-700">{t('accounts.cancelled')}</span>
                      )}
                      <span className="block text-xs text-slate-600">{v.sub_committee.name}</span>
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {formatDate(v.voucher_date)}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {v.head_code} {v.head.name}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">{v.party_name || '—'}</td>
                    <td className="block font-medium md:table-cell md:px-4 md:py-3 md:text-right">
                      {formatRupees(v.amount)}
                      <span className="block text-xs font-normal text-slate-600">
                        {t(`accounts.modes.${v.mode}`)}
                      </span>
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
        onOpenChange={(o) => {
          setFormOpen(o);
          if (!o) setCreated(null);
        }}
        title={editing ? `${t('actions.edit')}: ${editing.voucher_no}` : addLabel}
        submitLabel={created ? t('actions.close') : t('actions.save')}
        busy={save.isPending}
        onSubmit={
          created
            ? () => {
                setFormOpen(false);
                setCreated(null);
              }
            : submit
        }
      >
        {created ? (
          <div role="status" className="rounded-md border border-brand-100 bg-brand-50 p-4">
            <p className="font-medium">
              {t('accounts.saved', {
                no: created.voucher_no,
                amount: formatRupees(created.amount),
              })}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <a
                className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium"
                href={`${API_BASE}/vouchers/${created.id}/pdf`}
                target="_blank"
                rel="noopener"
              >
                <FileText className="size-4" aria-hidden="true" />
                {t('accounts.print')}
              </a>
              <Button
                variant="secondary"
                onClick={() => {
                  setCreated(null);
                  setForm({
                    ...emptyForm(form.sub_committee_id),
                    voucher_date: form.voucher_date,
                  });
                  save.reset();
                }}
              >
                {t('accounts.addAnother')}
              </Button>
            </div>
          </div>
        ) : (
          <VoucherFields
            kind={kind}
            form={form}
            setForm={setForm}
            errors={save.fieldErrors}
            formError={save.formError}
            editing={editing}
          />
        )}
      </FormDialog>

      {viewing && (
        <VoucherDetail
          voucher={viewing}
          onClose={() => setViewing(null)}
          onEdit={can(menu, 'edit') ? () => openEdit(viewing) : undefined}
          canCancel={can(menu, 'approve')}
          queryKey={key}
        />
      )}
    </section>
  );
}

function VoucherFields({
  kind,
  form,
  setForm,
  errors,
  formError,
  editing,
}: {
  kind: Kind;
  form: Form;
  setForm: (f: Form) => void;
  errors: Record<string, string[]>;
  formError?: string;
  editing: Voucher | null;
}) {
  const { t } = useTranslation();
  const scs = useSubCommittees();
  const heads = useQuery({
    queryKey: ['account-heads', 'postable', kind, form.sub_committee_id],
    queryFn: () =>
      apiRequest<AccountHead[]>(
        `/account-heads?kind=${kind}&postable=true&sub_committee_id=${form.sub_committee_id}`,
      ),
    enabled: Boolean(form.sub_committee_id),
  });
  const banks = useQuery({
    queryKey: ['masters', 'bank-accounts', 'options', form.sub_committee_id],
    queryFn: () =>
      apiRequest<Page<BankAccount>>(
        `/masters/bank-accounts?page_size=100&is_active=true&sub_committee_id=${form.sub_committee_id}`,
      ),
    enabled: Boolean(form.sub_committee_id) && form.mode !== 'cash',
  });
  return (
    <>
      <FormError message={formError} />
      <SelectField
        label={t('masters.banks.subCommittee')}
        required
        disabled={editing !== null}
        value={form.sub_committee_id}
        error={errors.sub_committee_id}
        onChange={(e) =>
          setForm({ ...form, sub_committee_id: e.target.value, head_id: '', bank_account_id: '' })
        }
      >
        <option value="">{t('masters.banks.choose')}</option>
        {(scs.data ?? []).map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </SelectField>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label={t('accounts.date')}
          type="date"
          required
          max={todayIso()}
          value={form.voucher_date}
          error={errors.voucher_date}
          onChange={(e) => setForm({ ...form, voucher_date: e.target.value })}
        />
        <TextField
          label={t('accounts.amountRs')}
          required
          inputMode="decimal"
          autoComplete="off"
          value={form.amount}
          error={errors.amount}
          onChange={(e) => setForm({ ...form, amount: e.target.value })}
        />
      </div>
      <SelectField
        label={t('accounts.head')}
        required
        value={form.head_id}
        disabled={!form.sub_committee_id}
        error={errors.head_id}
        onChange={(e) => setForm({ ...form, head_id: e.target.value })}
      >
        <option value="">{t('masters.banks.choose')}</option>
        {(heads.data ?? []).map((h) => (
          <option key={h.id} value={h.id}>
            {h.code} {h.name}
          </option>
        ))}
      </SelectField>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label={t('accounts.mode')}
          value={form.mode}
          error={errors.mode}
          onChange={(e) => setForm({ ...form, mode: e.target.value as VoucherMode })}
        >
          {MODES.map((m) => (
            <option key={m} value={m}>
              {t(`accounts.modes.${m}`)}
            </option>
          ))}
        </SelectField>
        {form.mode !== 'cash' && (
          <SelectField
            label={t('accounts.bankAccount')}
            required
            value={form.bank_account_id}
            error={errors.bank_account_id}
            onChange={(e) => setForm({ ...form, bank_account_id: e.target.value })}
          >
            <option value="">{t('masters.banks.choose')}</option>
            {(banks.data?.items ?? []).map((b) => (
              <option key={b.id} value={b.id}>
                {b.bank_name} {b.masked_number}
              </option>
            ))}
          </SelectField>
        )}
      </div>
      {form.mode !== 'cash' && (
        <TextField
          label={t(form.mode === 'cheque' ? 'accounts.chequeNo' : 'accounts.referenceNo')}
          maxLength={40}
          value={form.reference_no}
          error={errors.reference_no}
          onChange={(e) => setForm({ ...form, reference_no: e.target.value })}
        />
      )}
      <TextField
        label={t(kind === 'income' ? 'accounts.receivedFrom' : 'accounts.paidTo')}
        maxLength={120}
        value={form.party_name}
        error={errors.party_name}
        onChange={(e) => setForm({ ...form, party_name: e.target.value })}
      />
      <label className="flex flex-col gap-1 text-sm font-medium text-slate-800">
        {t('accounts.narration')}
        <textarea
          className="min-h-16 rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
          maxLength={1000}
          value={form.narration}
          onChange={(e) => setForm({ ...form, narration: e.target.value })}
        />
      </label>
      {errors.narration && <p className="text-sm text-red-700">{errors.narration.join(' ')}</p>}
      {editing && <p className="text-sm text-slate-600">{t('accounts.editHint')}</p>}
    </>
  );
}

function VoucherDetail({
  voucher,
  onClose,
  onEdit,
  canCancel,
  queryKey,
}: {
  voucher: Voucher;
  onClose: () => void;
  onEdit?: () => void;
  canCancel: boolean;
  queryKey: unknown[];
}) {
  const { t } = useTranslation();
  const notify = useToast();
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState('');
  const [uploading, setUploading] = useState(false);
  const detail = useQuery({
    queryKey: ['voucher', voucher.id],
    queryFn: () => apiRequest<Voucher>(`/vouchers/${voucher.id}`),
    initialData: voucher,
  });
  const v = detail.data;
  const cancel = useApiMutation<Record<string, unknown>, Voucher>(
    'POST',
    `/vouchers/${voucher.id}/cancel`,
    [queryKey, ['voucher', voucher.id]],
  );
  const posted = v.status === 'posted';

  const upload = async (file: File) => {
    setUploading(true);
    try {
      await uploadFile(`/vouchers/${v.id}/files`, file);
      await queryClient.invalidateQueries({ queryKey: ['voucher', v.id] });
      notify(t('accounts.fileAdded'));
    } catch (err) {
      notify((err as ApiError).fields?.file?.join(' ') || (err as Error).message);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const rows: [string, string][] = [
    [t('accounts.date'), formatDate(v.voucher_date)],
    [t('masters.banks.subCommittee'), v.sub_committee.name],
    [t('accounts.head'), `${v.head_code} ${v.head.name}`],
    [t('accounts.amount'), `${formatRupees(v.amount)} (${v.amount_in_words})`],
    [
      t('accounts.mode'),
      [
        t(`accounts.modes.${v.mode}`),
        v.bank_account && `${v.bank_account.bank_name} ${v.bank_account.masked_number}`,
        v.reference_no,
      ]
        .filter(Boolean)
        .join(' · '),
    ],
    [
      t(v.voucher_type === 'income' ? 'accounts.receivedFrom' : 'accounts.paidTo'),
      v.party_name || '—',
    ],
    [t('accounts.narration'), v.narration || '—'],
    [t('accounts.enteredBy'), `${v.created_by} · ${formatDate(v.created_at)}`],
  ];
  if (!posted)
    rows.push([
      t('accounts.cancelled'),
      `${v.cancelled_at ? formatDate(v.cancelled_at) : ''}: ${v.cancelled_reason}`,
    ]);

  return (
    <FormDialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`${v.voucher_no}${posted ? '' : ` (${t('accounts.cancelled')})`}`}
      submitLabel={cancelling ? t('accounts.confirmCancel') : t('actions.close')}
      busy={cancel.isPending}
      onSubmit={() => {
        if (!cancelling) return onClose();
        cancel.mutate(
          { reason },
          {
            onSuccess: () => {
              notify(t('accounts.voucherCancelled', { no: v.voucher_no }));
              setCancelling(false);
            },
          },
        );
      }}
    >
      <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[9rem_1fr]">
        {rows.map(([k, val]) => (
          <div key={k} className="contents">
            <dt className="text-slate-600">{k}</dt>
            <dd className="whitespace-pre-line break-words">{val}</dd>
          </div>
        ))}
      </dl>
      <div>
        <h3 className="mb-1 text-sm font-medium">{t('accounts.attachments')}</h3>
        {v.attachments.length === 0 ? (
          <p className="text-sm text-slate-600">{t('accounts.noAttachments')}</p>
        ) : (
          <ul className="text-sm">
            {v.attachments.map((a) => (
              <li key={a.id}>
                <a
                  className="text-brand-800 underline"
                  href={`${API_BASE}/vouchers/${v.id}/files/${a.id}`}
                >
                  {a.original_name}
                </a>
              </li>
            ))}
          </ul>
        )}
        {onEdit && posted && v.attachments.length < 5 && (
          <label className="mt-2 inline-flex cursor-pointer items-center gap-2 text-sm text-brand-800">
            <Paperclip className="size-4" aria-hidden="true" />
            {uploading ? t('actions.saving') : t('accounts.addFile')}
            <input
              ref={fileRef}
              type="file"
              className="sr-only"
              accept=".pdf,.jpg,.jpeg,.png,.webp"
              disabled={uploading}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void upload(f);
              }}
            />
          </label>
        )}
      </div>
      {cancelling ? (
        <>
          <FormError message={cancel.formError} />
          <TextField
            label={t('accounts.cancelReason')}
            required
            maxLength={300}
            hint={t('accounts.cancelHint')}
            value={reason}
            error={cancel.fieldErrors.reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </>
      ) : (
        <div className="flex flex-wrap gap-2">
          <a
            className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium"
            href={`${API_BASE}/vouchers/${v.id}/pdf`}
            target="_blank"
            rel="noopener"
          >
            <FileText className="size-4" aria-hidden="true" />
            {t('accounts.print')}
          </a>
          {posted && onEdit && (
            <Button variant="secondary" onClick={onEdit}>
              {t('actions.edit')}
            </Button>
          )}
          {posted && canCancel && (
            <Button
              variant="ghost"
              className="text-red-700"
              onClick={() => {
                cancel.reset();
                setReason('');
                setCancelling(true);
              }}
            >
              {t('accounts.cancelVoucher')}
            </Button>
          )}
        </div>
      )}
    </FormDialog>
  );
}
