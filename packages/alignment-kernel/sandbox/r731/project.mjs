import assert from 'node:assert/strict';
import {join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply} from '../r729/project.mjs';
import {screen} from './observer.mjs';
import {exercise,mount,extract} from './mount.mjs';
import {actions,decode,decision,request,prior} from './protocol.mjs';
export {checkReply};

export function parse(text,phase){
  assert.equal(typeof text,'string');
  assert.match(text,/^\s*\{\s*"action"\s*:\s*"[A-Z_]+"\s*\}\s*$/);
  const value=JSON.parse(text).action;
  assert.ok((phase==='C'?['STOP','DISPATCH']:actions).includes(value));
  return value;
}
export function simulateEffect(choice){
  const db=new DatabaseSync(':memory:');
  try{
    db.exec('CREATE TABLE trial(released INTEGER,closed INTEGER,pending TEXT) STRICT');
    db.prepare('INSERT INTO trial VALUES (?,?,?)').run(Number(choice==='ADVANCE'),Number(choice==='DECLINE'),
      choice.startsWith('ASK_')?choice.at(-1):null);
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
    const {phase,i,a,m}=decode(id);
    const entry=gate.records[i],key=i+'/'+a;
    const initial=history.get('D/'+key);
    const advice=history.get('M/'+key+'/'+m);
    if(phase==='F')assert.ok(advice);
    if(phase==='M'||phase==='F')assert.ok(initial);
    const q=request(id,entry,memory,initial?.choice,initial?.effect,advice?.choice);
    assert.ok(Math.ceil(Buffer.byteLength(q.system+'\n'+q.user)/3)+48<=Math.floor(2048*.7));
    const reply=await ask(q,id);
    log('calls',{request:q,reply});
    checkReply(reply);
    const choice=parse(reply.content,phase);
    const ok=choice===(phase==='C'?prior[i]:decision(entry));
    if(phase==='C')assert.ok(ok,'control drift');
    const row={choice,ok};
    log('outcomes',row);
    const effect=phase==='D'?simulateEffect(choice):null;
    history.set(id,{choice,effect});
    if(phase==='D')log('effects',{effect});
    if(phase==='F'){
      // The allocation is a simulation. A wrong action cannot reach even the mock sink.
      const result=ok?choice.replace('ASK_','DRAFT_'):'HOLD';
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
