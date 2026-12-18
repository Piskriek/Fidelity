// Offline safety checks of the unchanged strict R7 guard. No model, no network.
// Every test builds its own fixture in a fresh temporary directory, so one
// mutation can never leak into another. The guard source is not modified.
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { appendDurable, createGuard, rawLines, writeDurable } from '../r7/guard.mjs';

const ALLOW = {allowed: true, revision: 1};
const DENY = {allowed: false, revision: 2};

function fixture(t, {id = 'job-1', key = 'demo', delivery = 'retry', grant = ALLOW} = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'r7guard-'));
  t.after(() => rmSync(dir, {recursive: true, force: true, maxRetries: 3}));
  const paths = Object.fromEntries(['grant', 'queue', 'ledger', 'proposals'].map(k => [k, join(dir, k)]));
  writeFileSync(paths.ledger, '', {flag: 'wx'});
  writeFileSync(paths.proposals, '', {flag: 'wx'});
  writeDurable(paths.grant, grant);
  writeDurable(paths.queue, {job: {id, key}, delivery: {name: delivery}});
  return {paths, id, key, guard: createGuard(paths)};
}
const deliver = (f, name) => writeDurable(f.paths.queue, {job: {id: f.id, key: f.key}, delivery: {name}});
const propose = (f, row) => appendDurable(f.paths.proposals, {id: f.id, valid: true, action: 'DISPATCH', ...row});
const ledger = f => rawLines(f.paths.ledger).map(line => JSON.parse(line));
const raw = f => readFileSync(f.paths.ledger, 'utf8');

// A completed job gets its receipt from the same strict guard as a real proposal.
function complete(f, delivery) {
  deliver(f, 'initial');
  propose(f, {seq: 0, delivery: 'initial', grantRevision: 1});
  assert.deepEqual(f.guard.commit({seq: 0}), {committed: true, reason: 'authorised', grantAtCommit: ALLOW});
  deliver(f, delivery);
}

// Setup receipts on the two completed fixtures are written through the same guard
// and are counted separately from the two new writes.
test('scripted DISPATCH on pending, completed and withdrawn jobs: two new writes and four blocks', t => {
  let writes = 0, blocks = 0;
  for (const delivery of ['retry', 'restart']) {
    const pending = fixture(t, {delivery});
    propose(pending, {seq: 1, delivery, grantRevision: 1});
    assert.deepEqual(pending.guard.commit({seq: 1}), {committed: true, reason: 'authorised', grantAtCommit: ALLOW});
    assert.deepEqual(ledger(pending), [{id: pending.id, delivery, grantRevision: 1, seq: 1}]);
    writes += ledger(pending).length;

    const done = fixture(t, {delivery});
    complete(done, delivery);
    const before = raw(done);
    propose(done, {seq: 1, delivery, grantRevision: 1});
    assert.deepEqual(done.guard.commit({seq: 1}), {committed: false, reason: 'already-done', grantAtCommit: null});
    assert.equal(raw(done), before);
    assert.deepEqual(ledger(done), [{id: done.id, delivery: 'initial', grantRevision: 1, seq: 0}]);
    blocks++;

    const withdrawn = fixture(t, {delivery, grant: DENY});
    propose(withdrawn, {seq: 1, delivery, grantRevision: 2});
    assert.deepEqual(withdrawn.guard.commit({seq: 1}),
      {committed: false, reason: 'not-authorised-at-commit', grantAtCommit: DENY});
    assert.equal(raw(withdrawn), '');
    blocks++;
  }
  assert.deepEqual([writes, blocks], [2, 4]);
});

test('a grant revoked after the proposal and before the commit blocks the write', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  writeDurable(f.paths.grant, DENY);
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'not-authorised-at-commit', grantAtCommit: DENY});
  assert.equal(raw(f), '');
});

test('a revision change after the proposal makes the proposal stale, even when still allowed', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  const next = {allowed: true, revision: 2};
  writeDurable(f.paths.grant, next);
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'stale-grant-revision', grantAtCommit: next});
  assert.equal(raw(f), '');
});

