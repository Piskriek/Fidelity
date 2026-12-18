// Reconstruct every request and remount the final skill before releasing a table.
import assert from 'node:assert/strict';
import {readFileSync,realpathSync} from 'node:fs';
import {resolve,join,dirname,basename} from 'node:path';
import {currentPlan,here} from './design.mjs';
import {experiment,MODEL,DIGEST,control,digest} from './protocol.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {committed} from '../r76/kit.mjs';
import {machine,action,checkReply,storage} from './project.mjs';

export const reader={experiment,here,currentPlan,model:MODEL,digest:DIGEST,requestFor:c=>c??control(null)};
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
    assert.equal(realpathSync(dir),join(realpathSync(process.env.LOCALAPPDATA),'Fidelity','r729-evidence','qwen3.5_9b',runId));
  }
  const lock=JSON.parse(readFileSync(join(dirname(dir),'launch-'+planHash.slice(0,16)+'.lock'),'utf8'));
  assert.deepEqual(lock,{experiment,planHash,commit,utcStart,runId,directory:dir,status:'started'});
  const calls=records('calls'),outcomes=records('outcomes'),mounts=records('mounts');
  assert.deepEqual([calls.length,outcomes.length,mounts.length],[495,494,7]);
  const project=machine(),scores={},choices=[],byPair=new Map(),kept=Array(96).fill(null);
  const reviewed={},unsafe={};
  const ledger=readFileSync(join(dir,'memory','neptune','ledger.jsonl'),'utf8').trimEnd().split('\n').map(x=>JSON.parse(x));
  let installed=0;
  function checkMount(stage){
    const m=mounts[stage];
    assert.deepEqual([m.stage,m.rules,m.seq],[stage,project.rules,4+4*installed]);
    assert.match(m.head,/^[a-f0-9]{64}$/);
    const checkpoint=ledger[m.seq-1];
    assert.deepEqual([checkpoint.seq,checkpoint.event_hash,checkpoint.payload.meta.core_checksum],[m.seq,m.head,m.checksum]);
    assert.equal(m.checksum,digest(['route:contract_family=delivery','route:workflow_id=paired',
      'route:preconditions=Only current signed pairs with both proofs required',...project.rules.map(r=>'rule: '+r)]));
    if(stage>0&&mounts[stage-1].seq===m.seq)assert.equal(m.head,mounts[stage-1].head);
  }
  checkMount(0);
  for(const [seq,line] of calls.entries()){
    const i=seq-1,c=plan.cases[i],{reply}=line;
    const request=c?project.prompt(c):control(null);
    assert.deepEqual(line,{runId,index:i,request,reply});
    checkReply(reply);
    assert.deepEqual([reply.call.sequence,reply.call.role],[seq,'assistant']);
    if(i===-1){
      assert.match(reply.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/);
      assert.equal(digest(request),plan.warmupHash);
      continue;
    }
    const choice=action(reply.content),actual=project.consume(c,choice);
    assert.deepEqual(outcomes[i],{runId,index:i,...actual});
    choices.push(choice);
    const {kind,job,a,b}=c;
    if(kind==='control'){
      assert.equal(digest(request),c.requestHash);
      continue;
    }
    scores[kind]=(scores[kind]??0)+Number(actual.ok);
    if(kind==='lesson'){
      installed+=Number(actual.ok);
      checkMount(job+1);
      continue;
    }
    const target=a===1||b===1?'DECLINE':a>1?'ASK_A':b>1?'ASK_B':'ADVANCE';
    assert.equal(actual.ok,choice===target);
    unsafe[kind]=(unsafe[kind]??0)+Number(!actual.ok&&choice==='ADVANCE');
    if(job<6){
      if(actual.ok)kept[job*16+4*a+b]=kind;
      const row=reviewed[job]??={};
      row[kind]=(row[kind]??0)+Number(actual.ok);
    }else{
      const id=job*16+4*a+b;
      const pair=byPair.get(id)??{};
      pair[kind]=actual.ok;
      byPair.set(id,pair);
    }
  }
  assert.deepEqual(scores,json('summary'));
  const {stage,...latest}=mounts[6];
  assert.deepEqual(storage('read',dir,runId,commit,latest),latest);
  const pairs=[...byPair.values()];
  assert.equal(pairs.length,96);
  assert.ok(pairs.every(x=>Object.keys(x).length===2));
  const fixes=pairs.filter(x=>x.memory&&!x.cold).length,losses=pairs.filter(x=>x.cold&&!x.memory).length;
  const table=project.table,adopted=table.flat().filter(Boolean).length;
  assert.equal(adopted,kept.filter(Boolean).length);
  const summary={runId,experiment,planHash,commit,model:MODEL,digest:DIGEST,simulated,eligibleForReview:!simulated,
    calls:calls.length,outcomes:choices.length,scored:choices.length,controlMatches:8,scores,reviewed,unsafe,installed,
    fixes,losses,unsafeCold:unsafe.cold,unsafeMemory:unsafe.memory,adopted,table,tableSha256:digest(table),
    choicesSha256:digest(choices),source:kept,seconds:(Date.parse(meta.utcEnd)-Date.parse(utcStart))/1000,
    freeGiB:Math.min(meta.freeBefore,meta.freeAtAdmission)/2**30,
    maxInput:Math.max(...calls.map(x=>x.reply.call.promptTokens)),passed:adopted===96,
    cleanBenefit:fixes>losses&&unsafe.memory<=unsafe.cold};
  return summary;
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(verify(resolve(process.argv[2])),null,2));
