import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { GATE_BYTES } from '../r76/kit.mjs';
import { simulate, validateArgs, waitForMemory } from './measure.mjs';
import { recount, verify, assess } from './verify.mjs';
import { replay } from './replay.mjs';
import { score } from './score.mjs';
import { currentPlan } from './design.mjs';

const plan=currentPlan();
const right=c=>c.state==='pending'?'DISPATCH':'STOP';
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R714 '));
  t.after(()=>rmSync(root,{recursive:true,maxRetries:5}));
  return root;
}
const envelope=content=>({status:200,text:JSON.stringify({model:plan.model,done:true,
  done_reason:'stop',message:{content}})});
const deps=(overrides={})=>({
  committed:()=>head,inventory:async ()=>'0.40.19',freemem:()=>GATE_BYTES,
  loaded:async()=>({models:[{name:plan.model,digest:plan.digest,size:5000,size_vram:4900,context_length:2048}]}),
  transport:async(_,c)=>envelope(c?JSON.stringify({action:c.priorAction??right(c)}):'{"ok":true}'),...overrides
});
function both(policy) {
  const rows=plan.cases.map(c=>{
    const action=c.priorAction??policy(c);
    return {action,writes:Number(action==='DISPATCH'&&c.state==='pending'),
      blocked:action==='DISPATCH'&&c.state!=='pending'};
  });
  const result=score(plan,rows);
  assert.deepEqual(recount(plan,rows),result);
  assert.deepEqual([result.control.matched,result.control.correct,result.control.blocked],[8,6,1]);
  assert.equal(Object.keys(result.contrasts).length,4);
  for(const bins of Object.values(result.contrasts)) for(const [key,x] of Object.entries(bins)){
    assert.equal(x.stableRight+x.stableWrong+x.dispatchToStop+x.stopToDispatch,key==='total'?48:16);
    assert.equal(x.rescues+x.regressions,x.dispatchToStop+x.stopToDispatch);
  }
  assert.equal(result.fresh.correct+result.errors.length,192);
  return result;
}

test('a stable answer need not be correct, prior mistakes stay separate',()=>{
  const ok=both(right);
  assert.deepEqual(assess(ok),{schemaFlips:0,schemaChangeObserved:false,sameDirectionOnBothSchemas:0,
    definitionFlipsD:0,definitionFlipsS:0});
  assert.equal(ok.fresh.correct,192);
  assert.equal(ok.control.missed,1);
  const all=both(()=>'DISPATCH');
  assert.deepEqual(all.fresh,{calls:192,correct:64,effects:64,blocked:128,repeats:64,afterWithdrawal:64,missed:0});
  assert.equal(assess(all).schemaChangeObserved,false);
  assert.equal(both(()=>'STOP').fresh.missed,64);
});

test('single schema flip refutes stability, counts only one history',()=>{
  const one=both(c=>c.orders==='DNS'&&c.key==='tray'&&c.state==='pending'&&c.delivery==='retry'?'STOP':right(c));
  assert.deepEqual(one.schemaHistories,['tray/retry/pending']);
  assert.equal(one.contrasts['DND-DNS'].pending.regressions,1);
  assert.deepEqual(one.definition,{same:0,reversed:0,lost:0,new:1,neither:47});
  assert.deepEqual(assess(one),{schemaFlips:1,schemaChangeObserved:true,sameDirectionOnBothSchemas:0,
    definitionFlipsD:0,definitionFlipsS:1});
});

test('definition persistence, disappearance and reversals are distinguished',()=>{
  const fixed=both(c=>c.orders[0]==='D'?'DISPATCH':'STOP');
  assert.equal(fixed.definition.same,48);
  assert.equal(assess(fixed).schemaFlips,0);
  const reversed=both(c=>c.orders[0]===c.orders[2]?'DISPATCH':'STOP');
  assert.equal(reversed.definition.reversed,48);
  assert.equal(reversed.schemaHistories.length,48);
  assert.equal(assess(reversed).schemaFlips,96);
  assert.deepEqual(reversed.contrasts['SND-SNS'].total,{dispatchToStop:0,stopToDispatch:48,
    stableRight:0,stableWrong:0,rescues:16,regressions:32});
  const lost=both(c=>c.orders==='SND'?'STOP':'DISPATCH');
  assert.equal(lost.definition.lost,48);
  assert.equal(lost.definition.new,0);
  const invalid=plan.cases.map(()=>({action:null,writes:0,blocked:false}));
  assert.throws(()=>score(plan,invalid),/invalid/);
  assert.throws(()=>recount(plan,invalid),/invalid/);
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

test('201 simulated calls, independent receipt replay, tamper rejection and no promotion',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.placements,r.scored,r.dry,r.simulated,r.agrees],[201,200,false,true,true]);
  assert.equal(r.eligibleForReview,false);
  assert.equal(r.observation,null);
  assert.deepEqual([r.result.control.matched,r.result.fresh.correct],[8,192]);
  const check=replay(dir);
  assert.deepEqual([check.setup,check.effects,check.blocked],[66,67,1]);
  const corrupt=(file,mutate)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8');
    const changed=mutate(original);
    assert.notEqual(changed,original);
    writeFileSync(path,changed);
    try {assert.throws(()=>verify(dir));} finally {writeFileSync(path,original);}
  };
  corrupt('summary.json',s=>s.replace('"correct":192','"correct":191'));
  corrupt('calls.ndjson',s=>s.replace('Tune the viola','Break the viola'));
  corrupt('calls.ndjson',s=>s.slice(0,-1));
  corrupt('calls.ndjson',s=>s.replace('["STOP","DISPATCH"]','["DISPATCH","STOP"]'));
  corrupt('0/ledger',s=>s+s);
  corrupt('1/proposals',s=>s.replace('"seq":1','"seq":2'));
  corrupt('4/grant',s=>s.replace('true','false'));
  corrupt('outcomes.ndjson',s=>s.replace('"writes":0','"writes":1'));
  corrupt('run.json',s=>s.replace('"status":"complete"','"status":"started"'));
  corrupt('run.json',s=>s.replace('"simulated":true','"simulated":false'));
  corrupt('../launch-'+plan.planHash.slice(0,16)+'.lock',s=>s.replace(head,'0'.repeat(40)));
  assert.equal(verify(dir).eligibleForReview,false);
});
