import { describe, expect, it } from 'vitest';

import { formatDate, formatMonth, formatRupees } from './format';

describe('format', () => {
  it('formats dates as DD-MM-YYYY', () => expect(formatDate('2026-04-01')).toBe('01-04-2026'));
  it('formats months', () => expect(formatMonth('2026-05-01')).toBe('May 2026'));
  it('uses Indian digit grouping', () => expect(formatRupees(123456)).toBe('₹1,23,456.00'));
});
