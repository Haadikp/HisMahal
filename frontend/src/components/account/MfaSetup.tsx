import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { apiRequest, ApiError } from '../../lib/api';
import type { MfaSetup as MfaSetupData } from '../../lib/types';
import { Button } from '../ui/Button';
import { FormError, TextField } from '../ui/Field';

export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold">{t('mfa.codesTitle')}</h2>
      <p className="text-sm text-slate-700">{t('mfa.codesBody')}</p>
      <ul
        aria-label={t('mfa.codesTitle')}
        className="grid grid-cols-2 gap-2 rounded-md bg-slate-100 p-3 font-mono text-sm"
      >
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <div>
        <Button onClick={onDone}>{t('mfa.codesSaved')}</Button>
      </div>
    </div>
  );
}

/** Walks the user through adding an authenticator app, then shows the recovery codes once. */
export function MfaSetup({ onFinished }: { onFinished: () => void }) {
  const { t } = useTranslation();
  const [setup, setSetup] = useState<MfaSetupData>();
  const [code, setCode] = useState('');
  const [codes, setCodes] = useState<string[]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [fieldError, setFieldError] = useState<string[]>();

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(undefined);
    setFieldError(undefined);
    try {
      await fn();
    } catch (err) {
      if (err instanceof ApiError && err.fields.code) setFieldError(err.fields.code);
      else setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  if (codes) return <RecoveryCodes codes={codes} onDone={onFinished} />;

  if (!setup) {
    return (
      <div className="flex flex-col gap-3">
        <FormError message={error} />
        <p className="text-sm text-slate-700">{t('mfa.step1')}</p>
        <div>
          <Button
            loading={busy}
            loadingLabel={t('states.loading')}
            onClick={() =>
              void run(async () =>
                setSetup(await apiRequest<MfaSetupData>('/me/mfa/setup', { method: 'POST' })),
              )
            }
          >
            {t('mfa.start')}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <form
      noValidate
      className="flex max-w-md flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (busy) return;
        void run(async () => {
          const r = await apiRequest<{ recovery_codes: string[] }>('/me/mfa/confirm', {
            method: 'POST',
            body: { code },
          });
          setCodes(r.recovery_codes);
        });
      }}
    >
      <FormError message={error} />
      <p className="text-sm text-slate-700">{t('mfa.step1')}</p>
      <p className="text-sm text-slate-700">{t('mfa.step2')}</p>
      <img src={setup.qr_svg} alt={t('mfa.qrAlt')} className="size-48 self-start" />
      <p className="text-sm">
        {t('mfa.secretKey')}:{' '}
        <code className="rounded bg-slate-100 px-1 break-all select-all">{setup.secret}</code>
      </p>
      <p className="text-sm text-slate-700">{t('mfa.step3')}</p>
      <TextField
        label={t('auth.code')}
        autoComplete="one-time-code"
        inputMode="numeric"
        required
        maxLength={6}
        value={code}
        error={fieldError}
        onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
      />
      <div>
        <Button type="submit" loading={busy} loadingLabel={t('actions.saving')}>
          {t('mfa.confirm')}
        </Button>
      </div>
    </form>
  );
}
