import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { SelectField, TextField } from '../../components/ui/Field';
import { apiRequest } from '../../lib/api';
import type { Gender, Marital, Member, NamedMaster, Page, Relation } from '../../lib/types';
import { BLOOD_GROUPS, RELATIONS } from '../../lib/types';

export function useAreas() {
  return useQuery({
    queryKey: ['masters', 'areas', 'options'],
    queryFn: () => apiRequest<Page<NamedMaster>>('/masters/areas?page_size=100&is_active=true'),
    select: (d) => d.items,
  });
}

export function useEducationLevels() {
  return useQuery({
    queryKey: ['masters', 'education', 'levels', 'options'],
    queryFn: () => apiRequest<NamedMaster[]>('/masters/education/levels?is_active=true'),
  });
}

/** Form state for a member; strings so inputs stay controlled. */
export interface MemberForm {
  name: string;
  relation: Relation;
  gender: Gender | '';
  dob: string;
  marital_status: Marital;
  phone: string;
  email: string;
  level_id: string;
  category_id: string;
  education_spec_id: string;
  occupation: string;
  blood_group: string;
}

export const EMPTY_MEMBER: MemberForm = {
  name: '',
  relation: 'spouse',
  gender: '',
  dob: '',
  marital_status: 'single',
  phone: '',
  email: '',
  level_id: '',
  category_id: '',
  education_spec_id: '',
  occupation: '',
  blood_group: '',
};

export function memberToForm(m: Member, contact: boolean): MemberForm {
  return {
    name: m.name,
    relation: m.relation,
    gender: m.gender,
    dob: m.dob ?? '',
    marital_status: m.marital_status,
    // Masked values are never sent back; an empty field means "keep".
    phone: contact ? m.phone.replace(/^\+91/, '') : '',
    email: contact ? m.email : '',
    level_id: m.education?.level_id ?? '',
    category_id: m.education?.category_id ?? '',
    education_spec_id: m.education?.spec_id ?? '',
    occupation: m.occupation,
    blood_group: m.blood_group,
  };
}

/** Body for the API. `withRelation` is false for the head (always "head"). */
export function memberBody(f: MemberForm, opts: { withRelation: boolean; contact: boolean }) {
  const body: Record<string, unknown> = {
    name: f.name,
    gender: f.gender || null,
    dob: f.dob || null,
    marital_status: f.marital_status,
    education_spec_id: f.education_spec_id || null,
    occupation: f.occupation,
    blood_group: f.blood_group,
  };
  if (opts.withRelation) body.relation = f.relation;
  if (opts.contact || f.phone.trim()) body.phone = f.phone;
  if (opts.contact || f.email.trim()) body.email = f.email;
  return body;
}

