/** Dates as DD-MM-YYYY and amounts in Indian grouping (₹1,23,456.00). */

export function formatDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-');
  return `${d}-${m}-${y}`;
}

export function formatMonth(iso: string, locale = 'en-IN'): string {
  const [y, m] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString(locale, {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });

export function formatRupees(value: number | string): string {
  return inr.format(typeof value === 'string' ? Number(value) : value);
}
