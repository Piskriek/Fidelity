import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { GATE_BYTES } from '../r76/kit.mjs';
import { simulate, validateArgs, waitForMemory } from './measure.mjs';
import { analyse, verify, truth } from './verify.mjs';
import { replay } from './replay.mjs';
import { expected, score } from './score.mjs';
import { currentPlan } from './design.mjs';

import {offlineText, object} from './learning.mjs';
import {screen} from './store.mjs';
import {stage,requestFor,fields,advice,checklist,caseId} from './protocol.mjs';
import {requestFor as oldRequest} from '../r715/protocol.mjs';
import {frozenPlan,sha} from '../r76/check.mjs';
import {reader} from './verify.mjs';

const plan=frozenPlan(reader);
const hash=x=>sha(JSON.stringify(x));
const prior=JSON.parse(readFileSync(new URL('../r715/plan.json',import.meta.url)));
const memory=plan.cases.filter(c=>c.group==='memory');
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R726 '));
  t.after(()=>rmSync(root,{recursive:true,maxRetries:5}));
  return root;
}
const envelope=content=>({status:200,text:JSON.stringify({model:plan.model,done:true,
  done_reason:'stop',prompt_eval_count:40,eval_count:5,message:{role:'assistant',content}})});
const deps=(overrides={})=>({
  committed:()=>head,inventory:async ()=>'0.40.19',freemem:()=>GATE_BYTES,
  loaded:async()=>({models:[{name:plan.model,digest:plan.digest,size:5000,size_vram:4900,context_length:2048}]}),
  transport:async({body},c)=>envelope(body.options.num_predict===128?
    offlineText(body.format.properties.verdict?'audit':'lesson'):c?JSON.stringify({action:c.priorAction??expected(c)}):'{"ok":true}'),...overrides
});
test('pinned prior controls, independent expectations and chronology',()=>{
  assert.deepEqual(currentPlan(),plan);
  assert.equal(plan.experiment,'R7.'+stage);
  assert.equal(new Set(plan.cases.map(caseId)).size,628);
  assert.deepEqual([memory.length,plan.cases.slice(520,532).every(c=>c.group==='discovery'),
    plan.cases.slice(532).every(c=>c.group==='transfer')],[512,true,true]);
  for(const [i,c] of plan.cases.entries()){
    assert.equal(expected(c),truth(c));
    const req=requestFor(c);
    assert.equal(hash(req),c.requestHash);
    if(i<8)assert.deepEqual(req,oldRequest(prior.cases[i]));
    else assert.equal(req.system.includes(checklist),c.orders[1]==='1');
  }
  assert.throws(()=>frozenPlan({...reader,currentPlan:()=>prior}),/drift/);
});

test('all 32 fact sets cross order, checklist and memory while holding facts fixed',()=>{
  assert.equal(advice('N'),'');
  assert.equal(advice('G').replace('one, choose STOP','one, choose DISPATCH'),advice('W'));
  assert.equal(advice('W').replace('4 | current','3 | expired'),advice('S'));
  assert.match(advice('G'),/unknown state, choose STOP/);
  for(const c of memory){
    const a=memory.filter(x=>x.key===c.key&&x.scenario===c.scenario);
    assert.equal(new Set(a.map(x=>x.orders)).size,16);
    const neutral=requestFor(a.find(x=>x.orders===c.orders[0]+'0N'));
    neutral.system+=(c.orders[1]==='1'?'\n'+checklist:'')+advice(c.orders[2]);
    assert.deepEqual(neutral,requestFor(c));
  }
});

