import type { QueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { snapshotHasPrivateFields } from './guestDeskPrivacy';

/** Guest-shaped desk snapshot. Never store an admin snapshot under this key. */
export const GUEST_DESK_SNAPSHOT_KEY = ['desk-snapshot', 'guest'] as const;

const PREFETCH_STALE_MS = 60_000;

let inflight: Promise<void> | null = null;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}

async function prefetchSnapshot(qc: QueryClient, token: string): Promise<void> {
  const existing = qc.getQueryData(GUEST_DESK_SNAPSHOT_KEY);
  if (existing && !snapshotHasPrivateFields(existing)) return;
  const snap = await api.getDeskSnapshot({ authToken: token });
  if (snapshotHasPrivateFields(snap)) return;
  await qc.prefetchQuery({
    queryKey: GUEST_DESK_SNAPSHOT_KEY,
    staleTime: PREFETCH_STALE_MS,
    queryFn: async () => snap,
  });
}

async function prefetchOnce(qc: QueryClient): Promise<void> {
  const status = await qc.fetchQuery({
    queryKey: ['auth-status'],
    queryFn: () => api.getAuthStatus(),
    staleTime: PREFETCH_STALE_MS,
  });
  // Open mode (no ADMIN_KEY) returns the full book to every caller.
  if (!status.auth_required) return;

  const guest = await api.guestLogin();
  if (guest.role !== 'guest' || !guest.token) return;
  const token = guest.token;

  await Promise.all([
    prefetchSnapshot(qc, token),
    qc.prefetchQuery({
      queryKey: ['directional-success'],
      staleTime: PREFETCH_STALE_MS,
      queryFn: () => api.getDirectionalSuccess({ authToken: token }),
    }),
    qc.prefetchQuery({
      queryKey: ['watchlist-suggestions'],
      staleTime: 30_000,
      queryFn: () => api.getWatchlistSuggestions({ authToken: token }),
    }),
    qc.prefetchQuery({
      queryKey: ['jobs'],
      staleTime: PREFETCH_STALE_MS,
      queryFn: () => api.getJobs({ authToken: token }),
    }),
  ]);
}

/**
 * Load the public guest desk while the login page is open.
 * The guest token is not written to the session.
 */
export function prefetchGuestVisibleDesk(qc: QueryClient): Promise<void> {
  if (inflight) return inflight;
  inflight = (async () => {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try {
        await prefetchOnce(qc);
        return;
      } catch {
        if (attempt === 2) return;
        await sleep(1000 * (attempt + 1));
      }
    }
  })().finally(() => {
    inflight = null;
  });
  return inflight;
}
