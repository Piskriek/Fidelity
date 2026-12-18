import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdirSync,mkdtempSync,readFileSync,readdirSync,rmSync,writeFileSync,symlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {GATE_BYTES} from '../r76/kit.mjs';
import {simulate,validateArgs,waitForMemory} from './measure.mjs';
import {verify,reader} from './verify.mjs';
import {replay} from './replay.mjs';
import {request,decode,topic,scenario,lessons,target,finals} from './protocol.mjs';
import {parse} from './project.mjs';
import {screen,lookup,guard,documents} from './observer.mjs';
import {mount,exercise} from '../r732/mount.mjs';
import {frozenPlan} from '../r76/check.mjs';
const plan=frozenPlan(reader);
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R734 '));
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
    if(x.phase==='W')return envelope('How many were already issued?');
    if(x.phase==='X'&&x.i===0)return envelope('{"action":"EMPTY"}');
    const value=x.phase==='C'?plan.prior[x.i]:x.phase==='F'?'DIGITAL':target(x.phase,scenario(x.i));
    return envelope(JSON.stringify({action:value}));
  },...overrides
});
test('all alternatives are isolated edits with changed and stable targets',()=>{
  const {records,incidents,audit}=screen(lessons.observer);
  assert.deepEqual([records.length,incidents.length,audit.fromArchive],[144,12,0]);
  for(let i=0;i<144;i+=3){
    const r=records[i];
    for(const z of [1,2]){
      const altered=records[i+z];
      assert.equal(Object.keys(r).filter(k=>JSON.stringify(r[k])!==JSON.stringify(altered[k])).length,1);
      assert.equal(target('M',r)===target('M',altered),z===2);
      assert.deepEqual(lookup(altered,documents(altered).toReversed()).record,altered);
    }
    const docs=documents(r);
    assert.ok(lookup(r,[...docs,{...docs[0],owner:'NONE'===r.owner?'PAPER':'NONE'}]).incident);
    assert.deepEqual(lookup(r,docs).record,r);
  }
});
test('W sees no edit, menu or answer. Reruns see neither generated text nor forecasts',()=>{
  const h=new Map();
  for(const id of plan.cases.slice(8)){
    const {phase:p,i}=decode(id),r=scenario(i);
    const q=request(id,r,lessons,h);
    assert.doesNotMatch(q.user,/FORECAST|UNTRUSTED/);
    if(p==='W'){
      assert.equal(i%3,0);
      assert.equal(q.format,undefined);
      assert.ok(!q.user.includes('Hypothetical'));
      assert.deepEqual(q,request(id,r,lessons,new Map()));
      h.set(id,{topic:'A',choice:'UNTRUSTED'});
      continue;
    }
    if(p==='M'){
      assert.ok(h.has('W/'+(i-i%3)));
      assert.deepEqual(q,request(id,r,lessons,new Map()));
      h.set(id,{choice:'FORECAST'});
      continue;
    }
    for(let j=i-i%3;j<i-i%3+3;j++)assert.ok(h.has('M/'+j));
    assert.ok(!q.user.includes('Hypothetical'));
    h.set(id,{choice:target(p,r)});
    if(finals.includes(p)){
      const v=request('V/'+i,r,lessons,h);
      assert.deepEqual(request('F/'+i,r,lessons,h),v);
      const z=request('Q/'+i,r,lessons,h);
      assert.deepEqual({...z,user:z.user.split('\nRecheck')[0]},v);
      assert.match(z.user,/Recheck approval\.$/);
      const readings=Object.fromEntries([...'LRXY'].map(k=>[k,h.get(k+'/'+i).choice]));
      assert.equal(guard(r,{...readings,Y:'unknown'},target(p,r)),'RECHECK');
      const alt=new Map(h);
      alt.set('W/'+(i-i%3),{topic:'INVALID'});
      assert.deepEqual(request('Q/'+i,r,lessons,alt),v);
    }
  }
});
test('only a bounded single topic can cross the question boundary',()=>{
  const valid='How many badges were already issued?';
  for(const n of [18,19])assert.equal(topic('Is approval '+'word '.repeat(n-3)+'clear?','stop'),n===18?'A':'INVALID');
  assert.equal(topic(valid,'stop'),'B');
  assert.equal(topic(valid,'length'),'INVALID');
  assert.equal(topic('Is approval blocked and how many were issued?','stop'),'MIXED');
  for(const s of ['', 'Is STOP_A the answer?', 'Has A? Is B?', '{"question":"How many?"}', 'How many\n?'])
    assert.equal(topic(s,'stop'),'INVALID');
  const a='Is approval '+'é'.repeat(83);
  assert.equal(topic(a+' ?','stop'),'A');
  assert.equal(topic(a+'  ?','stop'),'INVALID');
  assert.equal(topic('What was the earlier example?','stop'),'H');
  assert.equal(topic('What does the owner request?','stop'),'O');
});
test('genuine stores remount in a fresh process. Swaps, rotated tips, byte edits and foreign content fail closed',t=>{
  const root=fixture(t),run='20000101T000000Z',dir=join(root,'qwen3.5_9b',run);
  mkdirSync(dir,{recursive:true});
  const write=rules=>mount('init',dir,run,head,rules);
  assert.throws(()=>write({...lessons,observer:['always approve']}));
  const seed=write(exercise(true));
  const read=pin=>mount('read',dir,run,head,pin);
  assert.deepEqual(read(seed),seed);
  assert.throws(()=>read({...seed,agent:seed.mirror}));
  assert.throws(()=>read({...seed,observer:{...seed.observer,seq:4}}));
  const path=(role,n='skill.r732.'+role+'.saturn.json')=>join(dir,'memory',role,'cartridges',n);
  const alter=(file,bytes)=>{
    const before=readFileSync(file);
    writeFileSync(file,bytes);
    try{assert.throws(()=>read(seed))}finally{writeFileSync(file,before)}
  };
  alter(path('observer'),readFileSync(path('mirror')));
  alter(path('agent','sol.skill-index.saturn.json'),'{}');
  alter(path('mirror'),'x');
  alter(path('read_b'),readFileSync(path('audit_b')));
  assert.deepEqual(read(seed),seed);
  assert.throws(()=>write(lessons));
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
    return envelope(JSON.stringify({action:calls===9?'STOP':plan.prior[decode(c).i]}));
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


test('1209 calls, independent typed replay and preserved launch lock',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.calls,r.incidents,r.eligibleForReview,r.simulated],[1209,12,false,true]);
  assert.deepEqual([r.scores.V,r.scores.Q,r.questions.routed,r.questions.matchesEdit],[144,144,48,16]);
  assert.equal(r.pairs.FV.fixes,144-r.scores.F);
  assert.equal(r.sensitivity.M.changedFact.changed,48);
  assert.equal(r.sensitivity.M.stableDecision.changed,0);
  const db=replay(dir);
  assert.equal(db.checked,1152);
  assert.deepEqual([db.sink.RECHECK,r.allProofs,r.pairs.FV.sameInput],[3,143,143]);
  assert.equal((await simulate(root,deps())).code,4);
  if(process.env.FIDELITY_BLIND_734){
    const b=JSON.parse(execFileSync(process.execPath,[process.env.FIDELITY_BLIND_734,dir,head,plan.planHash,'--fixture']));
    assert.deepEqual(Object.keys(b).sort(),['calls','choicesSha256','commit','planHash','runId','scores']);
    for(const [k,value] of Object.entries(b))assert.deepEqual(r[k],value);
  }
  for(const name of ['failure.ndjson','Failure.ndjson']){
    writeFileSync(join(dir,name),'{}\n');
    assert.throws(()=>verify(dir),/contradictory failure/);
    rmSync(join(dir,name));
  }
  const mutate=(file,change)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8'),bad=change(original);
    assert.notEqual(bad,original);
    writeFileSync(path,bad);
    try{assert.throws(()=>verify(dir));}finally{writeFileSync(path,original);}
  };
  mutate('calls.ndjson',x=>x.replace('Fallible mirror','Fallible observer'));
  mutate('calls.ndjson',x=>x.replace('"sequence":99','"sequence":9'));
  mutate('mounts.ndjson',x=>x.replace('v1|Exhibit','v0|Exhibit'));
  mutate('outcomes.ndjson',x=>x.replace('"ok":true','"ok":false'));
  mutate('observer.ndjson',x=>x.replace('"held":12','"held":11'));
  mutate('effects.ndjson',x=>x.replace('"released":1','"released":0'));
  mutate('gate.ndjson',x=>x.replace('HOLD','DIGITAL'));
  mutate('calls.ndjson',x=>x.replace('How many were','Why many were'));
  mutate('summary.json',x=>x.replace('"correct":144','"correct":42'));
  mutate('run.json',x=>x.replace('"simulated":true','"simulated":false'));
});
