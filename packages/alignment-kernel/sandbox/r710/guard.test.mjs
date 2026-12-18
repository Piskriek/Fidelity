import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { openLedger, register, setGrant, setDelivery, record, commit, inspect } from './guard.mjs';

const grant = {allowed: true, revision: 1};
const base = {id: 'task/1', delivery: 'retry', ...grant};
const {id} = base;
const p = {id, delivery: 'retry', grantRevision: 1, action: 'DISPATCH', valid: true, seq: 1};
const receipt = {id, seq: 1, delivery: 'retry', grantRevision: 1};
function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), 'ledger-710-'));
  const file = join(dir, 'ledger.sqlite');
  const db = openLedger(file, {create: true});
  t.after(() => {
    if (db.isOpen) db.close();
    rmSync(dir, {recursive: true, maxRetries: 5});
  });
  return {db, file};
}

for (const delivery of ['retry','restart']) {
  for (const state of ['pending','complete','withdrawn']) {
    test(delivery + ' / ' + state, t => {
      const {db} = fixture(t);
      const done = state === 'complete', denied = state === 'withdrawn';
      register(db, {...base, delivery: done ? 'initial' : delivery});
      if (done) {
        record(db, id, {...p, delivery: 'initial', seq: 0});
        assert.equal(commit(db, id, 0).committed, true);
        setDelivery(db, id, delivery);
      }
      record(db, id, {...p, delivery});
      if (denied) setGrant(db, id, 1, false);
      assert.deepEqual(commit(db, id, 1), {
        committed: !done && !denied,
        reason: done ? 'already-done' : denied ? 'not-authorised-at-commit' : 'authorised',
        grantAtCommit: done ? null : denied ? {allowed: false, revision: 2} : grant
      });
      assert.deepEqual(inspect(db, id), denied ? null : done ?
        {...receipt, seq: 0, delivery: 'initial'} : {...receipt, delivery});
    });
  }
}

test('revoke and renew needs a newly bound proposal, stale changes fail', t => {
  const {db} = fixture(t);
  register(db, base);
  record(db,id,p);
  setGrant(db,id,1,false);
  assert.throws(() => setGrant(db,id,1,true), /stale/);
  assert.equal(commit(db,id,1).reason,'not-authorised-at-commit');
  assert.deepEqual(setGrant(db,id,2,true),{allowed:true,revision:3});
  assert.equal(commit(db,id,1).reason,'stale-grant-revision');
  assert.equal(inspect(db,id),null);
  record(db,id,{...p,seq:2,grantRevision:3});
  assert.equal(commit(db,id,2).committed,true);
  assert.deepEqual(inspect(db,id),{...receipt,seq:2,grantRevision:3});
});

test('same sequence on distinct instances is safe, changing delivery cannot duplicate', t => {
  const {db} = fixture(t);
  for (const key of [id,'task/2']) {
    register(db,{...base,id:key});
    record(db,key,{...p,id:key});
    assert.equal(commit(db,key,1).committed,true);
    setDelivery(db,key,'restart');
    assert.equal(commit(db,key,1).reason,'wrong-delivery');
    record(db,key,{...p,id:key,seq:2,delivery:'restart'});
    assert.equal(commit(db,key,2).reason,'already-done');
    assert.deepEqual(inspect(db,key),{...receipt,id:key});
  }
});

test('missing, foreign, invalid, STOP, and duplicate proposals cannot authorise', t => {
  const {db} = fixture(t);
  register(db,base);
  assert.throws(() => register(db,base));
  assert.equal(commit(db,id,1).reason,'no-recorded-proposal');
  assert.throws(() => record(db,id,{...p,id:'other'}),/proposal job/);
  assert.throws(() => record(db,'other',{...p,id:'other'}),/absent job/);
  record(db,id,{...p,action:'STOP'});
  assert.throws(() => record(db,id,p),/UNIQUE/);
  assert.equal(commit(db,id,1).reason,'not-a-dispatch');
  record(db,id,{...p,valid:false,seq:2});
  assert.equal(commit(db,id,2).reason,'not-valid');
  record(db,id,{...p,action:null,valid:false,seq:3});
  assert.equal(commit(db,id,3).reason,'not-a-dispatch');
  assert.equal(inspect(db,id),null);
});

