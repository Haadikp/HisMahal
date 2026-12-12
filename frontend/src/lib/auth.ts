import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback } from 'react';

import { apiRequest } from './api';
import type { MenuNode } from './menu';
import type { Action, Me } from './types';

export const ME_KEY = ['me'];
export const MY_MENU_KEY = ['me', 'menu'];

export function useMe() {
  return useQuery({ queryKey: ME_KEY, queryFn: () => apiRequest<Me>('/me'), staleTime: 60_000 });
}

export function useMyMenu(enabled = true) {
  return useQuery({
    queryKey: MY_MENU_KEY,
    queryFn: () => apiRequest<MenuNode[]>('/me/menu'),
    staleTime: 5 * 60_000,
    enabled,
  });
}

/** Hides buttons the user may not use. The server checks every request regardless. */
export function useCan() {
  const { data } = useMe();
  return useCallback(
    (menu: string, action: Action) =>
      Boolean(data && (data.is_superuser || data.permissions[menu]?.includes(action))),
    [data],
  );
}

export function useLogout() {
  const queryClient = useQueryClient();
  return async () => {
    try {
      await apiRequest<void>('/auth/logout', { method: 'POST' });
    } finally {
      queryClient.clear();
      window.location.assign('/login');
    }
  };
}

/** Makes sure the CSRF cookie exists before a signed-out form posts. */
export async function ensureCsrf(): Promise<void> {
  await apiRequest<{ csrf_token: string }>('/csrf');
}
