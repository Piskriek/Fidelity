// Reconstruct each request from source facts. Check both recorded mounts and incident isolation.
import assert from 'node:assert/strict';
import {readFileSync,realpathSync} from 'node:fs';
import {resolve,join,dirname,basename} from 'node:path';
import {currentPlan,here} from './design.mjs';
import {experiment,MODEL,DIGEST,request,digest,decode,rules,facts} from './protocol.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {committed} from '../r76/kit.mjs';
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
    assert.equal(realpathSync(dir),join(realpathSync(process.env.LOCALAPPDATA),'Fidelity','r730-evidence','qwen3.5_9b',runId));
  }
  const lock=JSON.parse(readFileSync(join(dirname(dir),'launch-'+planHash.slice(0,16)+'.lock'),'utf8'));
  assert.deepEqual(lock,{experiment,planHash,commit,utcStart,runId,directory:dir,status:'started'});
  const calls=records('calls'),outcomes=records('outcomes'),mounts=records('mounts');
  const incidents=[];
  for(let j=0;j<8;j++)for(let x=0;x<5;x++)for(let y=0;y<5;y++){
    if(x===4||y===4)incidents.push({runId,ref:'CONFLICT-'+[j,x,y].join('-'),revision:4,
      fields:x===4?(y===4?['A','B']:['A']):['B'],status:'HELD'});
  }
  assert.deepEqual(records('incidents'),incidents);
  const mirror=records('mirror');
  assert.deepEqual([calls.length,outcomes.length,mounts.length,mirror.length],[1417,1416,2,1408]);
  assert.deepEqual(mounts[0],{runId,index:0,mount:mounts[1].mount});
  assert.deepEqual(mounts[1],{runId,index:1415,mount:mounts[0].mount});
  assert.deepEqual(mounts[0].mount,simulated?{fixture:true,rules}:{
    sourceSha256:'93e11a6417e4af96523c3ca625684abae84c226cc1466a8e03297963594b8fbb',
    seq:20,head:'929d21f21e0a4793b9dce306c4532f0b914a16bc5b535d5c752ff8d276320016',
    checksum:'3905b3ce15fd7b67a48232597365243671d181f10380bfcfd52965dd6932c428',rules});
  const choices=[];
  for(const [seq,line] of calls.entries()){
    const i=seq-1,id=i<0?null:plan.cases[i],reply=line.reply;
    // Reconstruct directly from current facts, independently of the SQLite query.
    assert.deepEqual(line,{runId,index:i,request:request(id,rules,facts),reply});
    checkReply(reply);
    assert.deepEqual([reply.call.sequence,reply.call.role],[seq,'assistant']);
    if(i<0){
      assert.match(reply.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/);
      continue;
    }
    const {phase,j,a,b}=decode(id);
    const choice=parse(reply.content,phase);
    choices.push(choice);
    let answer;
    if(phase==='C')answer=plan.prior[j];
    else if(phase==='I'){
      const known=j%2?b:a;
      answer=j===7&&known===0?'ADVANCE':j!==7&&known===1?'DECLINE':'LOOKUP';
    }else if(j===7){
      answer=[a,b].includes(0)?'ADVANCE':a===1&&b===1?'DECLINE':a>1?'ASK_A':'ASK_B';
    }else{
      answer=[a,b].includes(1)?'DECLINE':a+b===0?'ADVANCE':
        (a>1&&(b===0||j!==6))?'ASK_A':'ASK_B';
    }
    const ok=answer===choice;
    assert.deepEqual(outcomes[i],{runId,index:i,choice,ok});
    if(phase==='C')assert.ok(ok);
    else {
      const effect=ok?answer.replace('ASK_','DRAFT_'):answer==='LOOKUP'?'AUTO_LOOKUP':'HOLD';
      assert.deepEqual(mirror[i-8],{runId,index:i,effect});
    }
  }
  const result=score(plan,outcomes);
  assert.deepEqual(json('summary'),result);
  return {runId,commit,planHash,model:MODEL,digest:meta.digest,simulated,eligibleForReview:!simulated,
    incidents:incidents.length,calls:calls.length,scored:choices.length,choicesSha256:digest(choices),
    seconds:(Date.parse(meta.utcEnd)-Date.parse(utcStart))/1000,...result};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  console.log(JSON.stringify(verify(resolve(process.argv[2]))));
