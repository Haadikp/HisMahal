import { QueryClientProvider } from '@tanstack/react-query';
import { createMemoryHistory, RouterProvider } from '@tanstack/react-router';
import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';

import { ToastProvider } from '../components/ui/Toast';
import type { MenuNode } from '../lib/menu';
import { createQueryClient } from '../lib/queryClient';
import type { Me } from '../lib/types';
import { buildRouter } from '../router';
import { FULL_MENU, SUPER_ME } from './fixtures';

export type Handler = (url: string, init: RequestInit) => { status: number; body?: unknown };

export const UNAUTHENTICATED = {
  status: 401,
  body: {
    error: { code: 'not_authenticated', message: 'Please sign in.', fields: {}, request_id: 'r' },
  },
};

/**
 * Routes fetch calls to a handler and records them. /me and /me/menu answer with a signed-in
 * Super Admin unless `me` is given (null = signed out).
 */
export function mockApi(
  handler: Handler = () => ({ status: 200, body: {} }),
  options: { me?: Me | null; menu?: MenuNode[] } = {},
) {
  const calls: { url: string; method: string; body: unknown; headers: Record<string, string> }[] =
    [];
  const me = options.me === undefined ? SUPER_ME : options.me;
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET';
    calls.push({
      url,
      method,
      body: init.body ? JSON.parse(init.body as string) : undefined,
      headers: (init.headers ?? {}) as Record<string, string>,
    });
    let result: { status: number; body?: unknown };
    if (method === 'GET' && url === '/api/v1/me') {
      result = me ? { status: 200, body: me } : UNAUTHENTICATED;
    } else if (method === 'GET' && url === '/api/v1/me/menu') {
      result = { status: 200, body: options.menu ?? FULL_MENU };
    } else if (method === 'GET' && url === '/api/v1/csrf') {
      result = { status: 200, body: { csrf_token: 't' } };
    } else {
      result = handler(url, { ...init, method });
    }
    return new Response(result.body === undefined ? null : JSON.stringify(result.body), {
      status: result.status,
    });
  });
  vi.stubGlobal('fetch', fetchMock);
  return calls;
}

export async function renderApp(path: string, { waitForMain = true } = {}) {
  const queryClient = createQueryClient({ retry: false });
  const router = buildRouter(createMemoryHistory({ initialEntries: [path] }));
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  if (waitForMain) await screen.findByRole('main');
  return { ...utils, router, queryClient };
}

export function page<T>(items: T[]) {
  return { items, page: 1, page_size: 25, total: items.length };
}
