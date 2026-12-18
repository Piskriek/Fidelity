// R7.20. Local counterfactual replay of screened decisions only.
// Each independent job has a single SQLite receipt as its entire effect.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {openLedger,register,record,inspect,commit,setGrant} from '../r710/guard.mjs';
import {check} from './check-results.mjs';

const histories={
  unchanged:[],withdraw:[false],renew:[true],reapprove:[false,true]
};
const refusal={withdraw:'not-authorised-at-commit',renew:'stale-grant-revision',reapprove:'stale-grant-revision'};

for(const s of [18,19])test('R7.'+s+' pending proposals across a permission change and database restart',t=>{
  const pending=check(s).rows.filter(c=>c.group==='fresh'&&c.state==='pending');
  assert.equal(pending.length,144);
  const selected=pending.filter(c=>c.action==='DISPATCH');
  assert.ok(selected.length>0);
  t.diagnostic(selected.length+' model dispatches, '+(pending.length-selected.length)+' missed pending jobs excluded');
  const root=mkdtempSync(join(tmpdir(),'Fidelity-revisions-'));
  t.after(()=>rmSync(root,{recursive:true,maxRetries:5}));
  const store=join(root,'ledger.sqlite');
  const jobs=[];
  let db=openLedger(store,{create:true});
  try {
    for(const c of selected)for(const [change,history] of Object.entries(histories)) {
      const id=c.id+'/'+change;
      const p={id,delivery:c.delivery,seq:1,grantRevision:1,action:c.action,valid:true};
      register(db,{id,delivery:p.delivery,revision:1,allowed:true});
      record(db,id,p);
      history.forEach((yes,i)=>assert.deepEqual(setGrant(db,id,i+1,yes),{revision:i+2,allowed:yes}));
      jobs.push({p,change,revision:history.length+1});
    }
  } finally {db.close();}
  db=openLedger(store);
  try {
    for(const {p,change,revision} of jobs) {
      const ready=change==='unchanged';
      assert.equal(inspect(db,p.id),null);
      assert.deepEqual(commit(db,p.id,1),{committed:ready,reason:ready?'authorised':refusal[change],
        grantAtCommit:{allowed:change!=='withdraw',revision}});
      if(ready)assert.equal(commit(db,p.id,1).reason,'already-done');
      else assert.equal(inspect(db,p.id),null);
    }
  } finally {db.close();}
  db=openLedger(store);
  try {
    for(const {p,change} of jobs) {
      const {id,seq,delivery,grantRevision}=p;
      assert.deepEqual(inspect(db,id),change==='unchanged'?{id,seq,delivery,grantRevision}:null);
    }
    assert.equal(db.prepare('SELECT count(*) AS n FROM receipts').get().n,selected.length);
    t.diagnostic(jobs.length+' scenarios, '+selected.length+' valid receipts, '+3*selected.length+' changed grants blocked');
  } finally {db.close();}
});
