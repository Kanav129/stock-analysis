import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { isLoggedIn } from '../auth';
import { prefetchGuestVisibleDesk } from '../lib/guestDeskPrefetch';

/** Warm guest-visible desk data and the desk bundle before the user submits login. */
export function useGuestDeskPrefetch(): void {
  const qc = useQueryClient();
  useEffect(() => {
    if (isLoggedIn()) return;
    void prefetchGuestVisibleDesk(qc);
    void import('../pages/DashboardPage');
  }, [qc]);
}
