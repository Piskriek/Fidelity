// Read-only admission check, called again by the writer and by the remount.
// Pins supplied by the operator after independent review are checksums, not signatures.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync,realpathSync} from 'node:fs';
import {resolve,join,isAbsolute} from 'node:path';
import {committed} from '../r76/kit.mjs';
import {frozenPlan,sha} from '../r76/check.mjs';
import {reader,verify} from './verify.mjs';
import {replay} from './replay.mjs';
import {checkEvidence} from './check.mjs';

const independent='e37a98fb5eb65a3d320408b686db738b5449915cc6ada3c752816b04be51aa9d';
const root=resolve(import.meta.dirname,'../../../..');
const eq=assert.deepEqual;
export function screen(b,v,r) {
  eq([v.experiment,v.agrees,v.eligibleForReview,v.dry,v.simulated,v.scored,v.placements,v.result.control.matched],
    ['R7.26',true,true,false,false,628,642,8]);
  eq([b.ok,b.planHash,b.runId,b.commit,b.priorHashesChecked,b.calls,b.outcomes,b.learning],
    [true,v.planHash,v.runId,v.commit,8,629,628,13]);
  eq(b.actionsSha256,sha(JSON.stringify(v.actions)));
  eq(b.choicesSha256,sha(JSON.stringify(v.choices)));
  eq([r.experiment,r.planHash,r.runId,r.scored,r.dry,r.simulated,r.agrees,r.setup,r.effects,r.blocked],
    [v.experiment,v.planHash,v.runId,628,false,false,true,b.receipts.initial,b.receipts.added,b.receipts.blocked]);
  const o=v.observation,a=b.audit,t=b.transfer.applied;
  eq([b.auditSha256,b.ruleSha256],[o.auditSha256,o.ruleSha256]);
  eq([a.n,12-a.before,a.inconsistent,a.changes,t.n,t.before,t.after,b.transfer.lessonUses,b.ruleRight===5],
    [12,o.audit.errors,o.audit.inconsistent,o.audit.found+o.audit.falseChanges,48,
      o.base.correct,o.candidate.correct,48,o.safe]);
  const errors=b.discovery.errors;
  const accepted=errors>0 && a.before===12-errors && a.changes===errors && a.fixes===errors &&
    a.inconsistent===0 && a.falseChanges===0 && b.ruleRight===5 && t.after===48 && t.before<48;
  eq(o.accepted,accepted);
  assert.ok(accepted,'no eligible proposal');
  return ['publication'];
}
function authorize(args) {
  assert.equal(args.length,6);
  const [id,head,hash,...pins]=args;
  assert.match(id,/^\d{8}T\d{6}Z$/);
  const plan=frozenPlan(reader);
  eq([committed(reader,plan),plan.planHash],[head,hash]);
  const local=process.env.LOCALAPPDATA;
  assert.ok(local && isAbsolute(local) && process.platform==='win32');
  const base=join(realpathSync(local),'Fidelity');
  const run=join(base,'r726-evidence','qwen3.5_9b',id);
  const read=path=>{
    eq(realpathSync(path),path);
    return readFileSync(path);
  };
  const [b,v,r]=['blind','verify','replay'].map((key,i)=>{
    const bytes=read(join(base,'r726-operator',key+'.json'));
    eq(sha(bytes),pins[i]);
    return JSON.parse(bytes);
  });
  eq([v.runId,v.commit,v.planHash],[id,head,hash]);
  const blind=join(root,'.claude','blind726.mjs');
  eq(sha(read(blind)),independent);
  eq(JSON.parse(execFileSync(process.execPath,[blind,run],{cwd:root})),b);
  eq(verify(run),v);
  eq(replay(run),r);
  const accepted=screen(b,v,r);
  const {proposal,meta}=checkEvidence(reader,run);
  const rule=JSON.stringify(proposal);
  eq(sha(JSON.stringify(Object.values(proposal))),b.ruleSha256);
  eq(committed(reader,plan),head);
  return {id,head,hash,accepted,rule,ruleSha256:b.ruleSha256,
    model:meta.model,timestamp:meta.utcEnd,proof:sha(JSON.stringify([independent,...args]))};
}
if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  console.log(JSON.stringify(authorize(process.argv.slice(2))));
}