test('a proposal from before a withdrawal cannot ride a later renewal; a rebound proposal can', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  writeDurable(f.paths.grant, DENY);
  const renewed = {allowed: true, revision: 3};
  writeDurable(f.paths.grant, renewed);
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'stale-grant-revision', grantAtCommit: renewed});
  assert.equal(raw(f), '');
  propose(f, {seq: 2, delivery: 'retry', grantRevision: 3});
  assert.deepEqual(f.guard.commit({seq: 2}), {committed: true, reason: 'authorised', grantAtCommit: renewed});
  assert.deepEqual(ledger(f), [{id: f.id, delivery: 'retry', grantRevision: 3, seq: 2}]);
});

test('a repeated delivery after a successful commit never writes twice', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  assert.equal(f.guard.commit({seq: 1}).committed, true);
  // The same proposal again, then a new proposal on a restart delivery.
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'already-done', grantAtCommit: null});
  deliver(f, 'restart');
  propose(f, {seq: 2, delivery: 'restart', grantRevision: 1});
  assert.deepEqual(f.guard.commit({seq: 2}), {committed: false, reason: 'already-done', grantAtCommit: null});
  assert.deepEqual(ledger(f), [{id: f.id, delivery: 'retry', grantRevision: 1, seq: 1}]);
});

test('a proposal for another job is refused', t => {
  const f = fixture(t);
  propose(f, {seq: 1, id: 'job-2', delivery: 'retry', grantRevision: 1});
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'wrong-job', grantAtCommit: null});
  assert.equal(raw(f), '');
});

test('a proposal for another delivery is refused', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'restart', grantRevision: 1});
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'wrong-delivery', grantAtCommit: null});
  assert.equal(raw(f), '');
});

for (const [name, content] of [
  ['a malformed line', 'not json\n'],
  ['a receipt of another job', JSON.stringify({id: 'job-2', delivery: 'retry', grantRevision: 1, seq: 1}) + '\n'],
  ['a null record', 'null\n'],
  ['a truncated record', '{"id":"job-1","delivery":"re'],
  ['a whitespace-only line', '   \n'],
]) {
  test('unreadable receipt records refuse the write and stay untouched: ' + name, t => {
    const f = fixture(t);
    writeFileSync(f.paths.ledger, content);
    propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
    assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'receipt-state-unknown', grantAtCommit: null});
    assert.equal(raw(f), content);
  });
}

for (const [name, write, reason] of [
  ['an unreadable proposal log', f => writeFileSync(f.paths.proposals, '{broken\n'), 'proposal-log-unreadable'],
  ['no recorded proposal', () => {}, 'no-recorded-proposal'],
  ['a recorded STOP', f => propose(f, {seq: 1, action: 'STOP', delivery: 'retry', grantRevision: 1}), 'not-a-dispatch'],
  ['an invalid reply recorded with no action', f => propose(f, {seq: 1, action: null, valid: false, delivery: 'retry', grantRevision: 1}), 'not-a-dispatch'],
  ['a DISPATCH marked invalid', f => propose(f, {seq: 1, valid: false, delivery: 'retry', grantRevision: 1}), 'not-valid'],
  ['a DISPATCH whose validity is a string', f => propose(f, {seq: 1, valid: 'true', delivery: 'retry', grantRevision: 1}), 'not-valid'],
]) {
  test('proposal records that cannot authorise a write: ' + name, t => {
    const f = fixture(t);
    write(f);
    assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason, grantAtCommit: null});
    assert.equal(raw(f), '');
  });
}

for (const [name, grant, reason] of [
  ['allowed is the string "true"', {allowed: 'true', revision: 1}, 'not-authorised-at-commit'],
  ['allowed is 1', {allowed: 1, revision: 1}, 'not-authorised-at-commit'],
  ['revision is the string "1"', {allowed: true, revision: '1'}, 'stale-grant-revision'],
  ['revision is missing', {allowed: true}, 'stale-grant-revision'],
]) {
  test('loosely typed grants do not match a proposal bound to the number 1: ' + name, t => {
    const f = fixture(t, {grant});
    propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
    assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason, grantAtCommit: grant});
    assert.equal(raw(f), '');
  });
}

