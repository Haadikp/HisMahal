/**
 * Thin fetch wrapper for /api/v1.
 * - sends the session cookie and the CSRF token on writes
 * - adds an Idempotency-Key to every POST so double clicks and retries create one record
 * - turns the standard error body into an ApiError
 * - times out after 30 s and reports offline/network failures clearly
 */

export const API_BASE = '/api/v1';
export const REQUEST_TIMEOUT_MS = 30_000;

export interface ApiErrorBody {
  code: string;
  message: string;
  fields: Record<string, string[]>;
  request_id: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string[]>;
  readonly requestId: string;

  constructor(status: number, body: Partial<ApiErrorBody>) {
    super(body.message ?? 'Something went wrong. Please try again.');
    this.name = 'ApiError';
    this.status = status;
    this.code = body.code ?? 'error';
    this.fields = body.fields ?? {};
    this.requestId = body.request_id ?? '';
  }

  get isNetwork(): boolean {
    return this.status === 0;
  }
}

export function readCookie(name: string): string | null {
  const match = document.cookie
    .split('; ')
    .find((part) => part.startsWith(`${encodeURIComponent(name)}=`));
  return match ? decodeURIComponent(match.split('=').slice(1).join('=')) : null;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  /** Reuse the same key when retrying a failed POST so the server can de-duplicate. */
  idempotencyKey?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET';
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') {
    const token = readCookie('mm_csrftoken');
    if (token) headers['X-CSRFToken'] = token;
  }
  if (method === 'POST') headers['Idempotency-Key'] = options.idempotencyKey ?? newIdempotencyKey();

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? REQUEST_TIMEOUT_MS);
  options.signal?.addEventListener('abort', () => controller.abort());

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: controller.signal,
    });
  } catch (err) {
    const offline = typeof navigator !== 'undefined' && navigator.onLine === false;
    const timedOut = err instanceof DOMException && err.name === 'AbortError';
    throw new ApiError(0, {
      code: offline ? 'offline' : timedOut ? 'timeout' : 'network_error',
      message: offline
        ? 'You are offline. Check your connection and try again.'
        : timedOut
          ? 'The server is taking too long to respond. Please try again.'
          : 'Could not reach the server. Please try again.',
    });
  } finally {
    clearTimeout(timer);
  }

  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data: unknown = undefined;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = undefined;
    }
  }
  if (!response.ok) {
    const body = (data as { error?: Partial<ApiErrorBody> } | undefined)?.error ?? {};
    throw new ApiError(response.status, body);
  }
  return data as T;
}

/** Upload one file as multipart/form-data (field "file"). */
export async function uploadFile<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append('file', file);
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Idempotency-Key': newIdempotencyKey(),
  };
  const token = readCookie('mm_csrftoken');
  if (token) headers['X-CSRFToken'] = token;
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      headers,
      credentials: 'same-origin',
      body: form,
    });
  } catch {
    throw new ApiError(0, {
      code: 'network_error',
      message: 'Could not reach the server. Please try again.',
    });
  }
  const text = await response.text();
  const data = text ? (JSON.parse(text) as unknown) : undefined;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      (data as { error?: Partial<ApiErrorBody> } | undefined)?.error ?? {},
    );
  }
  return data as T;
}
