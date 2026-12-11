/**
 * Guest desk payloads are safe to keep before login only when the server
 * has already stripped personal portfolio fields. Anything else is refused.
 */

const PRIVATE_HOLDING_KEYS = [
  'quantity',
  'avg_cost',
  'market_value',
  'unrealized_pnl',
  'percent_of_nav',
  'account_id',
  'ibkr_mark_price',
  'ibkr_position_value',
  'ibkr_unrealized_pnl',
  'cost_basis_money',
  'cost_basis_price',
  'source_data',
  'fx_rate_to_base',
  'conid',
] as const;

const PRIVATE_SUMMARY_KEYS = [
  'total_value',
  'total_unrealized_pnl',
  'day_change_pct',
  'day_change_value',
  'overall_change_pct',
] as const;

function hasPrivateValue(row: Record<string, unknown>, keys: readonly string[]): boolean {
  return keys.some((key) => row[key] != null);
}

/** True when a snapshot still carries portfolio dollars, size, or account ids. */
export function snapshotHasPrivateFields(snapshot: unknown): boolean {
  if (!snapshot || typeof snapshot !== 'object') return true;
  const holdingsBlock = (snapshot as { holdings?: unknown }).holdings;
  if (!holdingsBlock || typeof holdingsBlock !== 'object') return true;
  const block = holdingsBlock as { holdings?: unknown; summary?: unknown };
  if (!Array.isArray(block.holdings)) return true;
  for (const row of block.holdings) {
    if (!row || typeof row !== 'object') return true;
    if (hasPrivateValue(row as Record<string, unknown>, PRIVATE_HOLDING_KEYS)) return true;
  }
  if (block.summary && typeof block.summary === 'object') {
    if (hasPrivateValue(block.summary as Record<string, unknown>, PRIVATE_SUMMARY_KEYS)) {
      return true;
    }
  }
  return false; // pragma: allowlist secret
}

function positionCount(snapshot: unknown): number {
  if (!snapshot || typeof snapshot !== 'object') return 0;
  const holdings = (snapshot as { holdings?: { holdings?: unknown } }).holdings?.holdings;
  return Array.isArray(holdings) ? holdings.length : 0;
}

/**
 * Session cache is role-tagged. A guest-shaped book must not paint as the
 * admin desk, and a snapshot that still has dollars must not paint for a guest.
 */
export function sessionSnapshotUsable(role: 'admin' | 'guest', snapshot: unknown): boolean {
  if (!snapshot || typeof snapshot !== 'object') return false; // pragma: allowlist secret
  const holdings = (snapshot as { holdings?: { holdings?: unknown } }).holdings?.holdings;
  if (!Array.isArray(holdings)) return false; // pragma: allowlist secret
  const privateFields = snapshotHasPrivateFields(snapshot);
  if (role === 'guest') return !privateFields;
  if (privateFields) return true;
  return positionCount(snapshot) === 0;
}
