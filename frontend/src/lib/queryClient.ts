import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query';

import { ApiError } from './api';
import { ME_KEY } from './auth';

/**
 * When any request answers 401 (session ended), re-check /me; the app shell then sends the
 * user to the sign-in page. 403 gates (password change, two-step setup) also refresh /me.
 */
export function createQueryClient(options: { retry?: boolean } = {}) {
  const holder: { client?: QueryClient } = {};
  const onAuthError = (error: unknown, key?: readonly unknown[]) => {
    if (!(error instanceof ApiError)) return;
    const gate = ['password_change_required', 'mfa_setup_required'].includes(error.code);
    if ((error.status === 401 || gate) && key?.[0] !== 'me') {
      void holder.client?.invalidateQueries({ queryKey: ME_KEY, exact: true });
    }
  };
  const client = new QueryClient({
    queryCache: new QueryCache({ onError: (error, query) => onAuthError(error, query.queryKey) }),
    mutationCache: new MutationCache({ onError: (error) => onAuthError(error) }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // Retry network blips, never retry client errors such as 403 or 404.
        retry:
          options.retry === false
            ? false
            : (count, error) =>
                count < 2 &&
                (!(error instanceof ApiError) || error.isNetwork || error.status >= 500),
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  });
  holder.client = client;
  return client;
}
