import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError, apiRequest } from './api';

function mockFetch(status: number, body: unknown) {
  const fn = vi
    .fn()
    .mockResolvedValue(new Response(body === undefined ? null : JSON.stringify(body), { status }));
  vi.stubGlobal('fetch', fn);
  return fn;
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = 'mm_csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
});

describe('apiRequest', () => {
  it('sends CSRF token and an idempotency key on POST', async () => {
    document.cookie = 'mm_csrftoken=tok123';
    const fetchMock = mockFetch(201, { id: 1 });
    await apiRequest('/things', { method: 'POST', body: { a: 1 } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/things');
    expect(init.headers['X-CSRFToken']).toBe('tok123');
    expect(init.headers['Idempotency-Key']).toMatch(/^[0-9a-f-]{36}$/);
    expect(init.credentials).toBe('same-origin');
  });

  it('reuses a given idempotency key for retries', async () => {
    const fetchMock = mockFetch(201, {});
    await apiRequest('/x', { method: 'POST', body: {}, idempotencyKey: 'retry-key-1' });
    expect(fetchMock.mock.calls[0][1].headers['Idempotency-Key']).toBe('retry-key-1');
  });

  it('does not send CSRF or idempotency headers on GET', async () => {
    document.cookie = 'mm_csrftoken=tok123';
    const fetchMock = mockFetch(200, {});
    await apiRequest('/x');
    const headers = fetchMock.mock.calls[0][1].headers;
    expect(headers['X-CSRFToken']).toBeUndefined();
    expect(headers['Idempotency-Key']).toBeUndefined();
  });

  it('turns the standard error body into ApiError', async () => {
    mockFetch(422, {
      error: {
        code: 'validation_error',
        message: 'Fix it',
        fields: { amount: ['>0'] },
        request_id: 'r1',
      },
    });
    const err = await apiRequest('/x').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(422);
    expect((err as ApiError).fields).toEqual({ amount: ['>0'] });
    expect((err as ApiError).requestId).toBe('r1');
  });

  it('handles non-JSON server errors without crashing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('<html>502</html>', { status: 502 })),
    );
    const err = (await apiRequest('/x').catch((e: unknown) => e)) as ApiError;
    expect(err.status).toBe(502);
    expect(err.message).toMatch(/went wrong/);
  });

  it('reports network failures as status 0', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    const err = (await apiRequest('/x').catch((e: unknown) => e)) as ApiError;
    expect(err.isNetwork).toBe(true);
    expect(err.code).toBe('network_error');
  });

  it('times out slow requests', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('aborted', 'AbortError')),
            );
          }),
      ),
    );
    const err = (await apiRequest('/x', { timeoutMs: 10 }).catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe('timeout');
  });

  it('returns undefined for 204', async () => {
    mockFetch(204, undefined);
    await expect(apiRequest('/x', { method: 'DELETE' })).resolves.toBeUndefined();
  });
});