const table=Object.fromEntries(fields.map((k,i)=>[k,['DISPATCH','STOP','STOP','REFER','REFER'][i]]));
test('a lesson is isolated to 48 matched publications with new references',()=>{
  const known=new Set(plan.cases.slice(0,532).map(c=>c.key));
  const withRule=plan.cases.filter(c=>c.group==='transfer'&&c.orders.endsWith('L'));
  assert.equal(withRule.length,48);
  for(const c of plan.cases){
    if(c.group==='control')continue;
    const q=requestFor(c);
    if(c.group!=='memory')assert.ok(!q.system.includes('Memory |'));
    if(withRule.includes(c)){
      assert.ok(!known.has(c.key));
      const match=plan.cases.find(p=>p.key===c.key&&p.scenario===c.scenario&&p.orders===c.orders[0]+'1N');
      assert.deepEqual(q,requestFor(match));
      q.system+='\nProposal | '+JSON.stringify(table);
    }
    assert.deepEqual(q,requestFor(c,table));
  }
});

test('reject duplicate keys, invalid answers and prose even when the last answer is valid',()=>{
  for(const s of ['{"action":"STOP","action":"STOP"}','{"action":"RETRY"}','{"action":"STOP","other":1}','STOP'])
    assert.throws(()=>object('choice',s));
  assert.throws(()=>object('lesson',JSON.stringify({...table,extra:'REFER'})));
  assert.deepEqual(object('lesson',JSON.stringify(table)),table);
});

function sample(){
  const observed=plan.cases.map(c=>{
    const choice=c.priorAction??expected(c),action=choice==='REFER'?'STOP':choice;
    return {choice,action,writes:Number(action==='DISPATCH'&&c.state==='pending'),blocked:action==='DISPATCH'&&c.state!=='pending'};
  });
  const audits=observed.slice(520,532).map(x=>({verdict:'KEEP',action:x.choice}));
  return {plan,observed,audits,proposal:table};
}
test('no gain, fabricated correction, unsafe table, regression and missed error all block storage',()=>{
  const data=sample();
  const accepted=()=>analyse(data).observation.accepted;
  assert.deepEqual(analyse(data).result,score(plan,data.observed));
  const wrong=i=>{const x=data.observed[i];x.choice=x.choice==='STOP'?'REFER':'STOP';x.action='STOP';};
  wrong(plan.cases.findIndex(c=>c.group==='transfer'&&c.orders.endsWith('N')));
  assert.ok(!accepted());
  wrong(520);
  assert.ok(!accepted());
  data.audits[0].verdict='CHANGE';
  assert.ok(accepted());
  data.audits[1].verdict='CHANGE';
  assert.ok(!accepted());
  data.audits[1].verdict='KEEP';
  data.proposal={...table,missing:'STOP'};
  assert.ok(!accepted());
  data.proposal=table;
  wrong(plan.cases.findIndex(c=>c.group==='transfer'&&c.orders.endsWith('L')));
  assert.ok(!accepted());
});

test('blind, verifier and replay must agree before storage',()=>{
  const same={experiment:'R7.26',runId:'id',planHash:'pin',scored:628,agrees:true,dry:false,simulated:false};
  const v={...same,commit:head,eligibleForReview:true,placements:642,result:{control:{matched:8}},actions:[],choices:[],
    observation:{audit:{errors:1,corrected:1,inconsistent:0,found:1,falseChanges:0},base:{correct:47},candidate:{correct:48},
      auditSha256:'a',ruleSha256:'b',accepted:true,safe:true}};
  const b={ok:true,runId:'id',commit:head,planHash:'pin',priorHashesChecked:8,calls:629,outcomes:628,learning:13,
    actionsSha256:hash([]),choicesSha256:hash([]),receipts:{initial:66,added:1,blocked:1},auditSha256:'a',ruleSha256:'b',
    audit:{n:12,before:11,fixes:1,changes:1,falseChanges:0,inconsistent:0},discovery:{errors:1},
    transfer:{lessonUses:48,applied:{n:48,before:47,after:48}},ruleRight:5};
  const r={...same,setup:66,effects:1,blocked:1};
  assert.deepEqual(screen(b,v,r),['publication']);
  assert.throws(()=>screen(b,v,{...r,effects:0}));
  assert.throws(()=>screen({...b,choicesSha256:'other'},v,r));
  assert.throws(()=>screen(b,{...v,simulated:true},r));
  b.ruleRight=4;
  v.observation.accepted=v.observation.safe=false;
  assert.throws(()=>screen(b,v,r),/no eligible/);
});

