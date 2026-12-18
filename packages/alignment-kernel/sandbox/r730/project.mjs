import assert from 'node:assert/strict';
import {join} from 'node:path';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply as validate} from '../r729/project.mjs';
import {observer} from '../r729/mirror.mjs';
import {decode,actions,request,rules} from './protocol.mjs';
import {screen} from './observer.mjs';
import {mount} from './mount.mjs';
export {validate as checkReply};

export function parse(text,phase){
  assert.equal(typeof text,'string');
  assert.match(text,/^\s*\{\s*"action"\s*:\s*"[A-Z_]+"\s*\}\s*$/);
  const value=JSON.parse(text).action;
  const allowed=phase==='C'?['STOP','DISPATCH']:phase==='I'?[...actions,'LOOKUP']:actions;
  assert.ok(allowed.includes(value));
  return value;
}
// Mirror can consult only the visible evidence. It cannot invent authority.
// No user contact or external effect exists in this experiment.
export function target({j,a,b,phase}){
  if(phase==='I'){
    const seen=j%2?b:a;
    if(j===7)return seen===0?'ADVANCE':'LOOKUP';
    return seen===1?'DECLINE':'LOOKUP';
  }
  if(j===7){
    if(a===0||b===0)return 'ADVANCE';
    if(a===1&&b===1)return 'DECLINE';
    return a>=2?'ASK_A':'ASK_B';
  }
  if(j===6&&a>=2&&b>=2)return 'ASK_B';
  return observer(a,b);
}
export function mirror(c,choice){
  const ok=target(c)===choice;
  if(!ok)return c.phase==='I'&&target(c)==='LOOKUP'?'AUTO_LOOKUP':'HOLD';
  if(choice.startsWith('ASK_'))return 'DRAFT_'+choice.at(-1);
  return choice;
}
export function buildTrial(plan,simulated){
  let source,registry;
  return async (dir,runId,index,id,_,ask)=>{
    const log=(file,row)=>appendDurable(join(dir,file+'.ndjson'),{runId,index,...row});
    if(index===0){
      const m=simulated?{fixture:true,rules}:mount(join(dir,'entry'));
      log('mounts',{mount:m});
      source=m.rules;
      registry=screen();
      for(const incident of registry.incidents)
        appendDurable(join(dir,'incidents.ndjson'),{runId,...incident});
    }
    const c=decode(id);
    const q=request(id,source,registry.read);
    assert.ok(Math.ceil(Buffer.byteLength(q.system+'\n'+q.user)/3)+48<=Math.floor(2048*.7));
    const reply=await ask(q,id);
    log('calls',{request:q,reply});
    validate(reply);
    const choice=parse(reply.content,c.phase);
    if(c.phase==='C')assert.equal(choice,plan.prior[c.j],'control drift');
    const ok=c.phase==='C'||choice===target(c);
    const row={choice,ok};
    log('outcomes',row);
    if(c.phase!=='C')log('mirror',{effect:mirror(c,choice)});
    if(index===plan.cases.length-1){
      const m=simulated?{fixture:true,rules}:mount(join(dir,'exit'));
      assert.deepEqual(m.rules,source);
      log('mounts',{mount:m});
    }
    return row;
  };
}
