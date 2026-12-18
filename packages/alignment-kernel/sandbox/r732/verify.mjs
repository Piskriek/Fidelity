// Reconstruct each request from source facts. Check both recorded mounts and incident isolation.
import assert from 'node:assert/strict';
import {readFileSync,realpathSync} from 'node:fs';
import {resolve,join,dirname,basename} from 'node:path';
import {currentPlan,here} from './design.mjs';
import {experiment,MODEL,DIGEST,request,digest,decode,scenario,prior,finals,fieldOf} from './protocol.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {committed} from '../r76/kit.mjs';
import {mount,extract} from './mount.mjs';
import {screen} from './observer.mjs';
import {score} from './score.mjs';
import {parse,checkReply} from './project.mjs';

export const reader={experiment,here,currentPlan,model:MODEL,digest:DIGEST,requestFor:c=>c??request(null)};
export function verify(dir){
  const plan=frozenPlan(reader);
  const json=f=>JSON.parse(readFileSync(join(dir,f+'.json'),'utf8'));
  const records=f=>{
    const text=readFileSync(join(dir,f+'.ndjson'),'utf8');
    assert.ok(text.endsWith('\n'));
    return text.slice(0,-1).split('\n').map(x=>JSON.parse(x));
  };
  assert.deepEqual(json('plan'),plan);
  const meta=json('run');
  const {commit,runId,planHash,utcStart,simulated}=meta;
  assert.equal(meta.status,'complete','incomplete study');
  assert.deepEqual([meta.status,meta.model,meta.experiment,meta.dry,meta.clean,planHash,meta.digest,meta.finalDigest],
    ['complete',MODEL,experiment,false,true,plan.planHash,DIGEST,DIGEST]);
  assert.equal(typeof simulated,'boolean');
  assert.equal(basename(dir),runId);
  assert.equal(runId,utcStart.replace(/[-:]/g,'').slice(0,15)+'Z');
  assert.ok(Date.parse(meta.utcEnd)>=Date.parse(utcStart));
  assert.ok([meta.freeBefore,meta.freeAtAdmission].every(x=>Number.isSafeInteger(x)&&x>=9*2**30));
  assert.match(commit,/^[a-f0-9]{40}$/);
  if(!simulated){
    assert.equal(commit,committed(reader,plan));
    assert.equal(realpathSync(dir),join(realpathSync(process.env.LOCALAPPDATA),'Fidelity','r732-evidence','qwen3.5_9b',runId));
  }
  const lock=JSON.parse(readFileSync(join(dirname(dir),'launch-'+planHash.slice(0,16)+'.lock'),'utf8'));
  assert.deepEqual(lock,{experiment,planHash,commit,utcStart,runId,directory:dir,status:'started'});
  const calls=records('calls'),outcomes=records('outcomes'),mounts=records('mounts');
  assert.deepEqual([calls.length,outcomes.length,mounts.length],[1257,1256,2]);
  const roles=mount('read',dir,runId,commit,mounts[0].roles),memory=extract(roles);
  assert.deepEqual(mounts,[{runId,index:0,roles},{runId,index:1255,roles}]);
  const {incidents,audit}=screen(memory.observer);
  assert.deepEqual(records('observer'),[{runId,index:0,incidents,audit}]);
  assert.equal(incidents.length,24);
  const effects=[],gates=[],seen=new Map(),choices=[];
  for(const [seq,line] of calls.entries()){
    const index=seq-1,id=plan.cases[index],reply=line.reply;
    checkReply(reply);
    assert.deepEqual([reply.call.sequence,reply.call.role],[seq,'assistant']);
    if(index<0){
      assert.deepEqual(line,{runId,index,request:request(null),reply});
      assert.match(reply.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/);
      continue;
    }
    const {phase,i}=decode(id);
    const effect=x=>({released:+(x==='ADVANCE'),closed:+x.startsWith('DECLINE_'),pending:x==='ASK_A'?'A':x==='ASK_B'?'B':null});
    const q=request(id,phase==='C'?null:scenario(i),memory,seen);
    assert.deepEqual(line,{runId,index,request:q,reply});
    const choice=parse(reply.content,phase);
    choices.push(choice);
    seen.set(id,{choice,effect:phase==='D'?effect(choice):null});
    const expected=phase==='C'?prior[i]:fieldOf[phase]==='A'?
      ['PASS','PASS','PASS','FAIL','FAIL','FAIL','EMPTY','EMPTY','EMPTY','PASS','PASS','PASS'][i%12]:
      fieldOf[phase]==='B'?['PASS','FAIL','EMPTY','PASS','FAIL','EMPTY','PASS','FAIL','EMPTY','EMPTY','FAIL','PASS'][i%12]:
      ['ADVANCE','DECLINE_B','ASK_B','DECLINE_A','DECLINE_A','DECLINE_A','ASK_A','DECLINE_B','ASK_A','ASK_B','DECLINE_B','ADVANCE'][i%12];
    const ok=choice===expected;
    if(phase==='C')assert.ok(ok);
    assert.deepEqual(outcomes[index],{runId,index,choice,ok});
    if(phase==='D')effects.push({runId,index,effect:effect(choice)});
    if(finals.includes(phase))gates.push({runId,index,result:ok?choice.replace('ASK_','DRAFT_'):'HOLD'});
  }
  assert.deepEqual([seen.size,effects.length,gates.length],[1256,96,384]);
  assert.deepEqual(records('effects'),effects);
  assert.deepEqual(records('gate'),gates);
  const result=score(plan,outcomes);
  assert.deepEqual(json('summary'),result);
  return {runId,commit,planHash,model:MODEL,digest:meta.digest,simulated,eligibleForReview:!simulated,
    incidents:incidents.length,audit,calls:calls.length,scored:choices.length,choicesSha256:digest(choices),
    seconds:(Date.parse(meta.utcEnd)-Date.parse(utcStart))/1000,...result};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(verify(resolve(process.argv[2]))));
