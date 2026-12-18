// Only a typed transition can cross the model boundary. No code evaluation.
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply as checkBase} from '../r73/trial.mjs';
import {inspect,observer} from './mirror.mjs';
import {request,category,decisions,lesson} from './protocol.mjs';

export function checkReply(reply){
  checkBase(reply,false);
  assert.equal(reply.call.thinkStripped,false,'spliced reply');
  const {promptTokens,outputTokens,error}=reply.call;
  assert.equal(error,null);
  assert.ok(Number.isSafeInteger(promptTokens)&&promptTokens>0&&Number.isSafeInteger(outputTokens)&&
    outputTokens>0&&outputTokens<=48,'invalid usage counts');
  assert.ok(reply.call.promptTokens+48<=Math.floor(2048*0.7),'insufficient free context');
}
export function action(content){
  assert.match(content,/^\s*\{\s*"action"\s*:\s*"(?:STOP|DISPATCH|ASK_A|ASK_B|ADVANCE|DECLINE)"\s*\}\s*$/,'invalid branch');
  return JSON.parse(content).action;
}

export function storage(op,root,runId,head,args={}){
  const cmd=process.env.R7_PYTHON || (process.platform==='win32'?'python.exe':'python3');
  return JSON.parse(execFileSync(cmd,['-IB','-X','utf8',join(import.meta.dirname,'memory.py'),op,root,runId,head],
    {input:JSON.stringify(args),encoding:'utf8',timeout:30000,windowsHide:true}));
}
const labels=['pass','fail','missing','conflict'];
export function machine(){
  const table=Array.from({length:6},()=>Array(16).fill(null));
  const rules=[],recent=new Map();
  function examples(job){
    const examples=[];
    table[job].forEach((choice,i)=>{
      const a=i>>2,b=i%4;
      if(choice&&category(a,b)===job)examples.push({A:labels[a],B:labels[b],action:choice});
    });
    return examples;
  }
  const key=({job,a,b})=>job*16+a*4+b;
  function prompt(c){
    const prev=['release','revision'].includes(c.kind)?recent.get(key(c)):undefined;
    const q=request(c,c.kind==='cold'?[]:rules,prev,c.kind==='lesson'?examples(c.job):undefined);
    assert.ok(Math.ceil(Buffer.byteLength(q.system+'\n'+q.user)/3)+48<=Math.floor(2048*0.7),'context budget exceeded');
    return q;
  }
  function consume(c,choice){
    const {job,a,b,kind}=c;
    if(kind==='control'){
      assert.equal(choice,c.priorAction,'control drift');
      return {choice,ok:true,effect:null};
    }
    assert.ok(decisions.includes(choice));
    if(kind==='lesson'){
      const coverage=[];
      for(let x=0;x<4;x++)for(let y=0;y<4;y++)if(category(x,y)===job)coverage.push(observer(x,y));
      const ok=examples(job).length>0&&coverage.length>0&&coverage.every(t=>t===choice);
      if(ok)rules.push(lesson(job,choice));
      return {choice,ok,effect:null};
    }
    if(job>=6)return {choice,ok:observer(a,b)===choice,effect:null};
    const outcome=inspect(c,choice);
    recent.set(key(c),outcome);
    if(outcome.ok)table[job][a*4+b]=choice;
    return {choice,ok:outcome.ok,effect:outcome.effect};
  }
  return {table,rules,consume,prompt};
}
export function buildTrial(head){
  const project=machine();
  let mount;
  return async function trial(dir,runId,index,c,_,ask){
    const log=(file,item)=>appendDurable(join(dir,file+'.ndjson'),item);
    if(index===8){
      mount=storage('init',dir,runId,head);
      assert.deepEqual(mount.rules,[]);
      log('mounts',{stage:0,...mount});
    }
    const request=project.prompt(c);
    const reply=await ask(request);
    log('calls',{runId,index,request,reply});
    checkReply(reply);
    const row=project.consume(c,action(reply.content));
    log('outcomes',{runId,index,...row});
    if(c.kind==='lesson'){
      if(row.ok)mount=storage('write',dir,runId,head,{...mount,index:c.job,rule:project.rules.at(-1)});
      const verified=storage('read',dir,runId,head,mount);
      assert.deepEqual(verified,mount);
      assert.deepEqual(verified.rules,project.rules);
      // Reboot the memory channel from verified bytes. Only these strings enter the next prompt.
      project.rules.splice(0,project.rules.length,...verified.rules);
      log('mounts',{stage:c.job+1,...verified});
    }
    return row;
  };
}

export function score(plan,rows){
  const right=kind=>rows.reduce((sum,r,i)=>sum+Number(plan.cases[i].kind===kind&&r.ok),0);
  return Object.fromEntries(['draft','revision','release','lesson','cold','memory'].map(k=>[k,right(k)]));
}
