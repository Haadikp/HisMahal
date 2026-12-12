import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryHistory, RouterProvider } from '@tanstack/react-router';
import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';

import { ToastProvider } from '../components/ui/Toast';
import { buildRouter } from '../router';

export type Handler = (url: string, init: RequestInit) => { status: number; body?: unknown };

/** Routes fetch calls to a handler and records them. */
export function mockApi(handler: Handler) {
  const calls: { url: string; method: string; body: unknown; headers: Record<string, string> }[] =
    [];
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET';
    calls.push({
      url,
      method,
      body: init.body ? JSON.parse(init.body as string) : undefined,
      headers: (init.headers ?? {}) as Record<string, string>,
    });
    const { status, body } = handler(url, { ...init, method });
    return new Response(body === undefined ? null : JSON.stringify(body), { status });
  });
  vi.stubGlobal('fetch', fetchMock);
  return calls;
}

export async function renderApp(path: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const router = buildRouter(createMemoryHistory({ initialEntries: [path] }));
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await screen.findByRole('main');
  return utils;
}

export function page<T>(items: T[]) {
  return { items, page: 1, page_size: 25, total: items.length };
}
