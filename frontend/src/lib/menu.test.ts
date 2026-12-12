import { describe, expect, it } from 'vitest';

import { trailFor } from './menu';

describe('trailFor', () => {
  it('finds nested items', () => {
    expect(trailFor('/accounts/income').map((i) => i.id)).toEqual(['accounts', 'income']);
  });
  it('matches detail pages by prefix', () => {
    expect(trailFor('/accounts/income/abc').map((i) => i.id)).toEqual(['accounts', 'income']);
  });
  it('returns empty for unknown paths', () => {
    expect(trailFor('/nope')).toEqual([]);
  });
});
