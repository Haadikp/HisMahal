import { useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useRouterState } from '@tanstack/react-router';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { Button } from '../components/ui/Button';
import { FormError, TextField } from '../components/ui/Field';
import { LANGUAGES } from '../i18n';
import { ApiError, apiRequest } from '../lib/api';
import { ensureCsrf, ME_KEY } from '../lib/auth';
import { safeNext } from '../lib/menu';
import type { LoginStep } from '../lib/types';

/** Centered card used by every signed-out page. */
export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  const { t, i18n } = useTranslation();
  return (
    <main
      id="main"
      tabIndex={-1}
      className="flex min-h-dvh items-center justify-center bg-slate-100 p-4"
    >
      <div className="w-full max-w-sm rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-6 flex items-center justify-between gap-2">
          <p className="text-lg font-semibold text-brand-800">{t('app.name')}</p>
          <label className="sr-only" htmlFor="auth-lang">
            {t('shell.language')}
          </label>
          <select
            id="auth-lang"
            className="min-h-10 rounded-md border border-slate-300 bg-white px-2 text-sm"
            value={i18n.language}
            onChange={(e) => void i18n.changeLanguage(e.target.value)}
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.label}
              </option>
            ))}
          </select>
        </div>
        <h1 className="mb-4 text-xl font-semibold">{title}</h1>
        {children}
        <p className="mt-6 flex gap-4 border-t pt-4 text-sm">
          <Link to="/privacy" className="text-brand-700 underline">
            {t('legal.privacy')}
          </Link>
          <Link to="/terms" className="text-brand-700 underline">
            {t('legal.terms')}
          </Link>
        </p>
      </div>
    </main>
  );
}

function useCsrfOnMount() {
  useEffect(() => {
    void ensureCsrf().catch(() => undefined);
  }, []);
}

function errorText(err: unknown): string | undefined {
  return err instanceof ApiError ? err.message : err ? String(err) : undefined;
}

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const search = useRouterState({ select: (s) => s.location.search as Record<string, unknown> });
  const next = safeNext(search.next);
  const [step, setStep] = useState<'password' | 'code'>('password');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  useCsrfOnMount();

  const finish = async (result: LoginStep) => {
    if (result === 'mfa_required') {
      setStep('code');
      setPassword('');
      return;
    }
    await queryClient.invalidateQueries({ queryKey: ME_KEY });
    // The app shell shows the password-change or two-step setup screen when needed.
    await navigate({ to: result === 'ok' ? next : '/' });
  };

  const submit = async () => {
    setBusy(true);
    setError(undefined);
    try {
      const body =
        step === 'password'
          ? await apiRequest<{ next: LoginStep }>('/auth/login', {
              method: 'POST',
              body: { username, password },
            })
          : await apiRequest<{ next: LoginStep }>('/auth/mfa', {
              method: 'POST',
              body: { code },
            });
      await finish(body.next);
    } catch (err) {
      setError(errorText(err));
      if (err instanceof ApiError && ['mfa_expired', 'mfa_too_many'].includes(err.code)) {
        setStep('password');
        setCode('');
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title={step === 'password' ? t('auth.title') : t('auth.mfaTitle')}>
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy) void submit();
        }}
      >
        <FormError message={error} />
        {step === 'password' ? (
          <>
            <TextField
              label={t('auth.username')}
              autoComplete="username"
              required
              maxLength={254}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <TextField
              label={t('auth.password')}
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </>
        ) : (
          <>
            <p className="text-sm text-slate-700">{t('auth.mfaHint')}</p>
            <TextField
              label={t('auth.code')}
              autoComplete="one-time-code"
              inputMode="text"
              required
              maxLength={20}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </>
        )}
        <Button type="submit" loading={busy} loadingLabel={t('auth.signingIn')}>
          {step === 'password' ? t('auth.submit') : t('auth.verify')}
        </Button>
        {step === 'password' ? (
          <Link to="/forgot-password" className="text-sm text-brand-700 underline">
            {t('auth.forgot')}
          </Link>
        ) : (
          <button
            type="button"
            className="text-left text-sm text-brand-700 underline"
            onClick={() => {
              setStep('password');
              setCode('');
              setError(undefined);
            }}
          >
            {t('auth.back')}
          </button>
        )}
      </form>
    </AuthLayout>
  );
}

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string>();
  const [error, setError] = useState<string>();
  const [fieldErrors, setFieldErrors] = useState<Record<string, string[]>>({});
  useCsrfOnMount();

  return (
    <AuthLayout title={t('auth.forgotTitle')}>
      {done ? (
        <div className="flex flex-col gap-4">
          <p role="status" className="rounded-md bg-green-50 p-3 text-sm text-green-900">
            {done}
          </p>
          <Link to="/login" className="text-sm text-brand-700 underline">
            {t('auth.back')}
          </Link>
        </div>
      ) : (
        <form
          noValidate
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (busy) return;
            setBusy(true);
            setError(undefined);
            setFieldErrors({});
            apiRequest<{ message: string }>('/auth/password-reset', {
              method: 'POST',
              body: { email },
            })
              .then((r) => setDone(r.message))
              .catch((err: unknown) => {
                if (err instanceof ApiError && Object.keys(err.fields).length) {
                  setFieldErrors(err.fields);
                } else setError(errorText(err));
              })
              .finally(() => setBusy(false));
          }}
        >
          <p className="text-sm text-slate-700">{t('auth.forgotHint')}</p>
          <FormError message={error} />
          <TextField
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            required
            maxLength={254}
            value={email}
            error={fieldErrors.email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Button type="submit" loading={busy} loadingLabel={t('actions.saving')}>
            {t('auth.sendLink')}
          </Button>
          <Link to="/login" className="text-sm text-brand-700 underline">
            {t('auth.back')}
          </Link>
        </form>
      )}
    </AuthLayout>
  );
}

