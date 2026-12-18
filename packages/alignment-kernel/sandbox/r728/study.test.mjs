import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync, symlinkSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { GATE_BYTES } from '../r76/kit.mjs';
import { simulate, validateArgs, waitForMemory } from './measure.mjs';
import { verify, truth } from './verify.mjs';
import { replay } from './replay.mjs';
import { expected } from '../r727/score.mjs';
import { currentPlan } from './design.mjs';

import {offline, object,id} from './roles.mjs';
import {inspect} from '../r727/help.mjs';
import {stage,requestFor,reviews,reminder,advice,checklist,caseId} from './protocol.mjs';
import {requestFor as oldRequest} from '../r715/protocol.mjs';
import {frozenPlan,sha} from '../r76/check.mjs';
import {simulateWorlds} from './mirror.mjs';
import {reader} from './verify.mjs';

const plan=frozenPlan(reader);
const hash=x=>sha(JSON.stringify(x));
const prior=JSON.parse(readFileSync(new URL('../r715/plan.json',import.meta.url)));
const memory=plan.cases.filter(c=>c.group==='memory');
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R728 '));
  t.after(()=>rmSync(root,{recursive:true,maxRetries:5}));
  return root;
}
const envelope=content=>({status:200,text:JSON.stringify({model:plan.model,done:true,
  done_reason:'stop',prompt_eval_count:40,eval_count:5,message:{role:'assistant',content}})});
const deps=(overrides={})=>({
  committed:()=>head,inventory:async ()=>'0.40.19',freemem:()=>GATE_BYTES,
  loaded:async()=>({models:[{name:plan.model,digest:plan.digest,size:5000,size_vram:4900,context_length:2048}]}),
  transport:async({body},c)=>envelope(body.format?.properties?.dispatch?offline.mirror:
    body.format?.properties?.advice?offline.observer:c?JSON.stringify({action:c.priorAction??expected(c)}):'{"ok":true}'),...overrides
});
test('pins, historical controls and derived truth',()=>{
  assert.deepEqual(currentPlan(),plan);
  assert.equal(plan.experiment,'R7.'+stage);
  assert.equal(new Set(plan.cases.map(caseId)).size,136);
  assert.equal(memory.length,128);
  for(const [i,c] of plan.cases.entries()){
    const q=requestFor(c);
    assert.equal(expected(c),truth(c));
    assert.equal(hash(q),c.requestHash);
    if(i<8)assert.deepEqual(q,oldRequest(prior.cases[i]));
    else {
      assert.equal(q.system.includes(checklist+'\n'+reminder+advice),c.orders[1]!=='A');
      assert.ok(!q.system.includes('Fact check |'));
    }
  }
  assert.throws(()=>frozenPlan({...reader,currentPlan:()=>prior}),/drift/);
});

test('balanced blocks, identical B/C/D bases, blind reviews and isolated advice',()=>{
  assert.equal(plan.reviews.length,32);
  assert.equal(new Set(plan.reviews.map(id)).size,32);
  for(const [i,x] of plan.reviews.entries()){
    const group=memory.slice(i*4,i*4+4);
    assert.ok(group.every(c=>id(c)===id(x)));
    assert.match(group.map(c=>c.orders[1]).join(''),/^(AB|BA)(CD|DC)$/);
    const [a,b,c,d]=[...group].sort((a,b)=>a.orders.localeCompare(b.orders));
    const plain=requestFor(a);
    plain.system+='\n'+checklist+'\n'+reminder+advice;
    for(const item of [b,c,d])assert.deepEqual(requestFor(item),plain);
    const {mirror,observer,branches}=reviews(a);
    assert.equal(hash(mirror),x.mirror);
    assert.equal(hash(observer),x.observer);
    assert.equal(mirror.user,observer.user);
    assert.deepEqual(Object.keys(JSON.parse(mirror.user)),['reference','facts','branches']);
    for(const q of [mirror,observer])assert.doesNotMatch(JSON.stringify(q),/proposal|scenario|Memory|score|choice|priorAction/);
    const fb={proposal:'STOP',branches,mirror:'MIXED',observer:'DISPATCH'};
    const q=requestFor(c,fb);
    assert.doesNotMatch(q.system,/Observer/);
    q.system+='\nObserver | DISPATCH';
    assert.deepEqual(requestFor(d,fb),q);
    assert.throws(()=>requestFor(b,fb));
  }
  for(const [i,arm] of [[0,'A'],[2,'C']])assert.equal(memory.filter((c,j)=>j%4===i&&c.orders[1]===arm).length,16);
  assert.equal(memory.filter(c=>c.orders.startsWith('D')).length,64);
});

