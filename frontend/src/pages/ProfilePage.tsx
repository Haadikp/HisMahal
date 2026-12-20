import * as Tabs from '@radix-ui/react-tabs';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { MfaSetup, RecoveryCodes } from '../components/account/MfaSetup';
import { ErrorState, LoadingState } from '../components/states/States';
import { Button } from '../components/ui/Button';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { FormError, SelectField, TextField } from '../components/ui/Field';
import { FormDialog } from '../components/ui/FormDialog';
import { useToast } from '../components/ui/Toast';
import { LANGUAGES } from '../i18n';
import { ApiError, apiRequest } from '../lib/api';
import { ME_KEY, useMe } from '../lib/auth';
import { formatDateTime } from '../lib/format';
import type { Me, UserSessionRow } from '../lib/types';
import { useApiMutation } from '../lib/useApiMutation';
import { ChangePasswordForm } from './AccountGates';

const tabClass =
  'min-h-10 rounded-t-md px-4 text-sm text-slate-700 data-[state=active]:border-b-2 data-[state=active]:border-brand-700 data-[state=active]:font-semibold data-[state=active]:text-brand-800';

function DetailsForm({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const notify = useToast();
  const [form, setForm] = useState({
    full_name: me.full_name,
    phone: me.phone,
    language: me.language,
  });
  const save = useApiMutation<typeof form & { version: number }, Me>('PATCH', '/me', [ME_KEY]);
  return (
    <form
      noValidate
      className="grid max-w-3xl gap-4 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(
          { ...form, version: me.version },
          {
            onSuccess: (updated) => {
              void i18n.changeLanguage(updated.language);
              notify(t('profile.saved'));
            },
          },
        );
      }}
    >
      <div className="sm:col-span-2">
        <FormError message={save.formError} />
      </div>
      <TextField label={t('profile.username')} value={me.username} readOnly disabled />
      <TextField label={t('users.email')} value={me.email} readOnly disabled />
      <TextField
        label={t('profile.role')}
        value={me.role?.name ?? t('profile.noRole')}
        readOnly
        disabled
      />
      <TextField
        label={t('profile.fullName')}
        required
        maxLength={120}
        value={form.full_name}
        error={save.fieldErrors.full_name}
        onChange={(e) => setForm({ ...form, full_name: e.target.value })}
      />
      <TextField
        label={t('profile.phone')}
        type="tel"
        inputMode="tel"
        maxLength={16}
        value={form.phone}
        error={save.fieldErrors.phone}
        onChange={(e) => setForm({ ...form, phone: e.target.value })}
      />
      <SelectField
        label={t('profile.language')}
        value={form.language}
        onChange={(e) => setForm({ ...form, language: e.target.value as Me['language'] })}
      >
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </SelectField>
      <div className="sm:col-span-2">
        <Button type="submit" loading={save.isPending} loadingLabel={t('actions.saving')}>
          {t('actions.save')}
        </Button>
      </div>
    </form>
  );
}

function PasswordPrompt({
  open,
  title,
  submitLabel,
  path,
  onOpenChange,
  onDone,
}: {
  open: boolean;
  title: string;
  submitLabel: string;
  path: string;
  onOpenChange: (o: boolean) => void;
  onDone: (result: { recovery_codes?: string[] } | undefined) => void;
}) {
  const { t } = useTranslation();
  const [password, setPassword] = useState('');
  const run = useApiMutation<{ password: string }, { recovery_codes?: string[] } | undefined>(
    'POST',
    path,
    [ME_KEY],
  );
  return (
    <FormDialog
      open={open}
      onOpenChange={(o) => {
        if (!o) {
          setPassword('');
          run.reset();
        }
        onOpenChange(o);
      }}
      title={title}
      submitLabel={submitLabel}
      busy={run.isPending}
      onSubmit={() =>
        run.mutate(
          { password },
          {
            onSuccess: (r) => {
              setPassword('');
              onDone(r);
            },
          },
        )
      }
    >
      <FormError message={run.formError} />
      <TextField
        label={t('mfa.passwordToConfirm')}
        type="password"
        autoComplete="current-password"
        required
        maxLength={128}
        value={password}
        error={run.fieldErrors.password}
        onChange={(e) => setPassword(e.target.value)}
      />
    </FormDialog>
  );
}

