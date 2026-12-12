import { describe, expect, it } from 'vitest';

import { FULL_MENU } from '../test/fixtures';
import { labelOf, safeNext, trailFor } from './menu';

describe('trailFor', () => {
  it('finds nested items', () => {
    expect(trailFor('/accounts/income', FULL_MENU).map((i) => i.code)).toEqual([
      'accounts',
      'income',
    ]);
  });
  it('matches detail pages by prefix', () => {
    expect(trailFor('/accounts/income/abc', FULL_MENU).map((i) => i.code)).toEqual([
      'accounts',
      'income',
    ]);
  });
  it('returns empty for unknown paths', () => {
    expect(trailFor('/nope', FULL_MENU)).toEqual([]);
  });
});

describe('labelOf', () => {
  it('uses Malayalam when present, English otherwise', () => {
    expect(labelOf({ label_en: 'Area', label_ml: 'പ്രദേശം' }, 'ml')).toBe('പ്രദേശം');
    expect(labelOf({ label_en: 'Area', label_ml: '' }, 'ml')).toBe('Area');
    expect(labelOf({ label_en: 'Area', label_ml: 'പ്രദേശം' }, 'en')).toBe('Area');
  });
});

describe('safeNext', () => {
  it('only allows same-site paths', () => {
    expect(safeNext('/accounts/income')).toBe('/accounts/income');
    expect(safeNext('//evil.example')).toBe('/');
    expect(safeNext('https://evil.example')).toBe('/');
    expect(safeNext('/login')).toBe('/');
    expect(safeNext(undefined)).toBe('/');
  });
});