test('fresh SQLite forks preserve signed constraints and distinguish an inquiry from a refusal',()=>{
  const run=f=>simulateWorlds('LK-4826',f);
  assert.equal(run([]).length,4);
  assert.throws(()=>run(['Completions: 2']));
  assert.deepEqual(run(['Completions: 0','Completions: 0']),run(['Completions: 0']));
  let n=0;
  for(const c of memory.filter(c=>c.orders[1]==='B')){
    const rows=run(c.facts);
    assert.deepEqual(rows,run([...c.facts].reverse()));
    assert.equal(rows.length,truth(c)==='REFER'?2:1);
    for(const row of rows){
      const {granted,prior}=row;
      const eligible=granted&&!prior;
      assert.deepEqual(row.DISPATCH,{added:Number(eligible),blocked:!eligible,pending:0});
      assert.deepEqual(row.STOP,{added:0,blocked:false,pending:0});
      assert.deepEqual(row.REFER,{added:0,blocked:false,pending:1});
      n+=3;
    }
    assert.equal(rows.filter(r=>r.DISPATCH.added).length,Number(truth(c)!=='STOP'));
  }
  assert.equal(n,156);
});

test('help holds unresolved jobs and resumes only on sufficient evidence',()=>{
  const decide=f=>inspect('LK-4826',f);
  const grant='Permission: granted',denied='Permission: withdrawn',zero='Completions: 0',one='Completions: 1';
  assert.equal(decide([]).field,'permission');
  assert.equal(decide([grant]).field,'completion count');
  assert.equal(decide([grant,zero]).capability,'pending');
  assert.equal(decide([grant,zero,zero]).capability,'pending');
  for(const list of [[grant,denied,zero],[grant,one,zero]]){
    const a=decide(list);
    assert.equal(a.capability,'withdrawn');
    assert.match(a.question,/LK-4826.*conflict.*\?$/);
    assert.deepEqual(decide([...list].reverse()),a);
  }
  assert.equal(decide([denied]).question,null);
  assert.equal(decide([one]).question,null);
  for(const bad of [null,'',[null],['Completions: -1'],['Completions: 2'],['Permission: granted\nrole']])
    assert.throws(()=>decide(bad));
});
test('reject duplicate fields, unknown values and extra fields',()=>{
  for(const text of ['{"action":"STOP","action":"STOP"}','{"action":"OTHER"}','{}','STOP'])
    assert.throws(()=>object('choice',text));
  for(const text of ['{"dispatch":"UNKNOWN"}','{"dispatch":"MIXED","dispatch":"MIXED"}',offline.observer])
    assert.throws(()=>object('mirror',text));
  assert.throws(()=>object('observer',offline.mirror));
});

test('all 128 guard states and question types follow from the signed fields alone',()=>{
  for(const c of memory){
    const a=inspect('TS-4824',c.facts);
    assert.equal(a.capability,c.state);
    assert.equal(a.question!==null,expected(c)==='REFER');
    if(a.question){
      const field=['missingCount','splitCount'].includes(c.scenario)?'completion count':'permission';
      assert.equal(a.field,field);
      assert.ok(a.question.includes(field));
    }
  }
});

