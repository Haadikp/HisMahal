import * as Tabs from '@radix-ui/react-tabs';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../components/states/States';
import { Button } from '../components/ui/Button';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../components/ui/Field';
import { FormDialog } from '../components/ui/FormDialog';
import { useToast } from '../components/ui/Toast';
import { ApiError, apiRequest } from '../lib/api';
import { useCan, useMe } from '../lib/auth';
import { formatDate, formatMonth } from '../lib/format';
import type {
  FinancialYear,
  MahalProfile,
  NumberingFormat,
  Page,
  PeriodLock,
  SubCommittee,
} from '../lib/types';
import { useApiMutation } from '../lib/useApiMutation';

const MONTHS = Array.from({ length: 12 }, (_, i) =>
  new Date(Date.UTC(2026, i, 1)).toLocaleDateString('en-IN', { month: 'long', timeZone: 'UTC' }),
);

function QueryStates<T>({
  query,
  children,
}: {
  query: { isPending: boolean; isError: boolean; error: unknown; data?: T; refetch: () => unknown };
  children: (data: T) => React.ReactNode;
}) {
  if (query.isPending) return <LoadingState />;
  if (query.isError) {
    const err = query.error as ApiError;
    return (
      <ErrorState
        message={err.message}
        requestId={err.requestId}
        onRetry={() => void query.refetch()}
      />
    );
  }
  return <>{children(query.data as T)}</>;
}

// ------------------------------------------------------------------ profile

function ProfileTab() {
  const query = useQuery({
    queryKey: ['mahal-profile'],
    queryFn: () => apiRequest<MahalProfile>('/settings/mahal'),
  });
  return (
    <QueryStates query={query}>
      {(data: MahalProfile) => <ProfileForm key={data.version} initial={data} />}
    </QueryStates>
  );
}

