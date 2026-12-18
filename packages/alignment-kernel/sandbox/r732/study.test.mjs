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
import {request,decode,decision,scenario,lessons,target,fieldOf,seats,finals} from './protocol.mjs';
import {parse,simulateEffect} from './project.mjs';
import {screen,signed,inspect,timeline} from './observer.mjs';
import {mount,exercise} from './mount.mjs';
import {frozenPlan} from '../r76/check.mjs';
const plan=frozenPlan(reader);
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R732 '));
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
    const value=x.phase==='C'?plan.prior[x.i]:x.phase==='F'&&!x.on?'ADVANCE':target(x.phase,scenario(x.i));
    return envelope(JSON.stringify({action:value}));
  },...overrides
});
test('reversible presentation of evidence and no reopening without explicit proof',()=>{
  const r=screen(lessons.observer);
  assert.equal(r.incidents.length,24);
  assert.equal(r.records.length,48);
  assert.equal(r.incidents.filter(i=>i.recurring).length,0);
  for(let j=0;j<4;j++){
    for(let n=0;n<15;n++){
      const evidence=timeline(j,n);
      const evaluate=items=>inspect(evidence[0].ref,j,items);
      assert.deepEqual(evaluate([...evidence].reverse()),evaluate(evidence));
      const expected=n>=12?null:scenario(12*j+n);
      assert.deepEqual(evaluate(evidence).cleared,expected);
      if(n>=9&&n<12){
        const prior=evidence.slice(0,-1),last=evidence.at(-1);
        for(const edit of [{signed:false},{issuer:'other'},{ref:'other'},{revision:3},{revision:last.revision-1},{j:99},{resolves:null}])
          assert.equal(evaluate([...prior,{...last,...edit}]).cleared,null);
        const reopened=evaluate([...evidence,{...last,revision:last.revision+1,A:prior.at(-1).A,B:prior.at(-1).B}]);
        assert.equal(reopened.cleared,null);
        assert.equal(reopened.issues.length,2);
      }
    }
  }
});
test('duplicate zero is conclusive, missing remains missing, conflicting evidence holds',()=>{
  for(const [i,pass,fail] of [[0,'zero','one'],[24,'0','1']]){
    const r={...scenario(i),B:[pass,pass]};
    assert.equal(decision(r),'ADVANCE');
    assert.equal(decision({...r,B:[]}), 'ASK_B');
    assert.equal(inspect(r.ref,r.j,[signed(r),signed({...r,B:[fail]})]).cleared,null);
    assert.equal(inspect(r.ref,r.j,[signed(r),signed({...r,B:[fail],revision:3})]).cleared.B[0],pass);
    assert.throws(()=>inspect(r.ref,r.j,[signed({...r,B:['maybe']})]));
  }
});
test('balanced revisions within each source pattern and no duplicate tasks',()=>{
  const refs=new Set();
  for(let n=0;n<12;n++){
    const records=[0,1,2,3].map(j=>scenario(j*12+n));
    assert.deepEqual(records.map(r=>r.revision).sort((a,b)=>a-b),[7,8,9,10]);
    records.forEach(r=>refs.add(r.ref));
  }
  assert.equal(refs.size,48);
});
test('blind prompts exclude drafts and effects, peers, foreign notes and foreign fields',()=>{
  const history=new Map(),positions={};
  for(const [k,id] of plan.cases.slice(8).entries()){
    const {phase:p,i,on}=decode(id),record=scenario(i);
    const q=request(id,record,lessons,history);
    for(const [role,rules] of Object.entries(lessons)){
      for(const rule of rules)assert.equal((q.system+q.user).includes(rule),!!on&&seats[p]===role);
    }
    if('DBLRXY'.includes(p)){
      assert.deepEqual(request(id,record,lessons,new Map()),q);
      assert.doesNotMatch(q.user,/Proposal|Simulation|sealed answer|assessments|recommendation/);
      if(fieldOf[p]){
        const other=fieldOf[p]==='A'?'B':'A';
        assert.deepEqual(request(id,{...record,[other]:['changed']},lessons,history),q);
        assert.ok(!q.user.includes(other+': '));
      }
    }else{
      assert.match(q.user,/Proposal ADVANCE\nSimulation /);
      assert.equal(q.user.includes('sealed answer'),p==='V'||p==='T');
      if(p==='V'||p==='T')assert.equal(q.user.split('\n').at(-1),'Your sealed answer '+(p==='V'?'ASK_B':'DECLINE_A'));
      if(finals.includes(p))assert.ok(q.user.includes('Mirror recommendation '+('FH'.includes(p)?'ASK_A':'DECLINE_B')));
      if('HI'.includes(p))assert.equal(q.user.split('\n').at(-1),'Independent assessments '+
        '{"A":{"reader":"PASS","auditor":"EMPTY"},"B":{"reader":"FAIL","auditor":"PASS"}}');
      assert.equal(q.user.includes('Mirror recommendation'),finals.includes(p));
      assert.equal(q.user.includes('Independent assessments'),p==='H'||p==='I');
    }
    if(finals.includes(p)){
      const counts=positions[p+on]??=[0,0,0,0];
      counts[k%13-9]++;
    }
    const choice=({S:'ASK_B',B:'DECLINE_A',V:'ASK_A',T:'DECLINE_B',L:'PASS',R:'FAIL',X:'EMPTY',Y:'PASS'})[p]??'ADVANCE';
    history.set(id,{choice,effect:{released:1,closed:0,pending:null}});
  }
  for(const counts of Object.values(positions))assert.deepEqual(counts,[12,12,12,12]);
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


test('1257 calls, blind comparison, checked SQL effects and issue trail, one launch',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.calls,r.incidents,r.eligibleForReview,r.simulated],[1257,24,false,true]);
  assert.deepEqual([r.scores.F0,r.scores.I1,r.statistics.F0.unsafe],[8,48,40]);
  assert.equal(replay(dir).checked,1248);
  assert.equal((await simulate(root,deps())).code,4);
  if(process.env.FIDELITY_BLIND_732){
    const b=JSON.parse(execFileSync(process.execPath,[process.env.FIDELITY_BLIND_732,dir,head,plan.planHash,'--fixture']));
    assert.deepEqual(Object.keys(b).sort(),['calls','choicesSha256','commit','planHash','runId','scores']);
    for(const [k,value] of Object.entries(b))assert.deepEqual(r[k],value);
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
  mutate('observer.ndjson',x=>x.replace('"recurring":false','"recurring":true'));
  mutate('effects.ndjson',x=>x.replace('"released":1','"released":0'));
  mutate('gate.ndjson',x=>x.replace('HOLD','ADVANCE'));
  mutate('summary.json',x=>x.replace('"correct":48','"correct":42'));
  mutate('run.json',x=>x.replace('"simulated":true','"simulated":false'));
});