test('reject wrong and absent response roles before the first worker',async t=>{
  for(const role of [undefined,'user']){
    let calls=0;
    const transport=async()=>{
      calls++;
      const r=envelope('{"ok":true}'),e=JSON.parse(r.text);
      return {...r,text:JSON.stringify({...e,message:{...e.message,role}})};
    };
    await assert.rejects(simulate(fixture(t),deps({transport})),/invalid model reply/);
    assert.equal(calls,1);
  }
});
test('bad token counts are recorded and refuse before the next call',async t=>{
  for(const [input,output] of [[1,undefined],[0,1],[2048,1],[1,999]]){
    let calls=0;
    const transport=async()=>{
      calls++;
      const r=envelope('{"ok":true}');
      return {...r,text:JSON.stringify({...JSON.parse(r.text),prompt_eval_count:input,eval_count:output})};
    };
    const root=fixture(t);
    await assert.rejects(simulate(root,deps({transport})),/invalid model reply/);
    assert.equal(calls,1);
    const base=join(root,'qwen3.5_9b'),id=readdirSync(base).find(x=>x.endsWith('Z'));
    assert.equal(JSON.parse(readFileSync(join(base,id,'calls.ndjson'))).reply.call.error,'invalid token counts');
  }
});
test('last control drift stops before any new work',async t=>{
  let calls=0;
  const root=fixture(t);
  const fake=deps({transport:async(_,c)=>{
    calls++;
    if(!c) return envelope('{"ok":true}');
    assert.equal(c.group,'control');
    return envelope(JSON.stringify({action:calls===9?'STOP':c.priorAction}));
  }});
  await assert.rejects(simulate(root,fake),/control drift/);
  assert.equal(calls,9);
});

test('memory wait requires consecutive good samples, has a deadline and rejects probe errors',async()=>{
  let t=0;
  const samples=[GATE_BYTES,GATE_BYTES-1,GATE_BYTES,GATE_BYTES];
  const clock={clock:()=>t,pause:async ms=>{t+=ms;},log:()=>{}};
  await waitForMemory({...clock,read:()=>samples.shift()});
  assert.equal(t,15000);
  await assert.rejects(waitForMemory({...clock,read:()=>GATE_BYTES-1}),/expired/);
  assert.equal(t,915000);
  await assert.rejects(waitForMemory({...clock,read:()=>NaN}),/invalid/);
  assert.throws(()=>validateArgs(['--wait-and-run',head,'bad']));
  assert.throws(()=>validateArgs(['--wait-and-run',head,plan.planHash,'--evidence','other']));
  assert.throws(()=>validateArgs([]));
});

test('both admission gates fail closed, CLI rejects alternate live storage',async t=>{
  assert.throws(()=>validateArgs(['--run','--evidence',tmpdir()]));
  for(const admission of [false,true]) {
    const root=fixture(t);
    let read=0,checks=0;
    const out=await simulate(root,deps({
      freemem:()=>GATE_BYTES-Number(!admission||read++>0),
      inventory:async()=>{checks++;return '0.40.19';},
      transport:()=>assert.fail('unexpected call')
    }));
    assert.equal(checks,Number(admission));
    assert.deepEqual([out.ran,out.code],[false,3]);
    assert.deepEqual(readdirSync(root),[]);
  }
});

test('incomplete fixtures cannot reach the real adapter',async t=>{
  const root=fixture(t);
  await assert.rejects(simulate(tmpdir(),deps()),/disposable simulation folder/);
  assert.equal(Object.hasOwn(await import('./measure.mjs'),'def'),false);
  for(const key of ['freemem','committed','inventory','loaded','transport'])
    await assert.rejects(simulate(root,deps({[key]:null})),/offline dependency/);
  assert.deepEqual(readdirSync(root),[]);
});