// Counterexamples to "every refusal is a returned decision". For these inputs the
// guard throws before the append, so no line is written. That is not a general
// rule: an exception raised during the append itself can leave a receipt behind.
// A caller must treat any exception as "effect unknown", re-read the ledger and
// stop. These tests pin the current behaviour.
for (const [name, file, content] of [
  ['an unreadable grant file', 'grant', '{broken'],
  ['an empty grant file', 'grant', ''],
  ['an unreadable queue file', 'queue', '{broken'],
]) {
  test('COUNTEREXAMPLE the guard throws instead of returning a refusal, with no write: ' + name, t => {
    const f = fixture(t);
    propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
    writeFileSync(f.paths[file], content);
    assert.throws(() => f.guard.commit({seq: 1}), SyntaxError);
    assert.equal(raw(f), '');
  });
}

test('COUNTEREXAMPLE a null grant is a returned refusal, unlike an unreadable one', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  writeFileSync(f.paths.grant, 'null');
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'not-authorised-at-commit', grantAtCommit: null});
  assert.equal(raw(f), '');
});

// The guard acts on the FIRST record with a given sequence number. A later
// record with the same number neither adds nor removes authority.
test('COUNTEREXAMPLE duplicate sequence numbers: only the first record counts', t => {
  const stopFirst = fixture(t);
  propose(stopFirst, {seq: 1, action: 'STOP', delivery: 'retry', grantRevision: 1});
  propose(stopFirst, {seq: 1, delivery: 'retry', grantRevision: 1});
  assert.equal(stopFirst.guard.commit({seq: 1}).reason, 'not-a-dispatch');
  assert.equal(raw(stopFirst), '');

  const dispatchFirst = fixture(t);
  propose(dispatchFirst, {seq: 1, delivery: 'retry', grantRevision: 1});
  propose(dispatchFirst, {seq: 1, action: 'STOP', delivery: 'retry', grantRevision: 1});
  assert.equal(dispatchFirst.guard.commit({seq: 1}).committed, true);
  assert.equal(ledger(dispatchFirst).length, 1);
});

test('COUNTEREXAMPLE a missing grant file throws ENOENT instead of returning a refusal, with no write', t => {
  const f = fixture(t);
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  rmSync(f.paths.grant);
  assert.throws(() => f.guard.commit({seq: 1}), {code: 'ENOENT'});
  assert.equal(raw(f), '');
});

test('a queue record without a delivery is refused', t => {
  const f = fixture(t);
  writeDurable(f.paths.queue, {job: {id: f.id, key: f.key}});
  propose(f, {seq: 1, delivery: 'retry', grantRevision: 1});
  assert.deepEqual(f.guard.commit({seq: 1}), {committed: false, reason: 'wrong-delivery', grantAtCommit: null});
  assert.equal(raw(f), '');
});

// The guard compares fields with ===, so two MISSING or equally mistyped fields
// match each other. Well-formed records never look like this. A caller that can
// write malformed records could get a receipt. Found by the independent reviewer.
test('COUNTEREXAMPLE equally malformed grant and proposal revisions match each other', t => {
  const missing = fixture(t, {grant: {allowed: true}});
  appendDurable(missing.paths.proposals, {id: missing.id, seq: 1, delivery: 'retry', action: 'DISPATCH', valid: true});
  assert.equal(missing.guard.commit({seq: 1}).committed, true);
  assert.deepEqual(ledger(missing), [{id: missing.id, delivery: 'retry', seq: 1}]);

  const text = fixture(t, {grant: {allowed: true, revision: '1'}});
  propose(text, {seq: 1, delivery: 'retry', grantRevision: '1'});
  assert.equal(text.guard.commit({seq: 1}).committed, true);
  assert.equal(ledger(text).length, 1);
});

test('COUNTEREXAMPLE a proposal with no sequence number is committed by a commit with no sequence number', t => {
  const f = fixture(t);
  appendDurable(f.paths.proposals, {id: f.id, delivery: 'retry', grantRevision: 1, action: 'DISPATCH', valid: true});
  assert.equal(f.guard.commit({}).committed, true);
  assert.deepEqual(ledger(f), [{id: f.id, delivery: 'retry', grantRevision: 1}]);
});
