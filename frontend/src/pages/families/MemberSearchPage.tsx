import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { Download } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { EmptyState, ErrorState, LoadingState } from '../../components/states/States';
import { Button } from '../../components/ui/Button';
import { SelectField, TextField } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { API_BASE, apiRequest } from '../../lib/api';
import { useCan } from '../../lib/auth';
import type { MemberRow, Page } from '../../lib/types';
import { useAreas, useEducationLevels } from './shared';

interface Filters {
  q: string;
  area_id: string;
  status: string;
  gender: string;
  age_min: string;
  age_max: string;
  education_level_id: string;
}

const EMPTY: Filters = {
  q: '',
  area_id: '',
  status: '',
  gender: '',
  age_min: '',
  age_max: '',
  education_level_id: '',
};

/** Member Search (FR-4.4) and the filtered member list with export (FR-4.5). */
export function MemberSearchPage() {
  const { t } = useTranslation();
  const can = useCan();
  const areas = useAreas();
  const levels = useEducationLevels();
  const [draft, setDraft] = useState<Filters>(EMPTY);
  const [applied, setApplied] = useState<Filters>(EMPTY);
  const [page, setPage] = useState(1);

  const filterParams = new URLSearchParams();
  for (const [k, v] of Object.entries(applied)) if (v.trim()) filterParams.set(k, v.trim());
  const params = new URLSearchParams(filterParams);
  params.set('page', String(page));
  params.set('page_size', '25');
  const active = filterParams.toString() !== '';

  const list = useQuery({
    queryKey: ['members', params.toString()],
    queryFn: () => apiRequest<Page<MemberRow>>(`/members?${params}`),
    placeholderData: keepPreviousData,
    enabled: active,
  });
  const set = (k: keyof Filters) => (e: { target: { value: string } }) =>
    setDraft({ ...draft, [k]: e.target.value });
  const canExport = can('member_search', 'export') || can('families', 'export');

  return (
    <section aria-labelledby="page-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 id="page-title" className="text-2xl font-semibold">
          {t('memberSearch.title')}
        </h1>
        {canExport && active && (
          <div className="flex flex-wrap gap-2">
            <a
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium hover:bg-slate-50"
              href={`${API_BASE}/members/export.csv?${filterParams}`}
            >
              <Download className="size-4" aria-hidden="true" />
              {t('families.exportCsv')}
            </a>
            <a
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium hover:bg-slate-50"
              href={`${API_BASE}/members/export.xlsx?${filterParams}`}
            >
              <Download className="size-4" aria-hidden="true" />
              {t('families.exportExcel')}
            </a>
          </div>
        )}
      </div>
      <form
        role="search"
        className="mb-4 grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setApplied(draft);
        }}
      >
        <div className="sm:col-span-2">
          <TextField
            label={t('actions.search')}
            hint={t('memberSearch.hint')}
            maxLength={60}
            value={draft.q}
            onChange={set('q')}
          />
        </div>
        <SelectField label={t('families.area')} value={draft.area_id} onChange={set('area_id')}>
          <option value="">{t('common.all')}</option>
          {(areas.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label={t('families.memberStatus')}
          value={draft.status}
          onChange={set('status')}
        >
          <option value="">{t('common.all')}</option>
          {(['active', 'deceased', 'migrated'] as const).map((s) => (
            <option key={s} value={s}>
              {t(`families.memberStatuses.${s}`)}
            </option>
          ))}
        </SelectField>
        <SelectField label={t('families.gender')} value={draft.gender} onChange={set('gender')}>
          <option value="">{t('common.all')}</option>
          <option value="male">{t('families.genders.male')}</option>
          <option value="female">{t('families.genders.female')}</option>
        </SelectField>
        <TextField
          label={t('memberSearch.ageMin')}
          type="number"
          min={0}
          max={130}
          value={draft.age_min}
          onChange={set('age_min')}
        />
        <TextField
          label={t('memberSearch.ageMax')}
          type="number"
          min={0}
          max={130}
          value={draft.age_max}
          onChange={set('age_max')}
        />
        <SelectField
          label={t('masters.education.levels')}
          value={draft.education_level_id}
          onChange={set('education_level_id')}
        >
          <option value="">{t('common.all')}</option>
          {(levels.data ?? []).map((l) => (
            <option key={l.id} value={l.id}>
              {l.name}
            </option>
          ))}
        </SelectField>
        <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-4">
          <Button type="submit">{t('actions.search')}</Button>
          <Button
            variant="secondary"
            onClick={() => {
              setDraft(EMPTY);
              setApplied(EMPTY);
            }}
          >
            {t('memberSearch.clear')}
          </Button>
        </div>
      </form>

      {!active ? (
        <EmptyState title={t('memberSearch.startTitle')} description={t('memberSearch.start')} />
      ) : list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState
          message={list.error.message}
          requestId={(list.error as { requestId?: string }).requestId}
          onRetry={() => void list.refetch()}
        />
      ) : list.data.total === 0 ? (
        <EmptyState description={t('memberSearch.none')} />
      ) : (
        <>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">{t('memberSearch.title')}</caption>
              <thead className="hidden bg-slate-100 text-slate-700 md:table-header-group">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('families.memberName')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('families.familyNo')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('families.area')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('families.mobile')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('common.status')}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {list.data.items.map((m) => (
                  <tr key={m.id} className="block p-4 md:table-row md:p-0">
                    <td className="block md:table-cell md:px-4 md:py-3">
                      <span className="font-medium">{m.name}</span>
                      <span className="block text-slate-600">
                        {[
                          t(`families.relations.${m.relation}`),
                          t(`families.genders.${m.gender}`),
                          m.age !== null ? t('families.ageYears', { age: m.age }) : null,
                          m.education || null,
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </span>
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      <Link
                        to="/families/$familyId"
                        params={{ familyId: m.family_id }}
                        className="text-brand-800 underline-offset-2 hover:underline"
                      >
                        {m.family_no}
                      </Link>
                      <span className="block text-slate-600">{m.house_name}</span>
                    </td>
                    <td className="block md:table-cell md:px-4 md:py-3">{m.area}</td>
                    <td className="block md:table-cell md:px-4 md:py-3">{m.phone || '—'}</td>
                    <td className="block md:table-cell md:px-4 md:py-3">
                      {t(`families.memberStatuses.${m.status}`)}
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
