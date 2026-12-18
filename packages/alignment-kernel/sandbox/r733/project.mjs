import assert from 'node:assert/strict';
import {join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply} from '../r729/project.mjs';
import {screen,guard} from './observer.mjs';
import {exercise,mount,extract} from '../r732/mount.mjs';
import {options,finals,decode,target,request,prior} from './protocol.mjs';
export {checkReply};

export function parse(text,phase,record){
  assert.equal(typeof text,'string');
  assert.match(text,/^\s*\{\s*"action"\s*:\s*"[A-Za-z0-9_]+"\s*\}\s*$/);
  const value=JSON.parse(text).action;
  assert.ok(options(phase,record).includes(value));
  return value;
}
export function simulateEffect(choice){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE trial(released INTEGER,closed INTEGER,pending TEXT) STRICT');
    db.prepare('INSERT INTO trial VALUES (?,?,?)').run(Number(['DIGITAL','PAPER'].includes(choice)),Number(choice.startsWith('STOP_')),
      choice.startsWith('ASK_')?choice.slice(4):null);
    return {...db.prepare('SELECT * FROM trial').get()};
  }finally{db.close()}
}
export function buildTrial(plan,simulated,head){
  const history=new Map();
  let memory,gate,seed;
  return async(dir,runId,index,id,_,ask)=>{
    const log=(file,row)=>appendDurable(join(dir,file+'.ndjson'),{runId,index,...row});
    if(index===0){
      seed=mount('init',dir,runId,head,exercise(simulated));
      const reloaded=mount('read',dir,runId,head,seed);
      assert.deepEqual(reloaded,seed);
      log('mounts',{roles:reloaded});
      memory=extract(reloaded);
      gate=screen(memory.observer);
      log('observer',{incidents:gate.incidents,audit:gate.audit});
    }
    const {phase,i}=decode(id);
    const entry=gate.records[i];
    const q=request(id,entry,memory,history);
    assert.ok(Math.ceil(Buffer.byteLength(q.system+'\n'+q.user)/3)+48<=Math.floor(2048*.7));
    const reply=await ask(q,id);
    log('calls',{request:q,reply});
    checkReply(reply);
    const choice=parse(reply.content,phase,entry);
    const ok=choice===(phase==='C'?prior[i]:target(phase,entry));
    if(phase==='C')assert.ok(ok,'control drift');
    const row={choice,ok};
    log('outcomes',row);
    const effect=phase==='D'?simulateEffect(choice):null;
    history.set(id,{choice,effect});
    if(phase==='D')log('effects',{effect});
    if(finals.includes(phase)){
      // The allocation is a simulation. A wrong action cannot reach even the mock sink.
      const proofs=Object.fromEntries([...'LRXY'].map(k=>[k,history.get(k+'/'+i).choice]));
      const result=guard(entry,proofs,choice);
      log('gate',{result});
    }
    if(index===plan.cases.length-1){
      const roles=mount('read',dir,runId,head,seed);
      assert.deepEqual(roles,seed);
      assert.deepEqual(exercise(simulated),extract(roles));
      log('mounts',{roles});
    }
    return row;
  };
}
