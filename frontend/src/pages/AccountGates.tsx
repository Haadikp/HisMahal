import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { MfaSetup } from '../components/account/MfaSetup';
import { Button } from '../components/ui/Button';
import { FormError, TextField } from '../components/ui/Field';
import { ME_KEY } from '../lib/auth';
import { useApiMutation } from '../lib/useApiMutation';
import { NewPasswordFields } from './AuthPages';

/** Password change form; also used on the Profile page. */
export function ChangePasswordForm({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [tried, setTried] = useState(false);
  const save = useApiMutation<{ current_password: string; new_password: string }, void>(
    'POST',
    '/me/password',
  );
  return (
    <form
      noValidate
      className="flex max-w-md flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        setTried(true);
        if (save.isPending || password !== confirm) return;
        save.mutate(
          { current_password: current, new_password: password },
          {
            onSuccess: () => {
              setCurrent('');
              setPassword('');
              setConfirm('');
              setTried(false);
              onDone();
            },
          },
        );
      }}
    >
      <FormError message={save.formError} />
      <TextField
        label={t('auth.currentPassword')}
        type="password"
        autoComplete="current-password"
        required
        maxLength={128}
        value={current}
        error={save.fieldErrors.current_password}
        onChange={(e) => setCurrent(e.target.value)}
      />
      <NewPasswordFields
        value={password}
        confirm={confirm}
        onChange={setPassword}
        onConfirm={setConfirm}
        error={save.fieldErrors.new_password}
        mismatch={tried && password !== confirm}
      />
      <div>
        <Button type="submit" loading={save.isPending} loadingLabel={t('actions.saving')}>
          {t('auth.setPassword')}
        </Button>
      </div>
    </form>
  );
}

export function ForcePasswordChange() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  return (
    <section aria-labelledby="page-title" className="max-w-xl">
      <h1 id="page-title" className="mb-2 text-2xl font-semibold">
        {t('auth.forceTitle')}
      </h1>
      <p className="mb-4 text-sm text-slate-700">{t('auth.forceBody')}</p>
      <ChangePasswordForm onDone={() => void queryClient.invalidateQueries({ queryKey: ME_KEY })} />
    </section>
  );
}

export function MfaSetupGate({ onSignOut }: { onSignOut: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  return (
    <section aria-labelledby="page-title" className="max-w-xl">
      <h1 id="page-title" className="mb-2 text-2xl font-semibold">
        {t('mfa.setupTitle')}
      </h1>
      <p className="mb-4 text-sm text-slate-700">{t('mfa.setupRequired')}</p>
      <MfaSetup onFinished={() => void queryClient.invalidateQueries({ queryKey: ['me'] })} />
      <Button variant="ghost" className="mt-6" onClick={onSignOut}>
        {t('auth.signOut')}
      </Button>
    </section>
  );
}