/** Two password boxes with a match check; used by reset, forced change and profile. */
export function NewPasswordFields({
  value,
  confirm,
  onChange,
  onConfirm,
  error,
  mismatch,
}: {
  value: string;
  confirm: string;
  onChange: (v: string) => void;
  onConfirm: (v: string) => void;
  error?: string[];
  mismatch: boolean;
}) {
  const { t } = useTranslation();
  return (
    <>
      <TextField
        label={t('auth.newPassword')}
        type="password"
        autoComplete="new-password"
        required
        minLength={12}
        maxLength={128}
        hint={t('auth.passwordHint')}
        value={value}
        error={error}
        onChange={(e) => onChange(e.target.value)}
      />
      <TextField
        label={t('auth.confirmPassword')}
        type="password"
        autoComplete="new-password"
        required
        maxLength={128}
        value={confirm}
        error={mismatch ? [t('auth.mismatch')] : undefined}
        onChange={(e) => onConfirm(e.target.value)}
      />
    </>
  );
}

function readResetHash(): { uid: string; token: string } | null {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  const uid = params.get('uid');
  const token = params.get('token');
  return uid && token ? { uid, token } : null;
}

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const [link] = useState(readResetHash);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string>();
  const [error, setError] = useState<string>();
  const [fieldErrors, setFieldErrors] = useState<Record<string, string[]>>({});
  const [tried, setTried] = useState(false);
  useCsrfOnMount();

  useEffect(() => {
    // Remove the token from the address bar and history once it has been read.
    if (window.location.hash) {
      window.history.replaceState(null, '', window.location.pathname);
    }
  }, []);

  const mismatch = tried && password !== confirm;

  return (
    <AuthLayout title={t('auth.resetTitle')}>
      {!link ? (
        <div className="flex flex-col gap-4">
          <FormError message={t('auth.resetInvalid')} />
          <Link to="/forgot-password" className="text-sm text-brand-700 underline">
            {t('auth.forgot')}
          </Link>
        </div>
      ) : done ? (
        <div className="flex flex-col gap-4">
          <p role="status" className="rounded-md bg-green-50 p-3 text-sm text-green-900">
            {done}
          </p>
          <Link to="/login" className="text-sm text-brand-700 underline">
            {t('auth.back')}
          </Link>
        </div>
      ) : (
        <form
          noValidate
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            setTried(true);
            if (busy || password !== confirm) return;
            setBusy(true);
            setError(undefined);
            setFieldErrors({});
            apiRequest<{ message: string }>('/auth/password-reset/confirm', {
              method: 'POST',
              body: { uid: link.uid, token: link.token, new_password: password },
            })
              .then((r) => setDone(r.message))
              .catch((err: unknown) => {
                if (err instanceof ApiError && Object.keys(err.fields).length) {
                  setFieldErrors(err.fields);
                } else setError(errorText(err));
              })
              .finally(() => setBusy(false));
          }}
        >
          <FormError message={error} />
          <NewPasswordFields
            value={password}
            confirm={confirm}
            onChange={setPassword}
            onConfirm={setConfirm}
            error={fieldErrors.new_password}
            mismatch={mismatch}
          />
          <Button type="submit" loading={busy} loadingLabel={t('actions.saving')}>
            {t('auth.setPassword')}
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
