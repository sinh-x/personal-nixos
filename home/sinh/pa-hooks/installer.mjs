// Private PAP-482 installer. Nothing here is loaded by a PA launcher.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { lstatSync, mkdtempSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { activate, candidate, initialize, publish, verifyManifest } from './scripts/release/hook-release.mjs';
import { identityOf, installedRelease, readLedger, trustedDirectory, verifyClosure } from './packages/pa-core/dist/tracked-hooks/installation.js';
import { expectLedger } from './transaction.mjs';

const policy = JSON.parse(readFileSync(new URL('./policy.json', import.meta.url)));
const manifest = JSON.parse(readFileSync(new URL('./nix/pap-463/papc-d02.json', import.meta.url)));
const read = path => JSON.parse(readFileSync(path));

function checkDirectory(path, privateDir = false) {
  trustedDirectory(path);
  const stat = lstatSync(path);
  assert.equal(stat.uid, process.getuid());
  if (privateDir) assert.equal(stat.mode & 0o077, 0, `Expected private directory: ${path}`);
}

function ensureAuthority(authority, purpose) {
  checkDirectory(dirname(authority));
  if (!lstatSync(authority, { throwIfNoEntry: false })) {
    const staging = mkdtempSync(`${authority}.init-`);
    initialize(staging, purpose);
    // Same filesystem, no replacement, even if another initializer won.
    execFileSync(policy.mv, ['-T', '--no-clobber', staging, authority]);
    assert(!lstatSync(staging, { throwIfNoEntry: false }), 'Concurrent authority initialization');
  }
}

function reconcile(packages, location, verifyOnly) {
  const { authority, purpose } = location;
  assert.deepEqual(read(join(packages, 'pa-core/dist/tracked-hooks/installation.json')), location);
  assert.deepEqual(verifyManifest(policy.closure, manifest), [], 'Unapproved PAPC file or import');
  const generation = identityOf({ policy, packages });
  const release = candidate({ closure: policy.closure, packages: [packages], generation, origin: manifest.commit });
  assert.equal(release.capabilities, policy.scope, 'Unexpected hook capabilities');
  const decision = {
    schema: 'pa-hook-decision/v1', decision: 'approved', purpose, owner: policy.owner,
    record: release.id, capabilities: policy.scope, policy: identityOf(policy), inputs: policy,
  };

  if (!verifyOnly) ensureAuthority(authority, purpose);
  checkDirectory(authority, true);
  for (const dir of ['releases', 'decisions', 'closures', 'leases']) checkDirectory(join(authority, dir));
  checkDirectory(join(authority, 'leases', String(process.getuid())), true);
  let ledger = readLedger(authority);
  assert.equal(ledger.purpose, purpose);
  const fresh = ledger.revision === 1 && ledger.current === null && !ledger.automatic &&
    !Object.keys(ledger.releases).length && !ledger.reviewed.length && !ledger.withdrawn.length;
  // Manual selection, deselection or withdrawal advances the revision without
  // our stamp. Do not reinterpret it as first use, even after a reboot.
  if (!fresh) {
    assert.equal(ledger.automatic?.revision, ledger.revision, 'Owner changed ledger; automatic selection stopped');
    assert.equal(ledger.automatic.current, ledger.current);
    assert([ledger.current, generation].includes(ledger.automatic.target), 'Different installation pending');
  }
  if (!ledger.releases[generation]) {
    assert(!verifyOnly, 'Missing publication');
    expectLedger(authority, ledger, generation);
    ledger = publish(authority, { closure: policy.closure, record: release.bytes, decision });
  }
  assert.equal(ledger.releases[generation], release.id);
  assert.deepEqual(read(join(authority, 'decisions', `${generation}.json`)), decision);
  assert.equal(readFileSync(join(authority, 'releases', `${generation}.json`), 'utf8'), release.bytes);
  if (ledger.current !== generation) {
    assert(!verifyOnly, 'Wrong selected release');
    expectLedger(authority, ledger, generation);
    ledger = activate(authority, generation);
  }
  const owner = installedRelease();
  assert(owner, 'PA package has no hook installation');
  for (const route of release.record.capabilities.routes) {
    const lease = owner(route, true);
    try {
      assert.equal(lease?.generation, generation, `Cannot resolve ${route}`);
      verifyClosure(lease.root, lease.pins);
    } finally { lease?.dispose(); }
  }
  assert.deepEqual(readLedger(authority), ledger, 'Authority changed during verification');
  console.log(`PA hooks verified: ${generation} (revision ${ledger.revision})`);
}

assert(['prepare', 'verify'].includes(process.argv[2]));
reconcile(policy.packages, policy.location, process.argv[2] === 'verify');