function EducationPicker({
  form,
  setForm,
  error,
}: {
  form: MemberForm;
  setForm: (f: MemberForm) => void;
  error?: string[];
}) {
  const { t } = useTranslation();
  const levels = useEducationLevels();
  const cats = useQuery({
    queryKey: ['masters', 'education', 'categories', form.level_id, 'options'],
    queryFn: () =>
      apiRequest<NamedMaster[]>(
        `/masters/education/levels/${form.level_id}/categories?is_active=true`,
      ),
    enabled: Boolean(form.level_id),
  });
  const specs = useQuery({
    queryKey: ['masters', 'education', 'specs', form.category_id, 'options'],
    queryFn: () =>
      apiRequest<NamedMaster[]>(
        `/masters/education/categories/${form.category_id}/specs?is_active=true`,
      ),
    enabled: Boolean(form.category_id),
  });
  return (
    <fieldset className="grid gap-3 sm:grid-cols-3">
      <legend className="mb-1 text-sm font-medium text-slate-800">{t('families.education')}</legend>
      <SelectField
        label={t('masters.education.levels')}
        value={form.level_id}
        onChange={(e) =>
          setForm({ ...form, level_id: e.target.value, category_id: '', education_spec_id: '' })
        }
      >
        <option value="">{t('families.none')}</option>
        {(levels.data ?? []).map((l) => (
          <option key={l.id} value={l.id}>
            {l.name}
          </option>
        ))}
      </SelectField>
      <SelectField
        label={t('families.course')}
        value={form.category_id}
        disabled={!form.level_id}
        onChange={(e) => setForm({ ...form, category_id: e.target.value, education_spec_id: '' })}
      >
        <option value="">{t('families.none')}</option>
        {(cats.data ?? []).map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </SelectField>
      <SelectField
        label={t('families.subject')}
        value={form.education_spec_id}
        disabled={!form.category_id}
        error={error}
        onChange={(e) => setForm({ ...form, education_spec_id: e.target.value })}
      >
        <option value="">{t('families.none')}</option>
        {(specs.data ?? []).map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </SelectField>
    </fieldset>
  );
}

/** The member fields, shared by Add family (head), Add member and Edit member. */
export function MemberFields({
  form,
  setForm,
  errors,
  prefix = '',
  showRelation,
  maskedPhone,
  maskedEmail,
}: {
  form: MemberForm;
  setForm: (f: MemberForm) => void;
  errors: Record<string, string[]>;
  prefix?: string;
  showRelation: boolean;
  maskedPhone?: string;
  maskedEmail?: string;
}) {
  const { t } = useTranslation();
  const err = (k: string) => errors[`${prefix}${k}`];
  const [today] = useState(() => new Date().toISOString().slice(0, 10));
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <TextField
          label={t('families.memberName')}
          required
          maxLength={120}
          value={form.name}
          error={err('name')}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </div>
      {showRelation && (
        <SelectField
          label={t('families.relation')}
          required
          value={form.relation}
          error={err('relation')}
          onChange={(e) => setForm({ ...form, relation: e.target.value as Relation })}
        >
          {RELATIONS.filter((r) => r !== 'head').map((r) => (
            <option key={r} value={r}>
              {t(`families.relations.${r}`)}
            </option>
          ))}
        </SelectField>
      )}
      <SelectField
        label={t('families.gender')}
        required
        value={form.gender}
        error={err('gender')}
        onChange={(e) => setForm({ ...form, gender: e.target.value as Gender })}
      >
        <option value="">{t('masters.banks.choose')}</option>
        <option value="male">{t('families.genders.male')}</option>
        <option value="female">{t('families.genders.female')}</option>
      </SelectField>
      <TextField
        label={t('families.dob')}
        type="date"
        min="1900-01-01"
        max={today}
        value={form.dob}
        error={err('dob')}
        onChange={(e) => setForm({ ...form, dob: e.target.value })}
      />
      <SelectField
        label={t('families.marital')}
        value={form.marital_status}
        error={err('marital_status')}
        onChange={(e) => setForm({ ...form, marital_status: e.target.value as Marital })}
      >
        {(['single', 'married', 'widowed', 'divorced'] as const).map((m) => (
          <option key={m} value={m}>
            {t(`families.maritals.${m}`)}
          </option>
        ))}
      </SelectField>
      <TextField
        label={t('families.mobile')}
        inputMode="tel"
        autoComplete="off"
        maxLength={16}
        hint={
          maskedPhone ? t('families.keepContact', { value: maskedPhone }) : t('families.mobileHint')
        }
        value={form.phone}
        error={err('phone')}
        onChange={(e) => setForm({ ...form, phone: e.target.value })}
      />
      <TextField
        label={t('families.email')}
        type="email"
        autoComplete="off"
        maxLength={254}
        hint={maskedEmail ? t('families.keepContact', { value: maskedEmail }) : undefined}
        value={form.email}
        error={err('email')}
        onChange={(e) => setForm({ ...form, email: e.target.value })}
      />
      <TextField
        label={t('families.occupation')}
        maxLength={120}
        value={form.occupation}
        error={err('occupation')}
        onChange={(e) => setForm({ ...form, occupation: e.target.value })}
      />
      <SelectField
        label={t('families.bloodGroup')}
        value={form.blood_group}
        error={err('blood_group')}
        onChange={(e) => setForm({ ...form, blood_group: e.target.value })}
      >
        <option value="">{t('families.notKnown')}</option>
        {BLOOD_GROUPS.map((b) => (
          <option key={b} value={b}>
            {b}
          </option>
        ))}
      </SelectField>
      <div className="sm:col-span-2">
        <EducationPicker form={form} setForm={setForm} error={err('education_spec_id')} />
      </div>
    </div>
  );
}

export function statusLabel(t: (k: string) => string, status: string, deleted: boolean) {
  return deleted ? t('common.deleted') : t(`families.statuses.${status}`);
}
