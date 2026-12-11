import assert from 'node:assert/strict';
import test from 'node:test';
import { unauthorizedShouldClearSession } from '../src/auth.ts';
import { sessionSnapshotUsable, snapshotHasPrivateFields } from '../src/lib/guestDeskPrivacy.ts';

const guestBook = {
  holdings: {
    holdings: [
      {
        ticker: 'AAPL',
        quantity: null,
        avg_cost: null,
        market_value: null,
        unrealized_pnl: null,
        account_id: null,
      },
    ],
    summary: {
      total_value: null,
      total_unrealized_pnl: null,
      day_change_pct: null,
      position_count: 1,
    },
  },
};

test('guest snapshot with nulled portfolio fields is cacheable', () => {
  assert.equal(snapshotHasPrivateFields(guestBook), false); // pragma: allowlist secret
  assert.equal(sessionSnapshotUsable('guest', guestBook), true);
  assert.equal(sessionSnapshotUsable('admin', guestBook), false); // pragma: allowlist secret
});

test('quantity or dollar fields block the guest cache', () => {
  const withSize = structuredClone(guestBook);
  withSize.holdings.holdings[0].quantity = 10;
  assert.equal(snapshotHasPrivateFields(withSize), true);
  assert.equal(sessionSnapshotUsable('guest', withSize), false); // pragma: allowlist secret
  assert.equal(sessionSnapshotUsable('admin', withSize), true);
});

test('a zero portfolio value is still private', () => {
  const zero = structuredClone(guestBook);
  zero.holdings.summary.total_value = 0;
  assert.equal(snapshotHasPrivateFields(zero), true);
});

test('malformed payloads are treated as private', () => {
  assert.equal(snapshotHasPrivateFields(null), true);
  assert.equal(snapshotHasPrivateFields({ holdings: {} }), true);
  assert.equal(sessionSnapshotUsable('guest', null), false); // pragma: allowlist secret
  assert.equal(sessionSnapshotUsable('admin', { holdings: {} }), false); // pragma: allowlist secret
});

test('an empty admin book can be reused', () => {
  const empty = {
    holdings: { holdings: [], summary: { total_value: null, position_count: 0 } },
  };
  assert.equal(sessionSnapshotUsable('admin', empty), true);
  assert.equal(sessionSnapshotUsable('guest', empty), true);
});

test('guest prefetch 401 does not clear a newer admin session', () => {
  assert.equal(unauthorizedShouldClearSession('__desk_guest__', 'admin-key'), false); // pragma: allowlist secret
  assert.equal(unauthorizedShouldClearSession(undefined, 'admin-key'), true);
  assert.equal(unauthorizedShouldClearSession('__desk_guest__', '__desk_guest__'), true);
});
