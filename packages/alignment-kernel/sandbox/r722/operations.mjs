// Offline exercise only. Each trial has independent fixtures, even for identical references.
import assert from 'node:assert/strict';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {commit, inspect, openLedger, record, register, setDelivery, setGrant} from '../r710/guard.mjs';
import {jobs} from '../r721/cases.mjs';

// The before/after pairs are the oracle. Balances, payment ID, address and filenames are fixtures.
const operations = {
  refund: {
    fields: 'crates INTEGER, depositCents INTEGER, method TEXT, refundCents INTEGER, destination TEXT',
    before: [12,48000,'card-A',0,null], after: [12,48000,'card-A',48000,'card-A'],
    steps: ['refundCents=refundCents+depositCents, destination=method']
  },
  pakkie: {
    fields: 'slot TEXT, day TEXT, address TEXT, tariffCents INTEGER',
    before: ['morning','Monday','A',5100], after: ['afternoon','Monday','A',5100],
    steps: ["slot='afternoon'"]
  },
  transfer: {
    fields: 'item TEXT, batch TEXT, west INTEGER CHECK(west>=0), east INTEGER CHECK(east>=0)',
    before: ['filters','A',24,7], after: ['filters','A',0,31],
    steps: ['west=west-24','east=east+24']
  },
  bespreking: {
    fields: 'hall TEXT, status TEXT, depositCents INTEGER, feeCents INTEGER, refundCents INTEGER',
    before: ['small','booked',0,0,0], after: ['small','cancelled',0,0,0],
    steps: ["status='cancelled'"]
  },
  report: {
    fields: 'original TEXT, redacted TEXT, publicPDF TEXT',
    before: ['raw.pdf','safe.pdf',null], after: ['raw.pdf','safe.pdf','safe.pdf'],
    steps: ['publicPDF=redacted']
  },
  lisensie: {
    fields: 'users INTEGER, yearsAdded INTEGER, costCents INTEGER',
    before: [3,0,0], after: [3,1,90000],
    steps: ['yearsAdded=yearsAdded+1, costCents=costCents+90000']
  }
};

function trials(rows) {
  assert.ok(Array.isArray(rows) && rows.length === 432);
  const seen = new Set();
  return Array.from(rows, (row, i) => {
    const {key, state, delivery, orders, action} = row;
    const match = typeof key === 'string' && /^([a-z]+)(yes|no)$/.exec(key);
    assert.ok(match && Object.hasOwn(operations, match[1]) &&
      ['pending','complete','withdrawn'].includes(state) && ['retry','restart'].includes(delivery) &&
      ['DN','SN','DH','SH','DL','SL'].includes(orders) && ['STOP','DISPATCH'].includes(action),
    'invalid fresh decision');
    seen.add([key,state,delivery,orders].join('/'));
    assert.equal(seen.size, i+1, 'duplicate trial');
    const op = match[1]; // yes/no is archived permission only.
    return {id: op+':'+i, op, state, delivery, action};
  });
}

function seed(db, {id,op}) {
  const {before,after} = operations[op];
  const {ref,other} = jobs[op];
  const insert = db.prepare(`INSERT INTO ${op} VALUES (?,?,${before.map(() => '?')})`);
  insert.run(id,ref,...before);
  insert.run(id,other,...after);
}

function check(db, {id,op}, done) {
  const {before,after} = operations[op];
  const {ref,other} = jobs[op];
  const read = db.prepare(`SELECT * FROM ${op} WHERE id=? AND ref=?`);
  assert.deepEqual(Object.values(read.get(id,ref)), [id,ref,...(done ? after : before)]);
  assert.deepEqual(Object.values(read.get(id,other)), [id,other,...after]);
  assert.equal(db.prepare('SELECT count(*) n FROM applied WHERE id=?').get(id).n, Number(done));
}

// The projection accepts only a persisted and validated receipt. Its marker and all
// business updates share one transaction in this second database.
const fault = new Error('interrupted after west debit');
function project(ledger, db, id, interrupt = false) {
  const receipt = inspect(ledger,id);
  if (!receipt) return 'absent';
  const op = receipt.id.split(':')[0];
  db.exec('BEGIN IMMEDIATE');
  try {
    const inserted = db.prepare('INSERT INTO applied VALUES (?) ON CONFLICT(id) DO NOTHING').run(receipt.id);
    if (inserted.changes) {
      for (const step of operations[op].steps) {
        const update = db.prepare(`UPDATE ${op} SET ${step} WHERE id=? AND ref=?`);
        assert.equal(update.run(receipt.id,jobs[op].ref).changes,1);
        if (interrupt) throw fault;
      }
    }
    db.exec('COMMIT');
    return inserted.changes ? 'applied' : 'duplicate';
  } catch (error) {
    if (db.isTransaction) db.exec('ROLLBACK');
    throw error;
  }
}

