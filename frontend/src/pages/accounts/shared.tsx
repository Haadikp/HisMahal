import { useQuery } from '@tanstack/react-query';

import { apiRequest } from '../../lib/api';
import type { Page, SubCommittee } from '../../lib/types';

/** Active sub-committees the user can see (the server applies their scope). */
export function useSubCommittees() {
  return useQuery({
    queryKey: ['sub-committees', 'options'],
    queryFn: () => apiRequest<Page<SubCommittee>>('/sub-committees?page_size=100'),
    select: (d) => d.items.filter((s) => !s.is_deleted && s.is_active),
  });
}
