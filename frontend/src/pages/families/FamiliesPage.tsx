import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from '@tanstack/react-router';
import { Download, Plus } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { FormError, SelectField, TextField } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { ApiError, API_BASE, apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import type { DuplicateMatch, Family, FamilyListItem, FamilyStatus, Page } from '../../lib/types';
import { useApiMutation } from '../../lib/useApiMutation';
import { EMPTY_MEMBER, MemberFields, memberBody, statusLabel, useAreas } from './shared';

const STATUSES: FamilyStatus[] = ['active', 'migrated', 'dissolved'];
export const FAMILIES_KEY = ['families'];
// Menu pages are registered from a list, so their paths are not in the typed route map.
export const FAMILIES_PATH: string = '/families';

export function FamiliesPage() {
  const { t } = useTranslation();
  const can = useCan();
  const areas = useAreas();
  const [q, setQ] = useState('');
  const [search, setSearch] = useState('');
  const [areaId, setAreaId] = useState('');
  const [status, setStatus] = useState('');
  const [showDeleted, setShowDeleted] = useState(false);
  const [page, setPage] = useState(1);

  const params = new URLSearchParams({ page: String(page), page_size: '25' });
  if (search) params.set('q', search);
  if (areaId) params.set('area_id', areaId);
  if (status) params.set('status', status);
  if (showDeleted) params.set('include_deleted', 'true');
  const filterOnly = new URLSearchParams(params);
  filterOnly.delete('page');
  filterOnly.delete('page_size');

  const list = useQuery({
    queryKey: [...FAMILIES_KEY, params.toString()],
    queryFn: () => apiRequest<Page<FamilyListItem>>(`/families?${params}`),
    placeholderData: keepPreviousData,
  });

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('families.title')}
        </h1>
        <div className="flex flex-wrap gap-2">
          {can('families', 'export') && (
            <a
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium hover:bg-slate-50"
              href={`${API_BASE}/families/export.csv?${filterOnly}`}
            >
              <Download className="size-4" aria-hidden="true" />
              {t('families.exportCsv')}
            </a>
          )}
          {can('families', 'export') && (
            <a
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium hover:bg-slate-50"
              href={`${API_BASE}/families/export.xlsx?${filterOnly}`}
            >
              <Download className="size-4" aria-hidden="true" />
              {t('families.exportExcel')}
            </a>
          )}
          {can('families', 'add') && (
            <Link
              to="/families/new"
              className="inline-flex min-h-10 items-center gap-2 rounded-md bg-brand-700 px-4 text-sm font-medium text-white hover:bg-brand-800"
            >
              <Plus className="size-4" aria-hidden="true" />
              {t('families.add')}
            </Link>
          )}
        </div>
      </div>

      <form
        role="search"
        className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-[1fr_12rem_10rem_auto_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(q.trim());
        }}
      >
        <TextField
          label={t('actions.search')}
          hint={t('families.searchHint')}
          value={q}
          maxLength={60}
          onChange={(e) => setQ(e.target.value)}
        />
        <SelectField
          label={t('families.area')}
          value={areaId}
          onChange={(e) => {
            setPage(1);
            setAreaId(e.target.value);
          }}
        >
          <option value="">{t('common.all')}</option>
          {(areas.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label={t('common.status')}
          value={status}
          onChange={(e) => {
            setPage(1);
            setStatus(e.target.value);
          }}
        >
          <option value="">{t('common.all')}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`families.statuses.${s}`)}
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
        <EmptyState description={t('families.empty')} />
      ) : (
        <>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">{t('families.title')}</caption>
              <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('families.familyNo')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('families.houseName')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('families.head')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('families.area')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t('families.members')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('common.status')}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {list.data.items.map((f) => (
                  <tr key={f.id} className="block p-4 md:table-row md:p-0">
                    <td className="block font-medium md:table-cell md:px-4 md:py-3">
                      <Link
                        to="/families/$familyId"
                        params={{ familyId: f.id }}
                        className="text-brand-800 underline-offset-2 hover:underline"
                      >
                        {f.family_no}
                      </Link>
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {f.house_name}
                      {f.house_no && <span className="text-slate-600"> ({f.house_no})</span>}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">{f.head_name ?? '—'}</td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {f.area.name}
                      {f.ward_no && (
                        <span className="text-slate-600">
                          {' '}
                          · {t('masters.wardNo')} {f.ward_no}
                        </span>
                      )}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3 md:text-right">
                      <span className="md:hidden">{t('families.members')}: </span>
                      {f.member_count}
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {statusLabel(t, f.status, f.is_deleted)}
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
    </section>
  );
}

interface FamilyForm {
  house_name: string;
  house_no: string;
  area_id: string;
  ward_no: string;
  address: string;
  pin_code: string;
  phone: string;
  landline: string;
  notes: string;
}

const EMPTY_FAMILY: FamilyForm = {
  house_name: '',
  house_no: '',
  area_id: '',
  ward_no: '',
  address: '',
  pin_code: '',
  phone: '',
  landline: '',
  notes: '',
};

export function familyBody(f: FamilyForm) {
  return {
    house_name: f.house_name,
    house_no: f.house_no,
    area_id: f.area_id || null,
    ward_no: f.ward_no.trim() ? Number(f.ward_no) : null,
    address: f.address,
    pin_code: f.pin_code,
    phone: f.phone,
    landline: f.landline,
    notes: f.notes,
  };
}

export function FamilyFields({
  form,
  setForm,
  errors,
  maskedPhone,
}: {
  form: FamilyForm;
  setForm: (f: FamilyForm) => void;
  errors: Record<string, string[]>;
  maskedPhone?: string;
}) {
  const { t } = useTranslation();
  const areas = useAreas();
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <TextField
        label={t('families.houseName')}
        required
        maxLength={120}
        value={form.house_name}
        error={errors.house_name}
        onChange={(e) => setForm({ ...form, house_name: e.target.value })}
      />
      <TextField
        label={t('families.houseNo')}
        maxLength={20}
        value={form.house_no}
        error={errors.house_no}
        onChange={(e) => setForm({ ...form, house_no: e.target.value })}
      />
      <SelectField
        label={t('families.area')}
        required
        value={form.area_id}
        error={errors.area_id}
        onChange={(e) => setForm({ ...form, area_id: e.target.value })}
      >
        <option value="">{t('masters.banks.choose')}</option>
        {(areas.data ?? []).map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </SelectField>
      <TextField
        label={t('masters.wardNo')}
        type="number"
        inputMode="numeric"
        min={1}
        max={999}
        value={form.ward_no}
        error={errors.ward_no}
        onChange={(e) => setForm({ ...form, ward_no: e.target.value })}
      />
      <div className="sm:col-span-2">
        <label className="flex flex-col gap-1 text-sm font-medium text-slate-800">
          {t('families.address')}
          <textarea
            className="min-h-20 rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
            maxLength={500}
            value={form.address}
            aria-invalid={errors.address ? true : undefined}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
          />
        </label>
        {errors.address && <p className="text-sm text-red-700">{errors.address.join(' ')}</p>}
      </div>
      <TextField
        label={t('families.pin')}
        inputMode="numeric"
        maxLength={6}
        value={form.pin_code}
        error={errors.pin_code}
        onChange={(e) => setForm({ ...form, pin_code: e.target.value })}
      />
      <TextField
        label={t('families.familyPhone')}
        inputMode="tel"
        maxLength={16}
        hint={maskedPhone ? t('families.keepContact', { value: maskedPhone }) : undefined}
        value={form.phone}
        error={errors.phone}
        onChange={(e) => setForm({ ...form, phone: e.target.value })}
      />
      <TextField
        label={t('families.landline')}
        inputMode="tel"
        maxLength={20}
        value={form.landline}
        error={errors.landline}
        onChange={(e) => setForm({ ...form, landline: e.target.value })}
      />
      <div className="sm:col-span-2">
        <label className="flex flex-col gap-1 text-sm font-medium text-slate-800">
          {t('families.notes')}
          <textarea
            className="min-h-20 rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
            maxLength={1000}
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
        </label>
      </div>
    </div>
  );
}

export type { FamilyForm };
export { EMPTY_FAMILY };

/** Add Family: family details plus the head of family in one save (FR-4.1, FR-4.6). */
export function FamilyNewPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [family, setFamily] = useState<FamilyForm>(EMPTY_FAMILY);
  const [head, setHead] = useState(EMPTY_MEMBER);
  const [matches, setMatches] = useState<DuplicateMatch[] | null>(null);
  const save = useApiMutation<Record<string, unknown>, Family>('POST', '/families', [FAMILIES_KEY]);

  const submit = (confirm: boolean) => {
    save.mutate(
      {
        ...familyBody(family),
        head: memberBody(head, { withRelation: false, contact: true }),
        confirm_duplicate: confirm,
      },
      {
        onSuccess: (created) =>
          void navigate({ to: '/families/$familyId', params: { familyId: created.id } }),
        onError: async (err: ApiError) => {
          if (err.code !== 'possible_duplicate') return;
          const qs = new URLSearchParams({
            phone: family.phone || head.phone,
            head_name: head.name,
            house_name: family.house_name,
          });
          setMatches(await apiRequest<DuplicateMatch[]>(`/families/check-duplicates?${qs}`));
        },
      },
    );
  };

  return (
    <section aria-labelledby="page-title" className="max-w-3xl">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold">
        {t('families.add')}
      </h1>
      <form
        noValidate
        className="flex flex-col gap-6"
        onSubmit={(e) => {
          e.preventDefault();
          if (!save.isPending) submit(false);
        }}
      >
        {matches && matches.length > 0 ? (
          <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-4 text-sm">
            <p className="font-medium text-amber-900">{t('families.duplicateTitle')}</p>
            <ul className="my-2 list-disc pl-5">
              {matches.map((m) => (
                <li key={m.id}>
                  <Link
                    to="/families/$familyId"
                    params={{ familyId: m.id }}
                    className="text-brand-800 underline"
                  >
                    {m.family_no} {m.house_name}
                  </Link>
                  {m.head_name && ` (${m.head_name})`}: {m.reason}
                </li>
              ))}
            </ul>
            <Button variant="secondary" loading={save.isPending} onClick={() => submit(true)}>
              {t('families.saveAnyway')}
            </Button>
          </div>
        ) : (
          save.formError &&
          save.error?.code !== 'possible_duplicate' && <FormError message={save.formError} />
        )}
        <fieldset className="rounded-lg border border-slate-200 bg-white p-4">
          <legend className="px-1 text-lg font-semibold">{t('families.familyDetails')}</legend>
          <FamilyFields form={family} setForm={setFamily} errors={save.fieldErrors} />
        </fieldset>
        <fieldset className="rounded-lg border border-slate-200 bg-white p-4">
          <legend className="px-1 text-lg font-semibold">{t('families.head')}</legend>
          <MemberFields
            form={head}
            setForm={setHead}
            errors={save.fieldErrors}
            prefix="head."
            showRelation={false}
          />
        </fieldset>
        <p className="text-sm text-slate-600">{t('families.afterSave')}</p>
        <div className="flex gap-2">
          <Button type="submit" loading={save.isPending} loadingLabel={t('actions.saving')}>
            {t('actions.save')}
          </Button>
          <Link
            to={FAMILIES_PATH}
            className="inline-flex min-h-10 items-center rounded-md border border-slate-300 bg-white px-4 text-sm font-medium"
          >
            {t('actions.cancel')}
          </Link>
        </div>
      </form>
    </section>
  );
}
