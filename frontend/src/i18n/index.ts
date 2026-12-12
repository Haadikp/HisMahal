import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import en from './locales/en.json';
import ml from './locales/ml.json';

export const LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'ml', label: 'മലയാളം' },
] as const;

const stored = typeof localStorage !== 'undefined' ? localStorage.getItem('mm.lang') : null;

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, ml: { translation: ml } },
  lng: stored === 'ml' ? 'ml' : 'en',
  fallbackLng: 'en',
  interpolation: { escapeValue: false }, // React already escapes output
});

i18n.on('languageChanged', (lng) => {
  document.documentElement.lang = lng;
  localStorage.setItem('mm.lang', lng);
});

export default i18n;
