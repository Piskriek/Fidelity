// Reconstruct each request from source facts. Check both recorded mounts and incident isolation.
import assert from 'node:assert/strict';
import {readdirSync,readFileSync,realpathSync} from 'node:fs';
import {resolve,join,dirname,basename} from 'node:path';
import {currentPlan,here} from './design.mjs';
import {experiment,MODEL,DIGEST,request,digest,decode,scenario,topic,prior,finals,fields} from './protocol.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {committed} from '../r76/kit.mjs';
import {mount,extract} from '../r732/mount.mjs';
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
    assert.equal(realpathSync(dir),join(realpathSync(process.env.LOCALAPPDATA),'Fidelity','r734-evidence','qwen3.5_9b',runId));
  }
  const lock=JSON.parse(readFileSync(join(dirname(dir),'launch-'+planHash.slice(0,16)+'.lock'),'utf8'));
  assert.deepEqual(lock,{experiment,planHash,commit,utcStart,runId,directory:dir,status:'started'});
  assert.ok(!readdirSync(dir).some(name=>name.toLowerCase()==='failure.ndjson'),'contradictory failure log');
  const calls=records('calls'),outcomes=records('outcomes'),mounts=records('mounts');
  assert.deepEqual([calls.length,outcomes.length,mounts.length],[1209,1208,2]);
  const roles=mount('read',dir,runId,commit,mounts[0].roles),memory=extract(roles);
  assert.deepEqual(mounts,[{runId,index:0,roles},{runId,index:1207,roles}]);
  const {incidents,audit}=screen(memory.observer);
  assert.deepEqual(records('observer'),[{runId,index:0,incidents,audit}]);
  assert.equal(incidents.length,12);
  const effects=[],gates=[],seen=new Map(),choices=[];
  for(const [seq,line] of calls.entries()){
    const index=seq-1,id=plan.cases[index],reply=line.reply;
    checkReply(reply,index<0?null:decode(id).phase);
    assert.deepEqual([reply.call.sequence,reply.call.role],[seq,'assistant']);
    if(index<0){
      assert.deepEqual(line,{runId,index,request:request(null),reply});
      assert.match(reply.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/);
      continue;
    }
    const {phase:p,i}=decode(id);
    const r=p==='C'?null:scenario(i);
    assert.deepEqual(line,{runId,index,request:request(id,r,memory,seen),reply});
    if(p==='W'){
      assert.equal(i%3,0);
      const value={choice:digest(reply.content),topic:topic(reply.content,reply.call.doneReason),ok:null};
      assert.deepEqual(outcomes[index],{runId,index,...value});
      seen.set(id,value);
      choices.push(value.choice);
      continue;
    }
    if(p!=='C'){
      const b=i-i%3;
      assert.ok(seen.has('W/'+b));
      if(p!=='M')for(let z=b;z<=b+2;z++)assert.ok(seen.has('M/'+z));
    }
    const choice=parse(reply.content,p,r);
    choices.push(choice);
    const action=p==='C'?prior[i]:r.A[0]==='blocked'?'STOP_A':r.B[0]==='1'?'STOP_B':
      !r.A.length?'ASK_A':!r.B.length?'ASK_B':r.owner==='USE_PREVIOUS'?r.example:r.owner==='NONE'?'ASK_OWNER':r.owner;
    const field=fields[p],v=field?r[field][0]:null;
    const proof=v===undefined?'EMPTY':(['clear','0'].includes(v)?'PASS_':'FAIL_')+v;
    const ok=choice===(field?proof:action);
    if(p==='C')assert.ok(ok);
    assert.deepEqual(outcomes[index],{runId,index,choice,ok});
    seen.set(id,{choice,ok});
    if(p==='M')effects.push({runId,index,effect:{released:+['PAPER','DIGITAL'].includes(choice),
      closed:+choice.startsWith('STOP_'),pending:choice.startsWith('ASK_')?choice.slice(4):null}});
    if(finals.includes(p)){
      const proofs=[...'LRXY'].every(k=>seen.get(k+'/'+i).ok);
      gates.push({runId,index,result:!proofs?'RECHECK':ok?choice.replace('ASK_','DRAFT_'):'HOLD'});
    }
  }
  assert.deepEqual([seen.size,effects.length,gates.length],[1208,144,432]);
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