function MfaTab({ me }: { me: Me }) {
  const { t } = useTranslation();
  const notify = useToast();
  const queryClient = useQueryClient();
  const [setupOpen, setSetupOpen] = useState(false);
  const [prompt, setPrompt] = useState<'codes' | 'off' | null>(null);
  const [codes, setCodes] = useState<string[]>();

  if (codes) return <RecoveryCodes codes={codes} onDone={() => setCodes(undefined)} />;
  if (!me.mfa_enabled) {
    return (
      <div className="max-w-xl">
        <p className="mb-4 text-sm">{t('mfa.disabled')}</p>
        {setupOpen ? (
          <MfaSetup
            onFinished={() => {
              setSetupOpen(false);
              void queryClient.invalidateQueries({ queryKey: ME_KEY });
            }}
          />
        ) : (
          <Button onClick={() => setSetupOpen(true)}>{t('mfa.setupTitle')}</Button>
        )}
      </div>
    );
  }
  return (
    <div className="flex max-w-xl flex-col gap-4">
      <p className="text-sm">{t('mfa.enabled')}</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => setPrompt('codes')}>
          {t('mfa.newCodes')}
        </Button>
        {!me.mfa_required && (
          <Button variant="ghost" className="text-red-700" onClick={() => setPrompt('off')}>
            {t('mfa.turnOff')}
          </Button>
        )}
      </div>
      {me.mfa_required && <p className="text-sm text-slate-600">{t('mfa.required')}</p>}
      <PasswordPrompt
        open={prompt !== null}
        title={prompt === 'off' ? t('mfa.turnOff') : t('mfa.newCodes')}
        submitLabel={t('actions.confirm')}
        path={prompt === 'off' ? '/me/mfa/disable' : '/me/mfa/recovery-codes'}
        onOpenChange={(o) => !o && setPrompt(null)}
        onDone={(r) => {
          setPrompt(null);
          if (r?.recovery_codes) setCodes(r.recovery_codes);
          else notify(t('mfa.disabled'));
        }}
      />
    </div>
  );
}

function SessionsTab() {
  const { t } = useTranslation();
  const notify = useToast();
  const query = useQuery({
    queryKey: ['me', 'sessions'],
    queryFn: () => apiRequest<UserSessionRow[]>('/me/sessions'),
  });
  const [confirmAll, setConfirmAll] = useState(false);
  const others = useApiMutation<void, { message: string }>('POST', '/me/sessions/revoke-others', [
    ['me', 'sessions'],
  ]);
  const one = useApiMutation<number, void>('DELETE', (id) => `/me/sessions/${id}`, [
    ['me', 'sessions'],
  ]);

  if (query.isPending) return <LoadingState />;
  if (query.isError) {
    return (
      <ErrorState
        message={query.error.message}
        requestId={(query.error as ApiError).requestId}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const hasOthers = query.data.some((s) => !s.current);
  return (
    <div className="flex flex-col gap-4">
      <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {query.data.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="min-w-0">
              <p className="font-medium break-words">
                {s.user_agent || t('profile.device')}
                {s.current && (
                  <span className="ml-2 rounded bg-brand-100 px-2 py-0.5 text-xs text-brand-800">
                    {t('profile.thisDevice')}
                  </span>
                )}
              </p>
              <p className="text-sm text-slate-600">
                {t('profile.ip')}: {s.ip ?? '—'} · {t('profile.started')}:{' '}
                {formatDateTime(s.created_at)} · {t('profile.lastSeen')}:{' '}
                {formatDateTime(s.last_seen_at)}
              </p>
            </div>
            {!s.current && (
              <Button
                variant="secondary"
                aria-label={`${t('profile.signOut')} ${s.user_agent}`}
                loading={one.isPending && one.variables === s.id}
                onClick={() => one.mutate(s.id, { onSuccess: () => notify(t('common.saved')) })}
              >
                {t('profile.signOut')}
              </Button>
            )}
          </li>
        ))}
      </ul>
      {hasOthers ? (
        <div>
          <Button variant="danger" onClick={() => setConfirmAll(true)}>
            {t('profile.signOutOthers')}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-slate-600">{t('profile.noOthers')}</p>
      )}
      <ConfirmDialog
        open={confirmAll}
        onOpenChange={setConfirmAll}
        title={t('profile.signOutOthers')}
        description={others.formError ?? t('profile.signOutOthers')}
        confirmLabel={t('profile.signOut')}
        busy={others.isPending}
        onConfirm={() =>
          others.mutate(undefined, {
            onSuccess: (r) => {
              setConfirmAll(false);
              notify(r.message);
            },
          })
        }
      />
    </div>
  );
}

export function ProfilePage() {
  const { t } = useTranslation();
  const notify = useToast();
  const me = useMe();
  if (!me.data) return <LoadingState />;
  const tabs = [
    {
      id: 'details',
      label: t('profile.tabs.details'),
      body: <DetailsForm key={me.data.version} me={me.data} />,
    },
    {
      id: 'password',
      label: t('profile.tabs.password'),
      body: <ChangePasswordForm onDone={() => notify(t('profile.passwordChanged'))} />,
    },
    { id: 'mfa', label: t('profile.tabs.mfa'), body: <MfaTab me={me.data} /> },
    { id: 'sessions', label: t('profile.tabs.sessions'), body: <SessionsTab /> },
  ];
  return (
    <section aria-labelledby="page-title">
      <h1 id="page-title" className="mb-4 text-2xl font-semibold">
        {t('profile.title')}
      </h1>
      <Tabs.Root defaultValue="details">
        <Tabs.List
          aria-label={t('profile.title')}
          className="mb-4 flex flex-wrap gap-1 border-b border-slate-200"
        >
          {tabs.map((tab) => (
            <Tabs.Trigger key={tab.id} value={tab.id} className={tabClass}>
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