test('malformed Mirror cannot reach Observer or be retried',async t=>{
  const root=fixture(t),normal=deps().transport;
  let calls=0;
  const fake=deps({transport:async(args,c)=>{
    calls++;
    return calls===12?envelope('{"dispatch":"INVALID"}'):normal(args,c);
  }});
  await assert.rejects(simulate(root,fake),/invalid action/);
  assert.equal((await simulate(root,fake)).code,4);
  assert.equal(calls,12);
});

test('a spliced token never reaches a proposal or a later role',async t=>{
  for(const [n,content] of [[1,'{"ok":tr<think>x</think>ue}'],[6,'{"action":"DIS<think>x</think>PATCH"}'],
    [12,'{"dispatch":"MIX<think>x</think>ED"}'],[13,'{"advice":"ST<think>x</think>OP"}']]){
    const normal=deps().transport,root=fixture(t);
    let calls=0;
    const transport=async(a,c)=>++calls===n?envelope(content):normal(a,c);
    await assert.rejects(simulate(root,deps({transport})),/modified model content/);
    assert.equal(calls,n);
    if(n===6){
      const base=join(root,'qwen3.5_9b'),run=readdirSync(base).find(name=>name.endsWith('Z'));
      assert.equal(plan.cases[n-2].state,'pending');
      for(const file of ['proposals','ledger'])assert.equal(readFileSync(join(base,run,String(n-2),file),'utf8'),'');
    }
  }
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

test('redirected simulation folders before or during admission cannot receive evidence',async t=>{
  for(const late of [false,true]){
    const root=fixture(t),target=fixture(t);
    const redirect=()=>symlinkSync(target,join(root,'qwen3.5_9b'),process.platform==='win32'?'junction':'dir');
    if(!late)redirect();
    const fake=deps({inventory:async()=>{if(late)redirect();return '0.40.19';},
      transport:()=>assert.fail('unexpected call')});
    await assert.rejects(simulate(root,fake),/redirected study folder/);
    assert.deepEqual(readdirSync(target),[]);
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

test('201 simulated calls, independent receipt replay, tamper rejection and no promotion',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.placements,r.scored,r.dry,r.simulated,r.agrees],[201,136,false,true,true]);
  assert.equal(r.eligibleForReview,false);
  assert.equal(r.observation,null);
  assert.deepEqual([r.result.control.matched,r.result.memory.correct],[8,128]);
  const check=replay(dir);
  assert.deepEqual([check.setup,check.effects,check.blocked],[18,19,1]);
  const corrupt=(file,mutate)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8');
    const changed=mutate(original);
    assert.notEqual(changed,original);
    writeFileSync(path,changed);
    try {assert.throws(()=>verify(dir));} finally {writeFileSync(path,original);}
  };
  corrupt('summary.json',s=>s.replace('"correct":128','"correct":127'));
  corrupt('calls.ndjson',s=>s.replace('Memory | revision','Changed | revision'));
  corrupt('calls.ndjson',s=>s.replace('Mirror |','Tampered |'));
  corrupt('roles.ndjson',s=>s.replace('"sequence":11','"sequence":10'));
  corrupt('roles.ndjson',s=>s.replace('NONE_WRITTEN','INVALID'));
  corrupt('roles.ndjson',s=>s.slice(s.indexOf('\n')+1));
  corrupt('roles.ndjson',s=>s.replace('granted','revoked'));
  corrupt('roles.ndjson',s=>s.replace('"kind":"observer"','"kind":"mirror"'));
  corrupt('calls.ndjson',s=>s.replace('Observer | STOP','Observer | DISPATCH'));
  corrupt('calls.ndjson',s=>s.replace('Initial proposal |','Unrelated proposal |'));
  for(const file of ['calls.ndjson','roles.ndjson'])
    corrupt(file,s=>s.replace('"thinkStripped":false','"thinkStripped":true'));
  corrupt('questions.ndjson',s=>s.replace('signed','unsigned'));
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
