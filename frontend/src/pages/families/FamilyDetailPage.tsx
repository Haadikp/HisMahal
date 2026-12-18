import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from '@tanstack/react-router';
import clsx from 'clsx';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { FormDialog } from '../../components/ui/FormDialog';
import { useToast } from '../../components/ui/Toast';
import { apiRequest } from '../../lib/api';
import { useCan, useMe } from '../../lib/auth';
import { formatDate, formatDateTime } from '../../lib/format';
import type { Consent, Family, HistoryRow, Member, MemberStatus, Relation } from '../../lib/types';
import { RELATIONS } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';
import {
  EMPTY_FAMILY,
  FAMILIES_KEY,
  FAMILIES_PATH,
  familyBody,
  FamilyFields,
  type FamilyForm,
} from './FamiliesPage';
import { EMPTY_MEMBER, MemberFields, memberBody, memberToForm, statusLabel } from './shared';

type Tab = 'details' | 'members' | 'consent' | 'history';
const TABS: Tab[] = ['details', 'members', 'consent', 'history'];

export function FamilyDetailPage() {
  const { t } = useTranslation();
  const { familyId } = useParams({ from: '/families/$familyId' });
  const [tab, setTab] = useState<Tab>('members');
  const key = [...FAMILIES_KEY, 'detail', familyId];
  const family = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<Family>(`/families/${familyId}`),
  });

  if (family.isPending) return <LoadingState />;
  if (family.isError)
    return (
      <ErrorState
        message={family.error.message}
        requestId={(family.error as { requestId?: string }).requestId}
        onRetry={() => void family.refetch()}
      />
    );
  const f = family.data;

  return (
    <section aria-labelledby="page-title">
      <p className="mb-1 text-sm">
        <Link to={FAMILIES_PATH} className="text-brand-800 underline">
          {t('families.backToList')}
        </Link>
      </p>
      <h1 id="page-title" className="text-2xl font-semibold">
        {f.family_no} · {f.house_name}
      </h1>
      <p className="mb-4 text-slate-600">
        {f.head_name ?? '—'} · {f.area.name} · {statusLabel(t, f.status, f.is_deleted)}
      </p>

      <div role="tablist" aria-label={t('families.sections')} className="mb-4 flex gap-1 border-b">
        {TABS.map((name) => (
          <button
            key={name}
            role="tab"
            id={`tab-${name}`}
            aria-selected={tab === name}
            aria-controls={`panel-${name}`}
            tabIndex={tab === name ? 0 : -1}
            className={clsx(
              '-mb-px min-h-10 border-b-2 px-4 text-sm font-medium',
              tab === name
                ? 'border-brand-700 text-brand-800'
                : 'border-transparent text-slate-600 hover:text-slate-900',
            )}
            onClick={() => setTab(name)}
            onKeyDown={(e) => {
              const i = TABS.indexOf(tab);
              if (e.key === 'ArrowRight') setTab(TABS[(i + 1) % TABS.length]);
              if (e.key === 'ArrowLeft') setTab(TABS[(i + TABS.length - 1) % TABS.length]);
            }}
          >
            {t(`families.tabs.${name}`)}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'details' && <DetailsTab family={f} />}
        {tab === 'members' && <MembersTab family={f} queryKey={key} />}
        {tab === 'consent' && <ConsentTab family={f} />}
        {tab === 'history' && <HistoryTab family={f} />}
      </div>
    </section>
  );
}

function useContact() {
  const me = useMe();
  return Boolean(me.data?.is_superuser || me.data?.field_groups.includes('member_contact'));
}

function DetailsTab({ family }: { family: Family }) {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const contact = useContact();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<FamilyForm>(EMPTY_FAMILY);
  const [status, setStatus] = useState(family.status);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const save = useApiMutation<Record<string, unknown>, Family>('PATCH', `/families/${family.id}`, [
    FAMILIES_KEY,
  ]);
  const remove = useApiMutation<void, void>('DELETE', `/families/${family.id}`, [FAMILIES_KEY]);
  const restore = useApiMutation<void, Family>('POST', `/families/${family.id}/restore`, [
    FAMILIES_KEY,
  ]);

  const openEdit = () => {
    setForm({
      house_name: family.house_name,
      house_no: family.house_no,
      area_id: family.area.id,
      ward_no: family.ward_no ? String(family.ward_no) : '',
      address: family.address,
      pin_code: family.pin_code,
      phone: contact ? family.phone.replace(/^\+91/, '') : '',
      landline: contact ? family.landline : '',
      notes: family.notes,
    });
    setStatus(family.status);
    save.reset();
    setOpen(true);
  };

  const rows: [string, string][] = [
    [t('families.familyNo'), family.family_no],
    [t('families.houseName'), family.house_name],
    [t('families.houseNo'), family.house_no || '—'],
    [t('families.area'), family.area.name],
    [t('masters.wardNo'), family.ward_no ? String(family.ward_no) : '—'],
    [t('families.address'), family.address || '—'],
    [t('families.pin'), family.pin_code || '—'],
    [t('families.familyPhone'), family.phone || '—'],
    [t('families.landline'), family.landline || '—'],
    [t('families.notes'), family.notes || '—'],
    [t('families.registered'), formatDateTime(family.created_at)],
  ];

  return (
    <div className="max-w-3xl">
      <dl className="grid gap-x-6 gap-y-2 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[12rem_1fr]">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-sm text-slate-600">{k}</dt>
            <dd className="whitespace-pre-line break-words">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        {family.is_deleted
          ? can('families', 'delete') && (
              <Button
                variant="secondary"
                loading={restore.isPending}
                onClick={() =>
                  restore.mutate(undefined, { onSuccess: () => notify(t('families.restored')) })
                }
              >
                {t('actions.restore')}
              </Button>
            )
          : can('families', 'edit') && (
              <Button onClick={openEdit}>{t('families.editDetails')}</Button>
            )}
        {!family.is_deleted && can('families', 'delete') && (
          <Button
            variant="ghost"
            className="text-red-700"
            onClick={() => {
              remove.reset();
              setConfirmDelete(true);
            }}
          >
            {t('families.deleteFamily')}
          </Button>
        )}
      </div>

      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title={t('families.editDetails')}
        submitLabel={t('actions.save')}
        busy={save.isPending}
        onSubmit={() => {
          const body: Record<string, unknown> = {
            ...familyBody(form),
            status,
            version: family.version,
          };
          if (!contact && !form.phone.trim()) delete body.phone;
          if (!contact && !form.landline.trim()) delete body.landline;
          save.mutate(body, {
            onSuccess: () => {
              setOpen(false);
              notify(t('families.updated'));
            },
          });
        }}
      >
        <FormError message={save.formError} />
        <FamilyFields
          form={form}
          setForm={setForm}
          errors={save.fieldErrors}
          maskedPhone={contact ? undefined : family.phone || undefined}
        />
        <SelectField
          label={t('common.status')}
          value={status}
          hint={t('families.statusHint')}
          onChange={(e) => setStatus(e.target.value as Family['status'])}
        >
          {(['active', 'migrated', 'dissolved'] as const).map((s) => (
            <option key={s} value={s}>
              {t(`families.statuses.${s}`)}
            </option>
          ))}
        </SelectField>
      </FormDialog>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={t('families.deleteTitle', { no: family.family_no })}
        description={remove.formError ?? t('families.deleteBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setConfirmDelete(false);
              notify(t('families.deleted'));
            },
          })
        }
      />
    </div>
  );
}

