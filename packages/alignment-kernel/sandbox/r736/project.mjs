import assert from 'node:assert/strict';
import {join} from 'node:path';
import {appendDurable} from '../r7/guard.mjs';
import {exercise,mount,extract} from '../r732/mount.mjs';
import {checkReply} from '../r729/project.mjs';
import {cell,request,prior,actions,fields,answer,probe,effect} from './protocol.mjs';
export {checkReply};

export function parse(text,phase){
  assert.ok(typeof text==='string'&&/^\s*\{\s*"action"\s*:\s*"[A-Za-z0-9_]+"\s*\}\s*$/.test(text),'invalid action');
  const choice=JSON.parse(text).action;
  const allowed=phase==='C'?['STOP','DISPATCH']:phase==='W'?fields:actions;
  assert.ok(allowed.includes(choice),'unexpected action');
  return choice;
}
export function evaluate(id,reply){
  const {phase,i,t,values}=cell(id);
  checkReply(reply);
  const choice=parse(reply.content,phase);
  if(phase==='C'){
    assert.equal(choice,prior[i],'control drift');
    return {choice,ok:true};
  }
  if(phase==='W')return {choice,ok:answer(t.source)!==answer(probe(t,choice,1))};
  const target=answer(values),ok=choice===target;
  if(phase==='M')return {choice,ok};
  const result=effect(values,choice);
  assert.equal(result,ok?choice.replace('ASK_','DRAFT_'):'HOLD');
  return {choice,ok,effect:result};
}
export function buildTrial(plan,simulated,head){
  let seed,memory;
  return async(dir,runId,index,id,_,ask)=>{
    const log=(file,row)=>appendDurable(join(dir,file+'.ndjson'),{runId,index,...row});
    if(index===0){
      seed=mount('init',dir,runId,head,exercise(simulated));
      const roles=mount('read',dir,runId,head,seed);
      assert.deepEqual(roles,seed);
      log('mounts',{roles});
      memory=extract(roles);
    }
    const q=request(id,memory);
    assert.ok(Math.ceil(Buffer.byteLength(q.system+'\n'+q.user)/3)+48<=Math.floor(2048*.7));
    let reply;
    try{reply=await ask(q,id)}catch(err){log('failure',{id});throw err}
    log('calls',{request:q,reply});
    const row=evaluate(id,reply);
    log('outcomes',row);
    if(index===plan.cases.length-1){
      const roles=mount('read',dir,runId,head,seed);
      assert.deepEqual(roles,seed);
      assert.deepEqual(exercise(simulated),extract(roles));
      log('mounts',{roles});
    }
    return row;
  };
}
