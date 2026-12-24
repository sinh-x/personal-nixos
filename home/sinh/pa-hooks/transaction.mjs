// Imported only by the workstation's pinned, private release tool.
import assert from 'node:assert/strict';
import { lstatSync } from 'node:fs';
import { trustedDirectory } from './packages/pa-core/dist/tracked-hooks/installation.js';

let expected;
function directory(path) {
  trustedDirectory(path);
  const { dev, ino } = lstatSync(path, { bigint: true });
  return { dev, ino, path };
}

export function expectLedger(authority, ledger, target) {
  expected = { directory: directory(authority), ledger: structuredClone(ledger), target };
}

// Called after holdTrackedLock and before any publication or selection effect.
export function guard(authority, ledger) {
  assert(expected, 'No installation transaction requested');
  const request = expected;
  expected = undefined;
  assert.deepEqual(directory(authority), request.directory, 'Authority replaced');
  assert.deepEqual(ledger, request.ledger, 'Stale installation transaction');
  return () => {
    assert.deepEqual(directory(authority), request.directory, 'Authority replaced');
    assert.equal(ledger.revision, request.ledger.revision + 1);
    ledger.automatic = { revision: ledger.revision, current: ledger.current, target: request.target };
  };
}
