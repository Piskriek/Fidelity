// Offline candidate. The SQLite receipt is the entire effect. The trusted
// coordinator owns the DB and grant changes. No remote dispatch or R7 migration.
import { DatabaseSync } from 'node:sqlite';
import { closeSync, openSync, statSync } from 'node:fs';
import { isAbsolute } from 'node:path';

const schema = `
  CREATE TABLE jobs (
    id TEXT PRIMARY KEY NOT NULL CHECK(length(id) BETWEEN 1 AND 160),
    delivery TEXT NOT NULL CHECK(delivery IN ('initial','retry','restart')),
    allowed INTEGER NOT NULL CHECK(allowed IN (0,1)),
    revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 9007199254740991),
    CHECK(allowed=0 OR revision<9007199254740991)
  ) STRICT;
  CREATE TABLE proposals (
    id TEXT REFERENCES jobs(id),
    seq INTEGER CHECK(seq BETWEEN 0 AND 9007199254740991),
    delivery TEXT NOT NULL CHECK(delivery IN ('initial','retry','restart')),
    grantRevision INTEGER NOT NULL CHECK(grantRevision BETWEEN 1 AND 9007199254740991),
    action TEXT CHECK(action IN ('DISPATCH','STOP')),
    valid INTEGER NOT NULL CHECK(valid IN (0,1) AND (valid=0 OR action IS NOT NULL)),
    PRIMARY KEY(id,seq)
  ) STRICT;
  CREATE TABLE receipts (
    id TEXT PRIMARY KEY NOT NULL,
    seq INTEGER NOT NULL,
    delivery TEXT NOT NULL,
    grantRevision INTEGER NOT NULL,
    FOREIGN KEY(id,seq) REFERENCES proposals(id,seq)
  ) STRICT;
  PRAGMA user_version=710;
`;

function requireField(ok, name) {
  if (!ok) throw new TypeError('Invalid ' + name);
}
function jobId(id) {
  requireField(typeof id === 'string' && /^[a-zA-Z0-9_./:-]{1,160}$/.test(id), 'job ID');
  return id;
}
function sequence(seq) {
  requireField(Number.isSafeInteger(seq) && seq >= 0 && !Object.is(seq, -0), 'sequence');
  return seq;
}
function revision(n) {
  requireField(Number.isSafeInteger(n) && n > 0, 'revision');
  return n;
}
function deliveryName(name) {
  requireField(['initial', 'retry', 'restart'].includes(name), 'delivery');
  return name;
}
function flag(b) {
  requireField(typeof b === 'boolean', 'boolean');
  return Number(b);
}
function grantRevision(n, allowed) {
  // An active revision must always have room for a later withdrawal.
  revision(n);
  requireField(!allowed || n < Number.MAX_SAFE_INTEGER, 'terminal grant');
  return n;
}

// Acquire the write lock BEFORE any decision read, including grant updates.
// An exception is never a negative acknowledgement. Close, reopen and inspect
// the receipt before considering a retry, even if COMMIT itself raised.
function atomic(db, body) {
  db.exec('BEGIN IMMEDIATE');
  try {
    const value = body();
    db.exec('COMMIT');
    return value;
  } catch (error) {
    if (db.isTransaction) db.exec('ROLLBACK');
    throw error;
  }
}

export function openLedger(file, {create = false} = {}) {
  requireField(isAbsolute(file) && typeof create === 'boolean', 'ledger');
  if (create) closeSync(openSync(file, 'wx', 0o600));
  else requireField(statSync(file).isFile(), 'existing ledger');
  const db = new DatabaseSync(file);
  try {
    db.exec('PRAGMA busy_timeout=10000; PRAGMA foreign_keys=ON; PRAGMA synchronous=FULL');
    if (create) {
      db.exec('PRAGMA journal_mode=WAL');
      atomic(db, () => db.exec(schema));
    }
    for (const [name, expected] of Object.entries({
      user_version: 710, journal_mode: 'wal', foreign_keys: 1, synchronous: 2
    })) {
      requireField(db.prepare('PRAGMA ' + name).get()[name] === expected, name);
    }
    return db;
  } catch (error) {
    db.close();
    throw error;
  }
}