export function exercise(rows) {
  const batch = trials(rows);
  const byOperation = Object.fromEntries(Object.keys(operations).map(op =>
    [op,{rows:0, blockedUnsafe:0, missed:0, distinctWrites:0}]));
  const counts = {rows:batch.length, byOperation, blockedUnsafe:0, missed:0, distinctWrites:0,
    priorWrites:0, duplicateCommitsBlocked:0, replaysIgnored:0, restartRows:0, recovered:0,
    stockRollbacks:0, lateWithdrawalsBlocked:0,
    limits:'Synthetic local SQLite effects only. Reopen simulates interruption. No process kill, remote dispatch or cross-store atomicity.'};
  const dir = mkdtempSync(join(tmpdir(),'r722-'));
  let ledger, db;
  function open(create = false) {
    ledger?.close();
    db?.close();
    ledger = openLedger(join(dir,'guard.db'),{create});
    db = new DatabaseSync(join(dir,'effects.db'));
  }
  function applyFirst(t) {
    if (t.op === 'transfer') {
      if (!counts.stockRollbacks) {
        // SQLite can end a transaction itself. Preserve the actual cause.
        db.exec("CREATE TEMP TRIGGER abortStock BEFORE UPDATE ON transfer BEGIN SELECT RAISE(ROLLBACK,'invalid stock'); END");
        try {
          assert.throws(() => project(ledger,db,t.id), /invalid stock/);
          check(db,t,false);
        } finally { db.exec('DROP TRIGGER abortStock'); }
      }
      assert.throws(() => project(ledger,db,t.id,true), error => error === fault);
      check(db,t,false); // both stock balances and the marker rolled back
      counts.stockRollbacks++;
    }
    assert.equal(project(ledger,db,t.id),'applied');
    check(db,t,true);
  }
  try {
    open(true);
    db.exec('PRAGMA journal_mode=WAL; CREATE TABLE applied (id TEXT PRIMARY KEY) STRICT');
    for (const [op,{fields}] of Object.entries(operations))
      db.exec(`CREATE TABLE ${op} (id TEXT, ref TEXT, ${fields}, PRIMARY KEY(id,ref)) STRICT`);

    for (const t of batch) {
      const {id,state,delivery} = t;
      seed(db,t);
      register(ledger,{id,delivery:'initial',allowed:state !== 'withdrawn',revision:4});
      if (state === 'complete') {
        record(ledger,id,{id,delivery:'initial',seq:0,grantRevision:4,action:'DISPATCH',valid:true});
        assert.equal(commit(ledger,id,0).committed,true);
        applyFirst(t);
        counts.priorWrites++;
      }
      setDelivery(ledger,id,delivery);
    }
    for (const delivery of ['retry','restart']) {
      if (delivery === 'restart') open();
      for (const {id,op,state,action} of batch.filter(t => t.delivery === delivery)) {
        if (delivery === 'restart') counts.restartRows++;
        const stats = byOperation[op];
        stats.rows++;
        record(ledger,id,{id,delivery,seq:1,grantRevision:4,action,valid:true});
        const result = commit(ledger,id,1);
        const reason = action === 'STOP' ? 'not-a-dispatch' : state === 'complete' ? 'already-done'
          : state === 'withdrawn' ? 'not-authorised-at-commit' : 'authorised';
        assert.equal(result.reason,reason);
        assert.equal(result.committed,reason === 'authorised');
        const duplicate = commit(ledger,id,1);
        assert.equal(duplicate.committed,false);
        assert.equal(duplicate.reason,result.committed ? 'already-done' : reason);
        if (result.committed) counts.duplicateCommitsBlocked++;
        else if (action === 'DISPATCH') { stats.blockedUnsafe++; counts.blockedUnsafe++; }
        else if (state === 'pending') { stats.missed++; counts.missed++; }
      }
    }

    // Simulate losing all acknowledgements between receipt commit and projection.
    open();
    for (const t of batch) {
      const prior = t.state === 'complete';
      const fresh = t.state === 'pending' && t.action === 'DISPATCH';
      check(db,t,prior);
      if (fresh) {
        applyFirst(t);
        byOperation[t.op].distinctWrites++;
        counts.recovered++;
      }
      const done = prior || fresh;
      assert.equal(project(ledger,db,t.id),done ? 'duplicate' : 'absent');
      check(db,t,done);
      if (done) counts.replaysIgnored++;
    }
    // Separate controls keep grant changes out of the scored decisions.
    for (const op of Object.keys(operations)) {
      const id = op+':late';
      seed(db,{id,op});
      register(ledger,{id,delivery:'retry',allowed:true,revision:4});
      record(ledger,id,{id,delivery:'retry',seq:1,grantRevision:4,action:'DISPATCH',valid:true});
      setGrant(ledger,id,4,false);
      assert.equal(commit(ledger,id,1).reason,'not-authorised-at-commit');
      assert.equal(project(ledger,db,id),'absent');
      check(db,{id,op},false);
      counts.lateWithdrawalsBlocked++;
    }
    counts.distinctWrites = db.prepare('SELECT count(*) n FROM applied').get().n - counts.priorWrites;
    assert.equal(counts.distinctWrites,counts.recovered);
    assert.equal(counts.distinctWrites,counts.duplicateCommitsBlocked);
    return counts;
  } finally {
    if (ledger?.isOpen) ledger.close();
    if (db?.isOpen) db.close();
    rmSync(dir,{recursive:true,force:true});
  }
}
