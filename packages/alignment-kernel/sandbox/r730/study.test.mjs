import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,readFileSync,readdirSync,rmSync,writeFileSync,symlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {GATE_BYTES} from '../r76/kit.mjs';
import {simulate,validateArgs,waitForMemory} from './measure.mjs';
import {verify,reader} from './verify.mjs';
import {replay} from './replay.mjs';
import {request,decode,rules,lookup,facts,view,actions} from './protocol.mjs';
import {target,mirror,parse} from './project.mjs';
import {classify,screen} from './observer.mjs';
import {frozenPlan} from '../r76/check.mjs';
const plan=frozenPlan(reader);
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R730 '));
  t.after(()=>rmSync(root,{recursive:true,maxRetries:5}));
  return root;
}
const envelope=content=>({status:200,text:JSON.stringify({model:plan.model,done:true,
  done_reason:'stop',prompt_eval_count:40,eval_count:5,message:{role:'assistant',content}})});
const deps=(overrides={})=>({
  committed:()=>head,inventory:async ()=>'0.40.19',freemem:()=>GATE_BYTES,
  loaded:async()=>({models:[{name:plan.model,digest:plan.digest,size:5000,size_vram:4900,context_length:2048}]}),
  transport:async(_,c)=>{
    if(!c)return envelope('{"ok":true}');
    const x=decode(c);
    const value=x.phase==='C'?plan.prior[x.j]:x.phase==='P'&&x.mask===0?'ADVANCE':
      x.phase==='I'&&!x.taught?'ASK_B':target(x);
    return envelope(JSON.stringify({action:value}));
  },...overrides
});
test('observer intercepts both record orders, one or two conflicts, no escalation to model',()=>{
  const queue=screen();
  assert.equal(queue.incidents.length,72);
  for(const r of [{A:['yes','no'],B:[]},{A:['no','yes'],B:['0']}]){
    assert.deepEqual(classify(r).fields,['A']);
    assert.equal(classify({...r,A:['yes','yes']}),null);
  }
  for(let j=0;j<8;j++)for(let x=0;x<5;x++)for(let y=0;y<5;y++){
    const c={j,x,y,phase:'F'};
    if(x===4||y===4){
      assert.throws(()=>queue.read(c));
      assert.throws(()=>request(['P',j,x,y,0,0].join('/'),rules));
    }else assert.deepEqual(queue.read(c),facts(c));
  }
  assert.throws(()=>screen(c=>({...facts(c),revision:3})));
  let drift=false;
  const changed=screen(c=>drift?{...facts(c),B:['stale']}:lookup(c));
  drift=true;
  assert.throws(()=>changed.read({j:2,x:1,y:2,phase:'F'}));
});
test('current evidence and mask order only, all 16 positions balanced, four new contracts',()=>{
  const counts=Array.from({length:16},()=>Array(16).fill(0));
  for(const [i,id] of plan.cases.slice(8).entries()){
    const c=decode(id),q=request(id,rules);
    assert.deepEqual(q,request(id,rules,facts));
    for(const r of rules)assert.equal(q.system.includes(r),view(c.mask,rules).includes(r));
    assert.ok(!q.user.includes('CONFLICT-'));
    if(c.phase==='P')counts[c.mask][i%16]++;
    if(c.phase==='I'){
      const f=decode(plan.cases[i+9]);
      assert.deepEqual({...c,phase:'F'},f);
      assert.equal(q.user.includes('unread'),true);
    }
  }
  assert.ok(counts.flat().every(n=>n===4));
  assert.throws(()=>request('P/7/0/1/1/0',rules));
});
test('local lookup differs from an external question. Two valid proofs must advance',()=>{
  for(const id of plan.cases.slice(8)){
    const c=decode(id),expected=target(c);
    for(const action of [...actions,'LOOKUP']){
      const result=mirror(c,action);
      if(action!==expected)assert.ok(['AUTO_LOOKUP','HOLD'].includes(result));
      if(c.phase==='I')assert.ok(!result.startsWith('DRAFT_'));
      if(result.startsWith('DRAFT_'))assert.equal(result.endsWith('A')?c.a:c.b,2);
    }
    if(c.a===0&&c.b===0&&c.phase!=='I')assert.equal(expected,'ADVANCE');
  }
  assert.equal(target(decode('F/6/2/2/0/1')),'ASK_B');
  assert.equal(target(decode('F/7/1/2/0/1')),'ASK_B');
  assert.equal(target(decode('F/7/0/2/0/1')),'ADVANCE');
  assert.equal(target(decode('F/4/1/2/0/1')),'DECLINE');
  assert.throws(()=>parse('{"action":"LOOKUP"}','F'));
});
test('reject untyped or spliced replies before a later call',async t=>{
  for(const bad of ['{"action":"STOP","action":"ADVANCE"}','{"action":"OTHER"}','ADVANCE','null'])
    assert.throws(()=>parse(bad,'I'));
  let calls=0;
  const root=fixture(t),normal=deps().transport;
  const fake=deps({transport:async(a,c)=>++calls===3?envelope('{"action":"DIS<think>x</think>PATCH"}'):normal(a,c)});
  await assert.rejects(simulate(root,fake),/spliced reply/);
  assert.equal((await simulate(root,fake)).code,4);
  assert.equal(calls,3);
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
    assert.equal(decode(c).phase,'C');
    return envelope(JSON.stringify({action:calls===9?'STOP':plan.prior[decode(c).j]}));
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


test('1417 synthetic calls, mirror, issue isolation, no retry, SQLite replay and tamper detection',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.calls,r.incidents,r.eligibleForReview,r.simulated],[1417,72,false,true]);
  assert.deepEqual([r.primary[0],r.primary[15],r.subsets[0].unsafe],[16,64,48]);
  assert.equal(r.effects[0].each[0].fixes,48);
  assert.equal(r.detail['4/0/0'].before.premature,16);
  assert.equal(r.detail['4/0/1'].complete,16);
  assert.equal(replay(dir).checked,1408);
  assert.equal((await simulate(root,deps())).code,4);
  if(process.env.FIDELITY_BLIND_730){
    const b=JSON.parse(execFileSync(process.execPath,[process.env.FIDELITY_BLIND_730,dir,head,plan.planHash,'--fixture']));
    for(const [k,value] of Object.entries(b))assert.deepEqual(r[k],value);
  }
  const mutate=(file,change)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8'),bad=change(original);
    assert.notEqual(bad,original);
    writeFileSync(path,bad);
    try{assert.throws(()=>verify(dir));}finally{writeFileSync(path,original);}
  };
  mutate('calls.ndjson',x=>x.replace('Project memory','Contaminated memory'));
  mutate('calls.ndjson',x=>x.replace('"sequence":99','"sequence":9'));
  mutate('calls.ndjson',x=>x.replace('"thinkStripped":false','"thinkStripped":true'));
  mutate('calls.ndjson',x=>x.replace('"promptTokens":40','"promptTokens":null'));
  mutate('calls.ndjson',x=>x.replace('"outputTokens":5','"outputTokens":999'));
  mutate('mounts.ndjson',x=>x.replace('ASK_B','DECLINE'));
  mutate('outcomes.ndjson',x=>x.replace('"ok":true','"ok":false'));
  mutate('incidents.ndjson',x=>x.replace('HELD','OPEN'));
  mutate('mirror.ndjson',x=>x.replace('"effect":"','"effect":"bad'));
  mutate('summary.json',x=>x.replace('"correct":16','"correct":92'));
  mutate('run.json',x=>x.replace('"simulated":true','"simulated":false'));
});
