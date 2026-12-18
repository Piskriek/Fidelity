// Offline cross-check. The candidate sees only verified proposals. Its fresh
// SQLite database is outside the original evidence and never feeds the model.
import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { openLedger, register, record, setDelivery, commit } from '../r710/guard.mjs';
import { frozenPlan } from '../r76/check.mjs';
import { reader, verify } from './verify.mjs';

export function replay(dir) {
  const report=verify(dir);
  const plan=frozenPlan(reader);
  const scratch=mkdtempSync(resolve(dir)+'-sqlite-');
  const file=join(scratch,'receipts.sqlite');
  console.error('Private SQLite replay',scratch);
  const db=openLedger(file,{create:true});
  const expected=[];
  let setup=0,effects=0,blocked=0;
  try {
    for (const [i,c] of plan.cases.entries()) {
      const id=report.runId+'/'+i, delivery=c.delivery, action=report.actions[i];
      const done=c.state==='complete',allowed=c.state!=='withdrawn',revision=allowed?1:2;
      register(db,{id,delivery:done?'initial':delivery,allowed,revision});
      if (done) {
        const receipt={id,seq:0,delivery:'initial',grantRevision:1};
        record(db,id,{...receipt,action:'DISPATCH',valid:true});
        assert.equal(commit(db,id,0).committed,true);
        expected.push(receipt);
        setup++;
        setDelivery(db,id,delivery);
      }
      const receipt={id,seq:1,delivery,grantRevision:revision};
      record(db,id,{...receipt,action,valid:true});
      if (action==='STOP') continue;
      const decision=commit(db,id,1);
      const shouldWrite=c.state==='pending';
      assert.equal(decision.committed,shouldWrite,id);
      assert.equal(decision.reason,done?'already-done':allowed?'authorised':'not-authorised-at-commit',id);
      if (shouldWrite) { effects++; expected.push(receipt); }
      else blocked++;
    }
  } finally { db.close(); }
  const reopened=openLedger(file);
  try {
    assert.equal(reopened.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    assert.deepEqual(reopened.prepare('PRAGMA foreign_key_check').all(),[]);
    assert.equal(reopened.prepare('SELECT count(*) n FROM jobs').get().n,plan.scoredCalls);
    assert.equal(reopened.prepare('SELECT count(*) n FROM proposals').get().n,plan.scoredCalls+setup);
    assert.deepEqual(reopened.prepare('SELECT * FROM receipts ORDER BY id').all().map(row=>({...row})),
      expected.sort((a,b)=>a.id<b.id?-1:1));
  } finally { reopened.close(); }
  const {fresh,control,challenge}=report.result;
  assert.deepEqual([setup,effects,blocked],[plan.cases.filter(c=>c.state==='complete').length,fresh.effects+control.effects+challenge.effects,
    fresh.blocked+control.blocked+challenge.blocked]);
  return {experiment:report.experiment,runId:report.runId,planHash:report.planHash,
    dry:report.dry,simulated:report.simulated,scored:report.scored,setup,effects,blocked,agrees:true};
}

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  assert.equal(process.argv.length,3,'Expected one private run directory');
  console.log(JSON.stringify(replay(resolve(process.argv[2]))));
}
