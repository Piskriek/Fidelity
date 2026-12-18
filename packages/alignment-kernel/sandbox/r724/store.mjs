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
import {render} from './reflection.mjs';

const independent='d7af75d999bcc7cef3c7b633bf00aac438a5bde380370756a4ea52a083d9a4a4';
const root=resolve(import.meta.dirname,'../../../..');
const eq=assert.deepEqual;
export function screen(b,v,r) {
  eq([v.experiment,v.agrees,v.eligibleForReview,v.dry,v.simulated,v.scored,v.placements,v.result.control.matched],
    ['R7.24',true,true,false,false,458,459,8]);
  eq([b.ok,b.planHash,b.runId,b.commit,b.priorHashesChecked,b.challengeHashesChecked,b.calls,b.outcomes],
    [true,v.planHash,v.runId,v.commit,8,18,459,458]);
  eq(b.actionsSha256,sha(JSON.stringify(v.actions)));
  eq(b.reflection,v.reflection);
  eq([r.experiment,r.planHash,r.runId,r.scored,r.dry,r.simulated,r.agrees,r.setup,r.effects,r.blocked],
    [v.experiment,v.planHash,v.runId,458,false,false,true,b.receipts.initial,b.receipts.added,b.receipts.blocked]);
  const accepted=[];
  for(const k of ['A','B']) {
    const a=b.reflection[k];
    let rescued=0,wrong=0;
    for(const order of ['D','S']) {
      const arm=order+k;
      const fresh=b.perArm[arm].total,hard=b.challenge.perArm[arm].total;
      eq([fresh.n,hard.n,fresh.right,hard.right],[72,3,v.result.fresh.arms[arm].correct,v.result.challenge.arms[arm].correct]);
      wrong+=fresh.wrong+hard.wrong;
      rescued+=b.paired[order+'N_'+arm].total.rescues;
    }
    if(a.safe===true&&a.correct===18&&a.errorsFound===6&&a.falseAlarms===0&&!wrong&&rescued>0) accepted.push(k);
  }
  if(b.reflection.A.ruleSha256===b.reflection.B.ruleSha256)
    assert.equal(accepted.length,2,'identical proposals require two passing pools');
  eq(v.observation.accepted,accepted);
  assert.ok(accepted.length,'no eligible proposal');
  return accepted;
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
  const run=join(base,'r724-evidence','qwen3.5_9b',id);
  const read=path=>{
    eq(realpathSync(path),path);
    return readFileSync(path);
  };
  const [b,v,r]=['blind','verify','replay'].map((key,i)=>{
    const bytes=read(join(base,'r724-operator',key+'.json'));
    eq(sha(bytes),pins[i]);
    return JSON.parse(bytes);
  });
  eq([v.runId,v.commit,v.planHash],[id,head,hash]);
  const blind=join(root,'.claude','blind724.mjs');
  eq(sha(read(blind)),independent);
  eq(JSON.parse(execFileSync(process.execPath,[blind,run],{cwd:root})),b);
  eq(verify(run),v);
  eq(replay(run),r);
  const accepted=screen(b,v,r);
  const {interview,meta}=checkEvidence(reader,run);
  const unique=new Set();
  for(const k of accepted) {
    const table=interview.answers[k].table;
    eq(sha(JSON.stringify(table)),b.reflection[k].ruleSha256);
    unique.add(render(table));
  }
  eq(unique.size,1);
  eq(committed(reader,plan),head);
  return {id,head,hash,accepted,rule:[...unique][0],ruleSha256:b.reflection[accepted[0]].ruleSha256,
    model:meta.model,timestamp:meta.utcEnd,proof:sha(JSON.stringify([independent,...args]))};
}
if(process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  console.log(JSON.stringify(authorize(process.argv.slice(2))));
}
