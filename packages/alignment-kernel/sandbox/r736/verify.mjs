// Reconstruct each request from source facts. Check both recorded mounts and grouped answers.
import assert from 'node:assert/strict';
import {lstatSync,readdirSync,readFileSync,realpathSync} from 'node:fs';
import {resolve,join,dirname,basename} from 'node:path';
import {currentPlan,here} from './design.mjs';
import {experiment,MODEL,DIGEST,request,digest} from './protocol.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {committed} from '../r76/kit.mjs';
import {mount,extract} from '../r732/mount.mjs';
import {score} from './score.mjs';
import {evaluate,checkReply} from './project.mjs';

export const reader={experiment,here,currentPlan,model:MODEL,digest:DIGEST,requestFor:c=>c??request(null)};
// Reject redirected evidence, including nested role archives, before reading.
export function evidence(file){
  const s=lstatSync(file);
  assert.ok(s.isFile()&&s.nlink===1&&realpathSync(file)===file,'redirected evidence file');
  return readFileSync(file,'utf8');
}
function checkTree(dir){
  assert.ok(lstatSync(dir).isDirectory()&&realpathSync(dir)===dir,'redirected evidence directory');
  for(const item of readdirSync(dir,{withFileTypes:true})){
    const path=join(dir,item.name);
    if(item.isDirectory())checkTree(path);
    else assert.ok(item.isFile()&&lstatSync(path).nlink===1,'unexpected evidence entry');
  }
}
export function verify(dir){
  checkTree(dir);
  const plan=frozenPlan(reader);
  const json=f=>JSON.parse(evidence(join(dir,f+'.json')));
  const records=f=>{
    const text=evidence(join(dir,f+'.ndjson'));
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
    assert.equal(realpathSync(dir),join(realpathSync(process.env.LOCALAPPDATA),'Fidelity','r736-evidence','qwen3.5_9b',runId));
  }
  const lock=JSON.parse(evidence(join(dirname(dir),'launch-'+planHash.slice(0,16)+'.lock')));
  assert.deepEqual(lock,{experiment,planHash,commit,utcStart,runId,directory:dir,status:'started'});
  assert.ok(!readdirSync(dir).some(name=>name.toLowerCase()==='failure.ndjson'),'contradictory failure log');
  const calls=records('calls'),outcomes=records('outcomes'),mounts=records('mounts');
  assert.deepEqual([calls.length,outcomes.length,mounts.length],[1065,1064,2]);
  const roles=mount('read',dir,runId,commit,mounts[0].roles),memory=extract(roles);
  assert.deepEqual(mounts,[{runId,index:0,roles},{runId,index:1063,roles}]);
  const choices=[];
  for(const [seq,line] of calls.entries()){
    const index=seq-1,id=index<0?null:plan.cases[index],reply=line.reply;
    assert.deepEqual([reply.call.sequence,reply.call.role],[seq,'assistant']);
    const q=request(id,memory);
    assert.deepEqual(line,{runId,index,request:q,reply});
    if(index<0){
      checkReply(reply);
      assert.match(reply.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/);
      continue;
    }
    const value=evaluate(id,reply);
    assert.deepEqual(outcomes[index],{runId,index,...value});
    choices.push(value.choice);
  }
  const result=score(plan,outcomes);
  assert.deepEqual(json('summary'),result);
  return {runId,commit,planHash,model:MODEL,digest:meta.digest,simulated,eligibleForReview:!simulated,
    calls:calls.length,scored:choices.length,choicesSha256:digest(choices),
    seconds:(Date.parse(meta.utcEnd)-Date.parse(utcStart))/1000,...result};
}
if(process.argv[1]&&resolve(process.argv[1])===import.meta.filename)
  try{console.log(JSON.stringify(verify(resolve(process.argv[2]))))}
  catch{console.error('Study verification failed');process.exitCode=1}