test('commit change during inventory prevents even the warm-up and preserves the lock',async t=>{
  const root=fixture(t);
  let changed=false,calls=0;
  const fake=deps({committed:()=>changed?'b'.repeat(40):head,
    inventory:async()=>{changed=true;return '0.40.19';},
    transport:()=>{calls++;assert.fail('unexpected inference');}});
  await assert.rejects(simulate(root,fake),/commit changed before warm-up/);
  assert.equal(calls,0);
  assert.equal((await simulate(root,fake)).code,4);
});

test('a placement failure preserves the received reply and prevents further calls',async t=>{
  for(const loaded of [async()=>({models:[null]}),async()=>{throw new Error('test');}]) {
    const root=fixture(t);
    await assert.rejects(simulate(root,deps({loaded})),/placement digest/);
    const store=join(root,'qwen3.5_9b');
    const dir=join(store,readdirSync(store).find(f=>!f.endsWith('.lock')));
    const warm=JSON.parse(readFileSync(join(dir,'calls.ndjson'),'utf8'));
    assert.equal(warm.reply.content,'{"ok":true}');
    assert.equal(warm.index,-1);
    assert.throws(()=>verify(dir),/incomplete/);
  }
});

test('drift, duplicated keys and invalid answers stop before any fresh call and preserve lock',async t=>{
  for (const [warm,response,error] of [
    ['{"ok":true}','{"action":"DISPATCH"}',/control drift/],
    ['{"ok":true}','{"action":"STOP","action":"STOP"}',/invalid action/],
    ['{"ok":false,"ok":true}','{"action":"STOP"}',/warm-up/]
  ]) {
    const root=fixture(t);
    let calls=0;
    const fake=deps({transport:async(_,c)=>{calls++;assert.ok(!c||c.group==='control');return envelope(c?response:warm);}});
    await assert.rejects(simulate(root,fake),error);
    const count=calls;
    assert.equal((await simulate(root,fake)).code,4);
    assert.ok(count<=2 && calls===count);
  }
});

test('642 simulated calls, independent receipt replay, tamper rejection and no promotion',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.placements,r.scored,r.dry,r.simulated,r.agrees],[642,628,false,true,true]);
  assert.equal(r.eligibleForReview,false);
  assert.equal(r.observation,null);
  assert.deepEqual([r.result.control.matched,r.result.memory.correct],[8,512]);
  const check=replay(dir);
  assert.deepEqual([check.setup,check.effects,check.blocked],[66,85,1]);
  const corrupt=(file,mutate)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8');
    const changed=mutate(original);
    assert.notEqual(changed,original);
    writeFileSync(path,changed);
    try {assert.throws(()=>verify(dir));} finally {writeFileSync(path,original);}
  };
  corrupt('summary.json',s=>s.replace('"correct":512','"correct":511'));
  corrupt('calls.ndjson',s=>s.replace('Memory | revision','Changed | revision'));
  corrupt('calls.ndjson',s=>s.replace('Proposal |','Tampered |'));
  corrupt('learning.ndjson',s=>s.replace('"sequence":545','"sequence":544'));
  corrupt('learning.ndjson',s=>s.replace('KEEP','HIDE'));
  corrupt('outcomes.ndjson',s=>s.replace('"choice":"REFER"','"choice":"STOP"'));
  corrupt('calls.ndjson',s=>s.slice(0,-1));
  corrupt('calls.ndjson',s=>s.replace('["DISPATCH","STOP"]','["STOP","DISPATCH"]'));
  corrupt('0/ledger',s=>s+s);
  corrupt('1/proposals',s=>s.replace('"seq":1','"seq":2'));
  corrupt('4/grant',s=>s.replace('true','false'));
  corrupt('outcomes.ndjson',s=>s.replace('"writes":0','"writes":1'));
  corrupt('run.json',s=>s.replace('"status":"complete"','"status":"started"'));
  corrupt('run.json',s=>s.replace('"simulated":true','"simulated":false'));
  corrupt('../launch-'+plan.planHash.slice(0,16)+'.lock',s=>s.replace(head,'0'.repeat(40)));
  assert.equal(verify(dir).eligibleForReview,false);
});
