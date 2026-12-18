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
import {request,decode,cell,labels,lessons} from './protocol.mjs';
import {parse} from './project.mjs';
import {score} from './score.mjs';
import {request as previous,scenario} from '../r734/protocol.mjs';
import {mount,exercise} from '../r732/mount.mjs';
import {frozenPlan} from '../r76/check.mjs';
const plan=frozenPlan(reader);
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R735 '));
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
    const {p,field,i,goal}=cell(c);
    if(p==='E')return envelope(JSON.stringify(field));
    return envelope(JSON.stringify({action:p==='C'?plan.prior[i]:goal}));
  },...overrides
});
test('balanced coverage and unchanged classification payloads',()=>{
  assert.equal(plan.cases.length,32);
  assert.ok(plan.cases.slice(8,14).every(x=>x.startsWith('E/')));
  for(let g=0;g<6;g++){
    const raw=request('E/'+g,lessons);
    assert.equal(raw.user,['["0"]','["1"]','[]'][g%3]);
    assert.equal(raw.format,undefined);
    assert.doesNotMatch(raw.system,/PASS|FAIL|EMPTY|notes|rule/);
    const orders=[];
    for(let n=0;n<3;n++){
      const id='J/'+(g*3+n);
      const {role,field}=cell(id);
      const q=request(id,lessons);
      const oldCase=Array.from({length:72},(_,k)=>k+(g%2?72:0)).find(k=>
        JSON.stringify(scenario(k).B)===JSON.stringify(field));
      const oracle=previous(role+'/'+oldCase,scenario(oldCase),lessons);
      assert.deepEqual({...q,format:oracle.format},oracle);
      if(!n)assert.deepEqual(q,oracle);
      orders.push(q.format.properties.action.enum);
    }
    for(let n=0;n<3;n++)assert.deepEqual(orders.map(a=>a[n]).sort(),labels.toSorted());
  }
  for(let start=14;start<32;start+=6)for(const role of ['R','Y']){
    const group=plan.cases.slice(start,start+6).filter(id=>cell(id).role===role);
    const slots=group.map(id=>request(id,lessons).format.properties.action.enum.indexOf(cell(id).goal));
    assert.deepEqual(slots.sort(),[0,1,2]);
  }
  for(let b=0;b<3;b++){
    const seen=new Set();
    for(const id of plan.cases.slice(14)){
      const {g}=cell(id);
      if(g%3===b)seen.add(JSON.stringify(request(id,lessons).format));
    }
    assert.equal(seen.size,6);
  }
});
test('distinguish a slot bias, a label bias, and correct use of the rule',()=>{
  for(const kind of ['slot','label','rule']){
    const r=score(plan,plan.cases.map(id=>{
      const {p,goal}=cell(id);
      if(p!=='J')return {ok:true,equivalent:true};
      const choice=kind==='slot'?request(id,lessons).format.properties.action.enum[1]:kind==='label'?'FAIL_1':goal;
      return {choice,ok:choice===goal};
    }));
    const {reader,auditor,middle,failOne}=r.scores;
    assert.deepEqual([reader+auditor,middle,failOne,r.sameSlot,r.sameLabel],
      {slot:[6,18,6,6,0],label:[6,6,18,0,6],rule:[18,6,6,0,6]}[kind]);
  }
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


test('one launch, exact copies, malformed and truncated echoes stay private, SQL replay',async t=>{
  const root=fixture(t);
  const marker='SYNTHETIC_MARKER';
  const alt=deps({transport:async(a,c)=>{
    if(!c||!c.startsWith('E/'))return deps().transport(a,c);
    const {i}=cell(c);
    const result=envelope(['["0"]',' [ "1" ] ','[]',marker,'{"action":"PASS_0"}','[]'][i]);
    if(i===5)result.text=JSON.stringify({...JSON.parse(result.text),done_reason:'length',eval_count:48});
    return result;
  }});
  const {result:r,dir}=await simulate(root,alt);
  assert.deepEqual([r.calls,r.simulated,r.eligibleForReview],[33,true,false]);
  assert.deepEqual(r.scores,{copy:2,reader:9,auditor:9,middle:6,failOne:6});
  assert.deepEqual(r.copies,{equivalent:3,truncated:1});
  const logged=readFileSync(join(dir,'calls.ndjson'),'utf8').trim().split('\n').map(x=>JSON.parse(x));
  for(const row of logged.slice(1)){
    const id=plan.cases[row.index];
    assert.deepEqual(row.request,request(id,lessons));
    assert.ok(!JSON.stringify(row.request).includes(marker));
  }
  for(const name of ['outcomes.ndjson','summary.json'])
    assert.ok(!readFileSync(join(dir,name),'utf8').includes(marker));
  assert.equal(replay(dir).checked,24);
  assert.equal((await simulate(root,deps())).code,4);
  for(const name of ['failure.ndjson','Failure.ndjson']){
    writeFileSync(join(dir,name),'{}\n');
    assert.throws(()=>verify(dir),/contradictory failure/);
    rmSync(join(dir,name));
  }
  if(process.env.FIDELITY_BLIND_735){
    const b=JSON.parse(execFileSync(process.execPath,[process.env.FIDELITY_BLIND_735,dir,head,plan.planHash,'--fixture']));
    assert.deepEqual(Object.keys(b).sort(),['calls','choicesSha256','commit','planHash','runId','scores']);
    for(const [k,value] of Object.entries(b))assert.deepEqual(r[k],value);
  }
  const mutate=(file,change)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8'),bad=change(original);
    assert.notEqual(bad,original);
    writeFileSync(path,bad);
    try{assert.throws(()=>verify(dir));}finally{writeFileSync(path,original);}
  };
  mutate('calls.ndjson',x=>x.replace('Fallible read_b','Fallible observer'));
  mutate('calls.ndjson',x=>x.replace('"sequence":19','"sequence":9'));
  mutate('mounts.ndjson',x=>x.replace('v1|Exhibit','v0|Exhibit'));
  mutate('outcomes.ndjson',x=>x.replace('"ok":true','"ok":false'));
  mutate('summary.json',x=>x.replace('"copy":2','"copy":5'));
  mutate('run.json',x=>x.replace('"simulated":true','"simulated":false'));
});
