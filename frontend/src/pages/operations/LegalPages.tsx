import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { apiRequest } from '../../lib/api';

interface PublicMahal {
  name: string;
  name_ml: string;
  address: string;
  pin_code: string;
  phone: string;
  email: string;
}

function useMahal() {
  return useQuery({
    queryKey: ['public', 'mahal'],
    queryFn: () => apiRequest<PublicMahal>('/public/mahal'),
    staleTime: 60 * 60 * 1000,
  });
}

function LegalLayout({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <main id="main" tabIndex={-1} className="min-h-dvh bg-slate-100 p-4">
      <article className="mx-auto max-w-3xl space-y-4 rounded-lg border bg-white p-6 leading-relaxed shadow-sm [&_h2]:mt-6 [&_h2]:text-lg [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc">
        <p className="text-sm">
          <Link to="/login" className="font-medium text-brand-700 underline">
            {t('legal.back')}
          </Link>
        </p>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p role="note" className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm">
          {t('legal.draft')}
        </p>
        {children}
      </article>
    </main>
  );
}

function Contact() {
  const { t } = useTranslation();
  const mahal = useMahal();
  const m = mahal.data;
  if (!m) return null;
  return (
    <address className="not-italic">
      <strong>{m.name}</strong>
      {m.address && <span className="block whitespace-pre-line">{m.address}</span>}
      {m.pin_code && <span className="block">PIN {m.pin_code}</span>}
      {m.phone && (
        <span className="block">
          {t('legal.phone')}: {m.phone}
        </span>
      )}
      {m.email && (
        <span className="block">
          {t('legal.email')}: <a href={`mailto:${m.email}`}>{m.email}</a>
        </span>
      )}
    </address>
  );
}

/** FR-14.4 privacy and cookie notice. English text; legal review is needed before launch. */
export function PrivacyPage() {
  const mahal = useMahal();
  const name = mahal.data?.name || 'the mahal';
  return (
    <LegalLayout title="Privacy and cookie notice">
      <p>
        This notice explains how {name} uses personal data in Mahal Manager, its internal records
        system. Only people given an account by the mahal office can sign in. It is written with the
        Digital Personal Data Protection Act, 2023 in mind.
      </p>
      <h2>Who is responsible</h2>
      <p>{name} decides why and how the data is used. Contact the mahal office:</p>
      <Contact />
      <h2>What we keep</h2>
      <ul>
        <li>
          Families and members: names, house details, relation to the head of the family, gender,
          date of birth, marital status, education, phone, email and status (for example moved away
          or deceased).
        </li>
        <li>Consent records, including a guardian's consent for children under 18.</li>
        <li>Accounts: receipts and payments, with the name of the person who paid or was paid.</li>
        <li>
          Staff accounts: name, username, contact details, sign-in history, IP address and the
          device used.
        </li>
      </ul>
      <p>We do not collect Aadhaar numbers.</p>
      <h2>Why we use it</h2>
      <ul>
        <li>To keep the mahal's family register and contact members about mahal matters.</li>
        <li>To keep accounts of collections, donations and expenses, as the law requires.</li>
        <li>To keep the system secure and to show who changed what (audit log).</li>
      </ul>
      <h2>Who can see it</h2>
      <p>
        Office bearers and staff with an account, limited by their role and their sub-committee.
        Phone numbers and emails are hidden from roles that do not need them. The data is not sold
        or shared for advertising. It is shared with others only when the law requires it.
      </p>
      <h2>How long we keep it</h2>
      <ul>
        <li>
          Family and member records: while the family belongs to the mahal, then as decided by the
          committee or until erasure is asked for.
        </li>
        <li>Accounts and the audit log: kept permanently, as financial records.</li>
        <li>Sign-in sessions: 180 days. Notification records: 90 days.</li>
        <li>Backups: up to 12 months, encrypted.</li>
      </ul>
      <h2>Your rights</h2>
      <p>
        You can ask the mahal office to see the data held about you, to correct it, or to erase it,
        and you can withdraw consent. The office records every request and answers it. If you are
        not satisfied, you may complain to the Data Protection Board of India.
      </p>
      <h2>Security</h2>
      <p>
        Data is sent only over HTTPS. Bank account numbers and two-step login secrets are encrypted.
        Backups are encrypted. Every change is recorded in an audit log that cannot be edited.
      </p>
      <h2>Cookies</h2>
      <p>
        Mahal Manager uses only the cookies it needs to work: a session cookie that keeps you signed
        in and a security cookie that protects forms (CSRF). There are no advertising or tracking
        cookies and no third-party analytics, so no cookie choice is needed.
      </p>
    </LegalLayout>
  );
}

/** FR-14.4 terms of use for staff accounts. */
export function TermsPage() {
  const mahal = useMahal();
  const name = mahal.data?.name || 'the mahal';
  return (
    <LegalLayout title="Terms of use">
      <p>
        Mahal Manager is the internal records system of {name}. These terms apply to everyone given
        an account.
      </p>
      <h2>Your account</h2>
      <ul>
        <li>Your account is for you only. Do not share your password or two-step login codes.</li>
        <li>Tell the mahal office at once if you think someone else has used your account.</li>
        <li>The office may change or close your account when your role ends.</li>
      </ul>
      <h2>Using the records</h2>
      <ul>
        <li>Use members' personal data only for mahal work, and only what your work needs.</li>
        <li>Do not copy, download or share records except as the mahal office allows.</li>
        <li>
          Enter accounts truthfully. Corrections are made by cancelling or editing an entry; the
          history is kept.
        </li>
      </ul>
      <h2>Monitoring</h2>
      <p>
        Sign-ins and changes are recorded in the audit log with the time, user and IP address, so
        that mistakes and misuse can be traced.
      </p>
      <h2>Availability</h2>
      <p>
        The office aims to keep the system available and backed up every night, but cannot promise
        it will never be interrupted.
      </p>
      <h2>Contact</h2>
      <Contact />
    </LegalLayout>
  );
}