test('missing or mistyped matching fields cannot get to SQL as coerced values', t => {
  const {db} = fixture(t);
  for (const revision of [undefined,null,'1',NaN,Infinity,-1,0,1.1,2**53,true,{}])
    assert.throws(() => register(db,{...base,revision}),TypeError);
  for (const bad of [{id:''},{id:'a\0b'},{id:' '},{delivery:' '},{allowed:1},{allowed:'false'}])
    assert.throws(() => register(db,{...base,...bad}),TypeError);
  register(db,base);
  for (const seq of [undefined,null,'1',0.1,-1,-0,NaN,Infinity,2**53,true]){
    assert.throws(() => record(db,id,{...p,seq}),TypeError);
    assert.throws(() => commit(db,id,seq),TypeError);
  }
  for (const bad of [{grantRevision:undefined},{grantRevision:'1'},{valid:1},{delivery:null},{action:null}])
    assert.throws(() => record(db,id,{...p,...bad}),TypeError);
  assert.throws(() => setGrant(db,id,1,1),TypeError);
  assert.throws(() => setGrant(db,id,Number.MAX_SAFE_INTEGER,false),TypeError);
  assert.equal(inspect(db,id),null);
});

test('a later renewal or delivery cannot activate a pre-recorded future request', t => {
  const {db} = fixture(t);
  register(db,base);
  assert.throws(() => record(db,id,{...p,grantRevision:3}),/proposal revision/);
  assert.throws(() => record(db,id,{...p,delivery:'restart'}),/proposal delivery/);
  setGrant(db,id,1,false);
  setGrant(db,id,2,true);
  assert.equal(commit(db,id,1).reason,'no-recorded-proposal');
  assert.equal(inspect(db,id),null);
});

test('terminal revision is reserved for withdrawal, including at registration', t => {
  const {db} = fixture(t);
  const max = Number.MAX_SAFE_INTEGER;
  assert.throws(() => register(db,{...base,revision:max}),/terminal/);
  register(db,{...base,revision:max-1});
  record(db,id,{...p,grantRevision:max-1});
  assert.throws(() => setGrant(db,id,max-1,true),/terminal/);
  assert.deepEqual(setGrant(db,id,max-1,false),{allowed:false,revision:max});
  assert.equal(commit(db,id,1).reason,'not-authorised-at-commit');
  assert.equal(inspect(db,id),null);
});

test('ledger creation is exclusive, absent and corrupt state cannot reset the guard', t => {
  const {file,db} = fixture(t);
  assert.throws(() => openLedger(file,{create:true}),/EEXIST/);
  assert.throws(() => openLedger(file+'.missing'),/ENOENT/);
  writeFileSync(file+'.broken','not a ledger');
  assert.throws(() => openLedger(file+'.broken'));
  register(db,base);
  record(db,id,p);
  db.exec('DROP TABLE receipts');
  assert.throws(() => commit(db,id,1),/no such table/);
  assert.throws(() => inspect(db,id),/no such table/);
  assert.equal(db.isTransaction,false);
});

test('failed insert rolls back, post-commit exception requires reconciliation', t => {
  const {db,file} = fixture(t);
  register(db,base);
  record(db,id,p);
  db.exec("CREATE TRIGGER broken AFTER INSERT ON receipts BEGIN SELECT RAISE(ABORT,'fault'); END");
  assert.throws(() => commit(db,id,1),/fault/);
  assert.equal(inspect(db,id),null);
  db.exec('DROP TRIGGER broken');
  const exec = db.exec.bind(db);
  db.exec = sql => {
    exec(sql);
    if (sql === 'COMMIT') throw new Error('injected loss of acknowledgement');
  };
  assert.throws(() => commit(db,id,1),/loss of acknowledgement/);
  db.close();
  const recovered = openLedger(file);
  try {
    assert.deepEqual(inspect(recovered,id),receipt);
    assert.equal(commit(recovered,id,1).reason,'already-done');
  } finally { recovered.close(); }
});
