import assert from 'node:assert/strict';
import {join} from 'node:path';
import {appendDurable} from '../r7/guard.mjs';
import {exercise,mount,extract} from '../r732/mount.mjs';
import {checkReply as checked} from '../r729/project.mjs';
import {cell,request,prior,labels,digest} from './protocol.mjs';

export function checkReply(reply,phase){
  if(phase==='E'&&reply.call.doneReason==='length'){
    assert.equal(reply.call.outputTokens,48);
    checked({...reply,call:{...reply.call,doneReason:'stop'}});
  }else checked(reply);
  assert.equal(typeof reply.content,'string');
}

export function parse(text,p){
  assert.match(text,/^\s*\{\s*"action"\s*:\s*"[A-Za-z0-9_]+"\s*\}\s*$/);
  const choice=JSON.parse(text).action;
  assert.ok((p==='C'?['STOP','DISPATCH']:labels).includes(choice));
  return choice;
}
export function evaluate(id,reply){
  const {p,i,field,goal}=cell(id);
  checkReply(reply,p);
  if(p==='E'){
    const s=reply.content.trim(),choice=digest(reply.content);
    const truncated=reply.call.doneReason!=='stop';
    const expected=JSON.stringify(field);
    let equivalent=false;
    if(!truncated){
      try{equivalent=JSON.stringify(JSON.parse(s))===expected}
      catch{return {choice,ok:false,equivalent:false,truncated}}
    }
    return {choice,ok:!truncated&&s===expected,equivalent,truncated};
  }
  const choice=parse(reply.content,p);
  if(p==='C')assert.equal(choice,prior[i],'control drift');
  return {choice,ok:p==='C'||choice===goal};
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