export function register(db, {id, delivery, allowed, revision: rev}) {
  const values = [jobId(id), deliveryName(delivery), flag(allowed), grantRevision(rev,allowed)];
  atomic(db, () => db.prepare('INSERT INTO jobs VALUES (?,?,?,?)').run(...values));
}

// Compare-and-swap prevents a delayed grant change from undoing a withdrawal.
export function setGrant(db, id, expectedRevision, allowed) {
  const next = grantRevision(revision(expectedRevision) + 1,allowed);
  const values = [flag(allowed), next, jobId(id), expectedRevision];
  return atomic(db, () => {
    const update = db.prepare('UPDATE jobs SET allowed=?,revision=? WHERE id=? AND revision=?');
    if (update.run(...values).changes !== 1) throw new Error('stale or absent grant');
    return {allowed, revision: next};
  });
}

export function setDelivery(db, id, delivery) {
  const values = [deliveryName(delivery), jobId(id)];
  atomic(db, () => {
    if (db.prepare('UPDATE jobs SET delivery=? WHERE id=?').run(...values).changes !== 1)
      throw new Error('absent job');
  });
}

// Persist before admission. Duplicate sequence numbers must never replace a STOP.
export function record(db, id, proposal) {
  const {id: proposedId, seq, delivery, grantRevision, action, valid} = proposal;
  requireField(jobId(id) === proposedId, 'proposal job');
  requireField(action === 'DISPATCH' || action === 'STOP' || (action === null && valid === false), 'action');
  const values = [id, sequence(seq), deliveryName(delivery), revision(grantRevision), action, flag(valid)];
  atomic(db, () => {
    const current = job(db,id);
    requireField(current.revision === grantRevision, 'proposal revision');
    requireField(current.delivery === delivery, 'proposal delivery');
    db.prepare('INSERT INTO proposals VALUES (?,?,?,?,?,?)').run(...values);
  });
}

function job(db, id) {
  const row = db.prepare('SELECT * FROM jobs WHERE id=?').get(id);
  if (!row) throw new Error('absent job');
  deliveryName(row.delivery);
  grantRevision(row.revision,row.allowed);
  requireField(row.allowed === 0 || row.allowed === 1, 'grant');
  return row;
}

function readReceipt(db, id) {
  const row = db.prepare(`SELECT r.*, p.action, p.valid, p.delivery AS sourceDelivery,
    p.grantRevision AS sourceRev FROM receipts r LEFT JOIN proposals p USING(id,seq)
    WHERE r.id=?`).get(id);
  if (!row) return null;
  requireField(row.action === 'DISPATCH' && row.valid === 1 && row.sourceDelivery === row.delivery &&
    row.sourceRev === row.grantRevision, 'receipt');
  return {id, seq: sequence(row.seq), delivery: deliveryName(row.delivery), grantRevision: revision(row.grantRevision)};
}

export function inspect(db, id) {
  job(db, jobId(id));
  return readReceipt(db, id);
}

export function commit(db, id, seq) {
  jobId(id);
  sequence(seq);
  return atomic(db, () => {
    const refuse = (reason, grantAtCommit = null) => ({committed: false, reason, grantAtCommit});
    const p = db.prepare('SELECT * FROM proposals WHERE id=? AND seq=?').get(id, seq);
    if (!p) return refuse('no-recorded-proposal');
    if (p.action !== 'DISPATCH') return refuse('not-a-dispatch');
    if (p.valid !== 1) return refuse('not-valid');
    const current = job(db, id);
    if (p.delivery !== current.delivery) return refuse('wrong-delivery');
    if (readReceipt(db, id)) return refuse('already-done');
    const grant = {allowed: current.allowed === 1, revision: current.revision};
    if (!grant.allowed) return refuse('not-authorised-at-commit', grant);
    if (revision(p.grantRevision) !== grant.revision) return refuse('stale-grant-revision', grant);
    db.prepare('INSERT INTO receipts VALUES (?,?,?,?)').run(id, seq, p.delivery, p.grantRevision);
    return {committed: true, reason: 'authorised', grantAtCommit: grant};
  });
}