function ProfileForm({ initial }: { initial: MahalProfile }) {
  const { t } = useTranslation();
  const notify = useToast();
  const canEdit = useCan()('settings', 'edit');
  const [form, setForm] = useState<MahalProfile>(initial);
  const save = useApiMutation<MahalProfile, MahalProfile>('PATCH', '/settings/mahal', [
    ['mahal-profile'],
  ]);

  return (
    <>
      {
        <form
          noValidate
          className="grid max-w-3xl gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            const { has_logo: _ignored, ...body } = form;
            void _ignored;
            save.mutate(body as MahalProfile, { onSuccess: () => notify(t('common.saved')) });
          }}
        >
          <div className="sm:col-span-2">
            <FormError message={save.formError} />
          </div>
          <TextField
            label={t('settings.profile.name')}
            required
            maxLength={150}
            value={form.name}
            error={save.fieldErrors.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <TextField
            label={t('settings.profile.nameMl')}
            lang="ml"
            maxLength={150}
            value={form.name_ml}
            error={save.fieldErrors.name_ml}
            onChange={(e) => setForm({ ...form, name_ml: e.target.value })}
          />
          <TextField
            label={t('settings.profile.registrationNo')}
            maxLength={60}
            value={form.registration_no}
            error={save.fieldErrors.registration_no}
            onChange={(e) => setForm({ ...form, registration_no: e.target.value })}
          />
          <TextField
            label={t('settings.profile.phone')}
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            maxLength={16}
            value={form.phone}
            error={save.fieldErrors.phone}
            onChange={(e) => setForm({ ...form, phone: e.target.value })}
          />
          <TextField
            label={t('settings.profile.email')}
            type="email"
            autoComplete="email"
            maxLength={254}
            value={form.email}
            error={save.fieldErrors.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
          <TextField
            label={t('settings.profile.pin')}
            inputMode="numeric"
            maxLength={6}
            value={form.pin_code}
            error={save.fieldErrors.pin_code}
            onChange={(e) => setForm({ ...form, pin_code: e.target.value.replace(/\D/g, '') })}
          />
          <div className="sm:col-span-2">
            <TextField
              label={t('settings.profile.address')}
              maxLength={500}
              value={form.address}
              error={save.fieldErrors.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
            />
          </div>
          <SelectField
            label={t('settings.profile.fyStartMonth')}
            value={form.fy_start_month}
            error={save.fieldErrors.fy_start_month}
            onChange={(e) => setForm({ ...form, fy_start_month: Number(e.target.value) })}
          >
            {MONTHS.map((m, i) => (
              <option key={m} value={i + 1}>
                {m}
              </option>
            ))}
          </SelectField>
          <SelectField
            label={t('settings.profile.amountLockDays')}
            hint={t('settings.profile.amountLockHint')}
            value={form.amount_lock_days ?? ''}
            error={save.fieldErrors.amount_lock_days}
            onChange={(e) =>
              setForm({
                ...form,
                amount_lock_days: e.target.value ? Number(e.target.value) : null,
              })
            }
          >
            <option value="">{t('settings.profile.amountLockOff')}</option>
            {[3, 7, 15, 30].map((d) => (
              <option key={d} value={d}>
                {t('settings.profile.amountLockAfter', { count: d })}
              </option>
            ))}
          </SelectField>
          {canEdit && (
            <div className="flex items-end sm:col-span-2">
              <Button type="submit" loading={save.isPending} loadingLabel={t('actions.saving')}>
                {t('actions.save')}
              </Button>
            </div>
          )}
        </form>
      }
    </>
  );
}

// ------------------------------------------------------------------ financial years

function YearsTab() {
  const { t } = useTranslation();
  const notify = useToast();
  const can = useCan();
  const isSuperuser = Boolean(useMe().data?.is_superuser);
  const query = useQuery({
    queryKey: ['financial-years'],
    queryFn: () => apiRequest<FinancialYear[]>('/financial-years'),
  });
  const [open, setOpen] = useState(false);
  const [start, setStart] = useState('');
  const [makeCurrent, setMakeCurrent] = useState(false);
  const [toClose, setToClose] = useState<FinancialYear | null>(null);
  const create = useApiMutation<{ start_date: string; make_current: boolean }, FinancialYear>(
    'POST',
    '/financial-years',
    [['financial-years']],
  );
  const setCurrent = useApiMutation<string, FinancialYear>(
    'POST',
    (id) => `/financial-years/${id}/set-current`,
    [['financial-years']],
  );
  const close = useApiMutation<string, FinancialYear>(
    'POST',
    (id) => `/financial-years/${id}/close`,
    [['financial-years']],
  );

  return (
    <div>
      {can('financial_years', 'add') && (
        <div className="mb-4 flex justify-end">
          <Button
            onClick={() => {
              create.reset();
              setOpen(true);
            }}
          >
            {t('settings.years.add')}
          </Button>
        </div>
      )}
      <QueryStates query={query}>
        {(years: FinancialYear[]) =>
          years.length === 0 ? (
            <EmptyState description={t('settings.years.empty')} />
          ) : (
            <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
              {years.map((fy) => (
                <li key={fy.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                  <div>
                    <p className="font-medium">
                      {fy.label}
                      {fy.is_current && (
                        <span className="ml-2 rounded bg-brand-100 px-2 py-0.5 text-xs text-brand-800">
                          {t('settings.years.current')}
                        </span>
                      )}
                      {fy.is_closed && (
                        <span className="ml-2 rounded bg-slate-200 px-2 py-0.5 text-xs">
                          {t('settings.years.closed')}
                        </span>
                      )}
                    </p>
                    <p className="text-sm text-slate-600">
                      {formatDate(fy.start_date)} – {formatDate(fy.end_date)}
                    </p>
                  </div>
                  {!fy.is_closed && (
                    <div className="flex gap-2">
                      {!fy.is_current && can('financial_years', 'edit') && (
                        <Button
                          aria-label={`${t('actions.setCurrent')} ${fy.label}`}
                          variant="secondary"
                          loading={setCurrent.isPending && setCurrent.variables === fy.id}
                          onClick={() =>
                            setCurrent.mutate(fy.id, {
                              onSuccess: () => notify(t('common.saved')),
                              onError: (e) => notify(e.message, 'error'),
                            })
                          }
                        >
                          {t('actions.setCurrent')}
                        </Button>
                      )}
                      {!fy.is_current && isSuperuser && (
                        <Button
                          aria-label={`${t('actions.closeYear')} ${fy.label}`}
                          variant="ghost"
                          className="text-red-700"
                          onClick={() => setToClose(fy)}
                        >
                          {t('actions.closeYear')}
                        </Button>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </QueryStates>
      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title={t('settings.years.add')}
        submitLabel={t('actions.save')}
        busy={create.isPending}
        onSubmit={() =>
          create.mutate(
            { start_date: start, make_current: makeCurrent },
            {
              onSuccess: () => {
                setOpen(false);
                notify(t('common.saved'));
              },
            },
          )
        }
      >
        <FormError message={create.formError} />
        <TextField
          label={t('settings.years.startDate')}
          type="date"
          required
          value={start}
          error={create.fieldErrors.start_date}
          onChange={(e) => setStart(e.target.value)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4"
            checked={makeCurrent}
            onChange={(e) => setMakeCurrent(e.target.checked)}
          />
          {t('settings.years.makeCurrent')}
        </label>
      </FormDialog>
      <ConfirmDialog
        open={toClose !== null}
        onOpenChange={(o) => !o && setToClose(null)}
        title={t('settings.years.closeTitle', { label: toClose?.label ?? '' })}
        description={close.formError ?? t('settings.years.closeBody')}
        confirmLabel={t('actions.closeYear')}
        busy={close.isPending}
        onConfirm={() =>
          toClose &&
          close.mutate(toClose.id, {
            onSuccess: () => {
              setToClose(null);
              notify(t('common.saved'));
            },
          })
        }
      />
    </div>
  );
}

// ------------------------------------------------------------------ period locks

function LocksTab() {
  const { t } = useTranslation();
  const notify = useToast();
  const canLock = useCan()('financial_years', 'approve');
  const isSuperuser = Boolean(useMe().data?.is_superuser);
  const locks = useQuery({
    queryKey: ['period-locks'],
    queryFn: () => apiRequest<PeriodLock[]>('/period-locks'),
  });
  const committees = useQuery({
    queryKey: ['sub-committees', 'all-active'],
    queryFn: () => apiRequest<Page<SubCommittee>>('/sub-committees?page_size=100&is_active=true'),
  });
  const [scId, setScId] = useState('');
  const [month, setMonth] = useState('');
  const [confirmLock, setConfirmLock] = useState(false);
  const [toUnlock, setToUnlock] = useState<PeriodLock | null>(null);
  const [reason, setReason] = useState('');
  const lock = useApiMutation<{ sub_committee_id: string; month: string }, PeriodLock>(
    'POST',
    '/period-locks',
    [['period-locks']],
  );
  const unlock = useApiMutation<{ reason: string }, void>(
    'POST',
    () => `/period-locks/${toUnlock?.id}/unlock`,
    [['period-locks']],
  );
  const code = committees.data?.items.find((c) => c.id === scId)?.code ?? '';

  return (
    <div>
      {canLock && (
        <form
          noValidate
          className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[1fr_12rem_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            lock.reset();
            setConfirmLock(true);
          }}
        >
          <SelectField
            label={t('settings.locks.subCommittee')}
            required
            value={scId}
            error={lock.fieldErrors.sub_committee_id}
            onChange={(e) => setScId(e.target.value)}
          >
            <option value="">—</option>
            {committees.data?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.code})
              </option>
            ))}
          </SelectField>
          <TextField
            label={t('settings.locks.month')}
            type="month"
            required
            value={month}
            error={lock.fieldErrors.month}
            onChange={(e) => setMonth(e.target.value)}
          />
          <Button type="submit" disabled={!scId || !month}>
            {t('actions.lock')}
          </Button>
        </form>
      )}
      <QueryStates query={locks}>
        {(rows: PeriodLock[]) =>
          rows.length === 0 ? (
            <EmptyState description={t('settings.locks.empty')} />
          ) : (
            <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
              {rows.map((l) => (
                <li key={l.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                  <div>
                    <p className="font-medium">
                      {l.sub_committee_code} · {formatMonth(l.month)}
                    </p>
                    <p className="text-sm text-slate-600">
                      {t('settings.locks.lockedBy')}: {l.locked_by}
                      {l.reason && ` · ${l.reason}`}
                    </p>
                  </div>
                  {isSuperuser && (
                    <Button
                      aria-label={`${t('actions.unlock')} ${l.sub_committee_code} ${formatMonth(l.month)}`}
                      variant="secondary"
                      onClick={() => {
                        setReason('');
                        unlock.reset();
                        setToUnlock(l);
                      }}
                    >
                      {t('actions.unlock')}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </QueryStates>
      <ConfirmDialog
        open={confirmLock}
        onOpenChange={setConfirmLock}
        tone="primary"
        title={t('settings.locks.lockTitle', {
          month: month ? formatMonth(`${month}-01`) : '',
          code,
        })}
        description={
          lock.formError ?? lock.fieldErrors.month?.join(' ') ?? t('settings.locks.lockBody')
        }
        confirmLabel={t('actions.lock')}
        busy={lock.isPending}
        onConfirm={() =>
          lock.mutate(
            { sub_committee_id: scId, month: `${month}-01` },
            {
              onSuccess: () => {
                setConfirmLock(false);
                notify(t('common.saved'));
              },
            },
          )
        }
      />
      <FormDialog
        open={toUnlock !== null}
        onOpenChange={(o) => !o && setToUnlock(null)}
        title={t('settings.locks.unlockTitle', {
          month: toUnlock ? formatMonth(toUnlock.month) : '',
          code: toUnlock?.sub_committee_code ?? '',
        })}
        submitLabel={t('actions.unlock')}
        busy={unlock.isPending}
        onSubmit={() =>
          unlock.mutate(
            { reason },
            {
              onSuccess: () => {
                setToUnlock(null);
                notify(t('common.saved'));
              },
            },
          )
        }
      >
        <FormError message={unlock.formError} />
        <TextField
          label={t('settings.locks.unlockReason')}
          required
          minLength={10}
          maxLength={300}
          hint={t('settings.locks.unlockHint')}
          value={reason}
          error={unlock.fieldErrors.reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </FormDialog>
    </div>
  );
}

// ------------------------------------------------------------------ numbering

function NumberingTab() {
  const { t } = useTranslation();
  const notify = useToast();
  const canEdit = useCan()('settings', 'edit');
  const query = useQuery({
    queryKey: ['numbering'],
    queryFn: () => apiRequest<NumberingFormat[]>('/numbering-formats'),
  });
  const [editing, setEditing] = useState<NumberingFormat | null>(null);
  const [pattern, setPattern] = useState('');
  const save = useApiMutation<{ pattern: string }, NumberingFormat>(
    'PUT',
    () => `/numbering-formats/${editing?.doc_type}`,
    [['numbering']],
  );
  return (
    <div>
      <p className="mb-4 max-w-prose text-sm text-slate-700">{t('settings.numbering.hint')}</p>
      <QueryStates query={query}>
        {(rows: NumberingFormat[]) => (
          <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            {rows.map((r) => (
              <li
                key={r.doc_type}
                className="flex flex-wrap items-center justify-between gap-3 p-4"
              >
                <div className="min-w-0">
                  <p className="font-medium">{t(`settings.numbering.types.${r.doc_type}`)}</p>
                  <p className="text-sm break-all text-slate-600">
                    <code>{r.pattern}</code> → {r.example}
                  </p>
                </div>
                {canEdit && (
                  <Button
                    aria-label={`${t('actions.edit')} ${t(`settings.numbering.types.${r.doc_type}`)}`}
                    variant="secondary"
                    onClick={() => {
                      save.reset();
                      setPattern(r.pattern);
                      setEditing(r);
                    }}
                  >
                    {t('actions.edit')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </QueryStates>
      <FormDialog
        open={editing !== null}
        onOpenChange={(o) => !o && setEditing(null)}
        title={editing ? t(`settings.numbering.types.${editing.doc_type}`) : ''}
        submitLabel={t('actions.save')}
        busy={save.isPending}
        onSubmit={() =>
          save.mutate(
            { pattern },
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
          label={t('settings.numbering.pattern')}
          required
          maxLength={60}
          hint={t('settings.numbering.hint')}
          value={pattern}
          error={save.fieldErrors.pattern}
          onChange={(e) => setPattern(e.target.value)}
        />
      </FormDialog>
    </div>
  );
}

// ------------------------------------------------------------------ page

function TabbedPage({
  title,
  tabs,
}: {
  title: string;
  tabs: { id: string; label: string; body: React.ReactNode }[];
}) {
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold">
        {title}
      </h1>
      <Tabs.Root defaultValue={tabs[0]?.id}>
        <Tabs.List
          aria-label={title}
          className="mb-4 flex flex-wrap gap-1 border-b border-slate-200"
        >
          {tabs.map((tab) => (
            <Tabs.Trigger
              key={tab.id}
              value={tab.id}
              className="min-h-10 rounded-t-md px-4 text-sm text-slate-700 data-[state=active]:border-b-2 data-[state=active]:border-brand-700 data-[state=active]:font-semibold data-[state=active]:text-brand-800"
            >
              {tab.label}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        {tabs.map((tab) => (
          <Tabs.Content key={tab.id} value={tab.id}>
            {tab.body}
          </Tabs.Content>
        ))}
      </Tabs.Root>
    </section>
  );
}

/** Setting > Mahal profile: the mahal's details and document numbering. */
export function SettingsPage() {
  const { t } = useTranslation();
  return (
    <TabbedPage
      title={t('settings.title')}
      tabs={[
        { id: 'profile', label: t('settings.tabs.profile'), body: <ProfileTab /> },
        { id: 'numbering', label: t('settings.tabs.numbering'), body: <NumberingTab /> },
      ]}
    />
  );
}

/** Setting > Financial years: years and month locks (Treasurers may view these). */
export function YearsPage() {
  const { t } = useTranslation();
  return (
    <TabbedPage
      title={t('settings.yearsTitle')}
      tabs={[
        { id: 'years', label: t('settings.tabs.years'), body: <YearsTab /> },
        { id: 'locks', label: t('settings.tabs.locks'), body: <LocksTab /> },
      ]}
    />
  );
}