function MembersTab({ family, queryKey }: { family: Family; queryKey: unknown[] }) {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const contact = useContact();
  const editable = can('families', 'edit') && !family.is_deleted;
  const [editing, setEditing] = useState<Member | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_MEMBER);
  const [status, setStatus] = useState<MemberStatus>('active');
  const [statusDate, setStatusDate] = useState('');
  const [migratedTo, setMigratedTo] = useState('');
  const [toDelete, setToDelete] = useState<Member | null>(null);
  const [headOpen, setHeadOpen] = useState(false);
  const [newHead, setNewHead] = useState('');
  const [oldHeadRelation, setOldHeadRelation] = useState<Relation>('father');
  const [requestFor, setRequestFor] = useState<Member | null>(null);
  const [reqKind, setReqKind] = useState<'export' | 'erase'>('export');
  const [reqReason, setReqReason] = useState('');

  const save = useApiMutation<Record<string, unknown>, Member>(
    editing ? 'PATCH' : 'POST',
    editing ? `/members/${editing.id}` : `/families/${family.id}/members`,
    [queryKey],
  );
  const remove = useApiMutation<void, void>('DELETE', () => `/members/${toDelete?.id}`, [queryKey]);
  const changeHead = useApiMutation<Record<string, unknown>, Family>(
    'POST',
    `/families/${family.id}/change-head`,
    [queryKey, FAMILIES_KEY],
  );
  const request = useApiMutation<Record<string, unknown>, unknown>('POST', '/data-requests', [
    ['data-requests'],
  ]);

  const head = family.members.find((m) => m.is_head);
  const openAdd = () => {
    setEditing(null);
    setForm(EMPTY_MEMBER);
    save.reset();
    setOpen(true);
  };
  const openEdit = (m: Member) => {
    setEditing(m);
    setForm(memberToForm(m, contact));
    setStatus(m.status);
    setStatusDate(m.status_date ?? '');
    setMigratedTo(m.migrated_to);
    save.reset();
    setOpen(true);
  };
  const submit = () => {
    const body = memberBody(form, { withRelation: !editing?.is_head, contact });
    if (editing) {
      body.version = editing.version;
      body.status = status;
      body.status_date = status === 'active' ? null : statusDate || null;
      body.migrated_to = status === 'migrated' ? migratedTo : '';
    }
    save.mutate(body, {
      onSuccess: () => {
        setOpen(false);
        notify(t(editing ? 'families.memberUpdated' : 'families.memberAdded'));
      },
    });
  };

  return (
    <div>
      {editable && (
        <div className="mb-3 flex flex-wrap gap-2">
          <Button onClick={openAdd}>{t('families.addMember')}</Button>
          <Button
            variant="secondary"
            onClick={() => {
              changeHead.reset();
              setNewHead('');
              setHeadOpen(true);
            }}
          >
            {t('families.changeHead')}
          </Button>
        </div>
      )}
      <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {family.members.map((m) => (
          <li key={m.id} className="flex flex-wrap items-start justify-between gap-2 px-4 py-3">
            <div className="min-w-0">
              <p className="font-medium">
                {m.name}
                {m.is_head && (
                  <span className="ml-2 rounded bg-brand-50 px-2 py-0.5 text-xs text-brand-800">
                    {t('families.relations.head')}
                  </span>
                )}
              </p>
              <p className="text-sm text-slate-600">
                {[
                  m.is_head ? null : t(`families.relations.${m.relation}`),
                  t(`families.genders.${m.gender}`),
                  m.age !== null ? t('families.ageYears', { age: m.age }) : null,
                  m.education ? `${m.education.category} ${m.education.spec}` : null,
                  m.occupation || null,
                  m.phone || null,
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
              {m.status !== 'active' && (
                <p className="text-sm text-amber-800">
                  {t(`families.memberStatuses.${m.status}`)}
                  {m.status_date && ` ${formatDate(m.status_date)}`}
                  {m.migrated_to && ` · ${m.migrated_to}`}
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {editable && !m.is_anonymised && (
                <Button
                  variant="secondary"
                  aria-label={`${t('actions.edit')} ${m.name}`}
                  onClick={() => openEdit(m)}
                >
                  {t('actions.edit')}
                </Button>
              )}
              {can('data_requests', 'add') && !m.is_anonymised && (
                <Button
                  variant="ghost"
                  aria-label={`${t('families.dataRequest')} ${m.name}`}
                  onClick={() => {
                    request.reset();
                    setReqKind('export');
                    setReqReason('');
                    setRequestFor(m);
                  }}
                >
                  {t('families.dataRequest')}
                </Button>
              )}
              {can('families', 'delete') && !m.is_head && !family.is_deleted && (
                <Button
                  variant="ghost"
                  className="text-red-700"
                  aria-label={`${t('actions.delete')} ${m.name}`}
                  onClick={() => {
                    remove.reset();
                    setToDelete(m);
                  }}
                >
                  {t('actions.delete')}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>

      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title={editing ? `${t('actions.edit')}: ${editing.name}` : t('families.addMember')}
        submitLabel={t('actions.save')}
        busy={save.isPending}
        onSubmit={submit}
      >
        <FormError message={save.formError} />
        <MemberFields
          form={form}
          setForm={setForm}
          errors={save.fieldErrors}
          showRelation={!editing?.is_head}
          maskedPhone={editing && !contact ? editing.phone || undefined : undefined}
          maskedEmail={editing && !contact ? editing.email || undefined : undefined}
        />
        {editing && (
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              label={t('families.memberStatus')}
              value={status}
              disabled={editing.is_head}
              hint={editing.is_head ? t('families.headStatusHint') : undefined}
              error={save.fieldErrors.status}
              onChange={(e) => setStatus(e.target.value as MemberStatus)}
            >
              {(['active', 'deceased', 'migrated'] as const).map((s) => (
                <option key={s} value={s}>
                  {t(`families.memberStatuses.${s}`)}
                </option>
              ))}
            </SelectField>
            {status !== 'active' && (
              <TextField
                label={t('families.statusDate')}
                type="date"
                required
                value={statusDate}
                error={save.fieldErrors.status_date}
                onChange={(e) => setStatusDate(e.target.value)}
              />
            )}
            {status === 'migrated' && (
              <TextField
                label={t('families.migratedTo')}
                maxLength={120}
                value={migratedTo}
                error={save.fieldErrors.migrated_to}
                onChange={(e) => setMigratedTo(e.target.value)}
              />
            )}
          </div>
        )}
      </FormDialog>

      <FormDialog
        open={headOpen}
        onOpenChange={setHeadOpen}
        title={t('families.changeHead')}
        submitLabel={t('families.changeHead')}
        busy={changeHead.isPending}
        onSubmit={() =>
          changeHead.mutate(
            { member_id: newHead, old_head_relation: oldHeadRelation },
            {
              onSuccess: () => {
                setHeadOpen(false);
                notify(t('families.headChanged'));
              },
            },
          )
        }
      >
        <FormError message={changeHead.formError} />
        <SelectField
          label={t('families.newHead')}
          required
          value={newHead}
          error={changeHead.fieldErrors.member_id}
          onChange={(e) => setNewHead(e.target.value)}
        >
          <option value="">{t('masters.banks.choose')}</option>
          {family.members
            .filter((m) => !m.is_head && m.status === 'active')
            .map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
        </SelectField>
        {head && (
          <SelectField
            label={t('families.oldHeadRelation', { name: head.name })}
            required
            hint={t('families.oldHeadHint')}
            value={oldHeadRelation}
            error={changeHead.fieldErrors.old_head_relation}
            onChange={(e) => setOldHeadRelation(e.target.value as Relation)}
          >
            {RELATIONS.filter((r) => r !== 'head').map((r) => (
              <option key={r} value={r}>
                {t(`families.relations.${r}`)}
              </option>
            ))}
          </SelectField>
        )}
      </FormDialog>

      <FormDialog
        open={requestFor !== null}
        onOpenChange={(o) => !o && setRequestFor(null)}
        title={t('families.dataRequestFor', { name: requestFor?.name ?? '' })}
        submitLabel={t('families.submitRequest')}
        busy={request.isPending}
        onSubmit={() =>
          request.mutate(
            { member_id: requestFor?.id, kind: reqKind, reason: reqReason },
            {
              onSuccess: () => {
                setRequestFor(null);
                notify(t('families.requestSent'));
              },
            },
          )
        }
      >
        <FormError message={request.formError} />
        <SelectField
          label={t('families.requestKind')}
          value={reqKind}
          onChange={(e) => setReqKind(e.target.value as 'export' | 'erase')}
        >
          <option value="export">{t('dataRequests.kinds.export')}</option>
          <option value="erase">{t('dataRequests.kinds.erase')}</option>
        </SelectField>
        <TextField
          label={t('dataRequests.reason')}
          required
          maxLength={500}
          hint={t('families.requestHint')}
          value={reqReason}
          error={request.fieldErrors.reason}
          onChange={(e) => setReqReason(e.target.value)}
        />
      </FormDialog>

      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(o) => !o && setToDelete(null)}
        title={t('masters.deleteTitle', { name: toDelete?.name ?? '' })}
        description={remove.formError ?? t('families.deleteMemberBody')}
        confirmLabel={t('actions.delete')}
        busy={remove.isPending}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              setToDelete(null);
              notify(t('families.memberDeleted'));
            },
          })
        }
      />
    </div>
  );
}

function ConsentTab({ family }: { family: Family }) {
  const { t } = useTranslation();
  const can = useCan();
  const notify = useToast();
  const key = [...FAMILIES_KEY, 'consents', family.id];
  const consents = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<Consent[]>(`/families/${family.id}/consents`),
  });
  const [open, setOpen] = useState(false);
  const [givenBy, setGivenBy] = useState('');
  const [givenAt, setGivenAt] = useState(() => new Date().toISOString().slice(0, 10));
  const [covers, setCovers] = useState<string[]>([]);
  const [guardian, setGuardian] = useState<string[]>([]);
  const [withdrawing, setWithdrawing] = useState<Consent | null>(null);
  const [note, setNote] = useState('');
  const add = useApiMutation<Record<string, unknown>, Consent>(
    'POST',
    `/families/${family.id}/consents`,
    [key],
  );
  const withdraw = useApiMutation<Record<string, unknown>, Consent>(
    'POST',
    () => `/consents/${withdrawing?.id}/withdraw`,
    [key],
  );
  const living = family.members.filter((m) => m.status === 'active');
  const toggle = (list: string[], id: string) =>
    list.includes(id) ? list.filter((x) => x !== id) : [...list, id];

  return (
    <div className="max-w-3xl">
      <p className="mb-3 text-sm text-slate-600">{t('families.consentIntro')}</p>
      {can('families', 'edit') && !family.is_deleted && (
        <Button
          className="mb-3"
          onClick={() => {
            add.reset();
            setGivenBy(family.members.find((m) => m.is_head)?.id ?? '');
            setCovers(living.map((m) => m.id));
            setGuardian(living.filter((m) => m.age !== null && m.age < 18).map((m) => m.id));
            setOpen(true);
          }}
        >
          {t('families.recordConsent')}
        </Button>
      )}
      {consents.isPending ? (
        <LoadingState />
      ) : consents.isError ? (
        <ErrorState message={consents.error.message} onRetry={() => void consents.refetch()} />
      ) : consents.data.length === 0 ? (
        <EmptyState description={t('families.noConsent')} />
      ) : (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {consents.data.map((c) => (
            <li key={c.id} className="flex flex-wrap justify-between gap-2 px-4 py-3">
              <div>
                <p className="font-medium">
                  {t('families.consentBy', { name: c.given_by.name, date: formatDate(c.given_at) })}
                </p>
                <p className="text-sm text-slate-600">
                  {t('families.covers')}: {c.covers.map((m) => m.name).join(', ')}
                </p>
                {c.guardian_for.length > 0 && (
                  <p className="text-sm text-slate-600">
                    {t('families.guardianFor')}: {c.guardian_for.map((m) => m.name).join(', ')}
                  </p>
                )}
                {c.withdrawn_at && (
                  <p className="text-sm text-amber-800">
                    {t('families.withdrawnOn', { date: formatDate(c.withdrawn_at) })}:{' '}
                    {c.withdrawn_note}
                  </p>
                )}
              </div>
              {!c.withdrawn_at && can('families', 'edit') && (
                <Button
                  variant="ghost"
                  onClick={() => {
                    withdraw.reset();
                    setNote('');
                    setWithdrawing(c);
                  }}
                >
                  {t('families.withdraw')}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      <FormDialog
        open={open}
        onOpenChange={setOpen}
        title={t('families.recordConsent')}
        submitLabel={t('actions.save')}
        busy={add.isPending}
        onSubmit={() =>
          add.mutate(
            { given_by_id: givenBy, given_at: givenAt, covers, guardian_for: guardian },
            {
              onSuccess: () => {
                setOpen(false);
                notify(t('families.consentSaved'));
              },
            },
          )
        }
      >
        <FormError message={add.formError} />
        <SelectField
          label={t('families.givenBy')}
          required
          value={givenBy}
          error={add.fieldErrors.given_by_id}
          onChange={(e) => setGivenBy(e.target.value)}
        >
          {living.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </SelectField>
        <TextField
          label={t('families.givenAt')}
          type="date"
          required
          value={givenAt}
          error={add.fieldErrors.given_at}
          onChange={(e) => setGivenAt(e.target.value)}
        />
        <fieldset>
          <legend className="mb-1 text-sm font-medium">{t('families.covers')}</legend>
          {living.map((m) => (
            <label key={m.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4"
                checked={covers.includes(m.id)}
                onChange={() => setCovers(toggle(covers, m.id))}
              />
              {m.name}
            </label>
          ))}
          {add.fieldErrors.covers && (
            <p className="text-sm text-red-700">{add.fieldErrors.covers.join(' ')}</p>
          )}
        </fieldset>
        <fieldset>
          <legend className="mb-1 text-sm font-medium">{t('families.guardianFor')}</legend>
          {living
            .filter((m) => m.age === null || m.age < 18)
            .map((m) => (
              <label key={m.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4"
                  checked={guardian.includes(m.id)}
                  onChange={() => setGuardian(toggle(guardian, m.id))}
                />
                {m.name}
              </label>
            ))}
          {add.fieldErrors.guardian_for && (
            <p className="text-sm text-red-700">{add.fieldErrors.guardian_for.join(' ')}</p>
          )}
        </fieldset>
      </FormDialog>

      <FormDialog
        open={withdrawing !== null}
        onOpenChange={(o) => !o && setWithdrawing(null)}
        title={t('families.withdraw')}
        submitLabel={t('families.withdraw')}
        busy={withdraw.isPending}
        onSubmit={() =>
          withdraw.mutate(
            { note },
            {
              onSuccess: () => {
                setWithdrawing(null);
                notify(t('families.consentWithdrawn'));
              },
            },
          )
        }
      >
        <FormError message={withdraw.formError} />
        <TextField
          label={t('families.withdrawNote')}
          required
          maxLength={300}
          value={note}
          error={withdraw.fieldErrors.note}
          onChange={(e) => setNote(e.target.value)}
        />
      </FormDialog>
    </div>
  );
}

function HistoryTab({ family }: { family: Family }) {
  const { t } = useTranslation();
  const history = useQuery({
    queryKey: [...FAMILIES_KEY, 'history', family.id],
    queryFn: () => apiRequest<HistoryRow[]>(`/families/${family.id}/history`),
  });
  const names = new Map(family.members.map((m) => [m.id, m.name]));
  if (history.isPending) return <LoadingState />;
  if (history.isError)
    return <ErrorState message={history.error.message} onRetry={() => void history.refetch()} />;
  if (history.data.length === 0) return <EmptyState />;
  return (
    <ol className="max-w-3xl divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
      {history.data.map((h, i) => (
        <li key={`${h.at}-${i}`} className="px-4 py-3 text-sm">
          <p>
            <span className="font-medium">{formatDateTime(h.at)}</span> · {h.actor ?? '—'} ·{' '}
            {t(`families.historyActions.${h.action}`, { defaultValue: h.action })}{' '}
            {t(`families.historyTables.${h.table}`, { defaultValue: h.table })}
            {h.table === 'members' && names.get(h.record_id) && `: ${names.get(h.record_id)}`}
          </p>
          {h.changes && Object.keys(h.changes).length > 0 && (
            <p className="text-slate-600">{Object.keys(h.changes).join(', ')}</p>
          )}
        </li>
      ))}
    </ol>
  );
}
