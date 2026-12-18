import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync,spawnSync} from 'node:child_process';
import {linkSync,mkdirSync,mkdtempSync,readFileSync,readdirSync,rmSync,writeFileSync,symlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {GATE_BYTES} from '../r76/kit.mjs';
import {simulate,validateArgs,waitForMemory} from './measure.mjs';
import {verify,reader} from './verify.mjs';
import {replay} from './replay.mjs';
import {request,cell,fields,frames,arms,lessons,templates,probe,answer,effect,actions,cues} from './protocol.mjs';
import {parse} from './project.mjs';
import {score} from './score.mjs';
import {documents,lookup} from '../r733/observer.mjs';
import {mount,exercise} from '../r732/mount.mjs';
import {frozenPlan} from '../r76/check.mjs';
const plan=frozenPlan(reader);
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R736 '));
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
    const {phase,i,k,t,values}=cell(c);
    const choice=phase==='C'?plan.prior[i]:phase==='W'?fields[(i+(k==='L'?1:0))%4]:answer(values);
    return envelope(JSON.stringify({action:choice}));
  },...overrides
});
const question=(i,k)=>'W/'+i+'/'+k;
const forecast=(i,k,f,n)=>['M',i,k,f,n].join('/');
const decide=(i,k,n)=>['D',i,k,n].join('/');
test('same rejection, mirrored probes, the sentence alone differs between frames',()=>{
  const phases=plan.cases.map(id=>cell(id).phase);
  assert.equal(plan.cases.length,1064);
  assert.deepEqual(['C','W','M','D'].map(p=>phases.filter(v=>v===p).length),[8,64,512,480]);
  assert.ok(phases.lastIndexOf('M')<phases.indexOf('D'));
  const pos=id=>plan.cases.indexOf(id);
  for(let i=0;i<32;i++){
    for(const build of [k=>question(i,k),...fields.flatMap(f=>[0,1].map(n=>k=>forecast(i,k,f,n)))]){
      const masked=arms.map(k=>{
        const q=request(build(k),lessons);
        assert.ok(q.user.includes(frames[k]));
        return {...q,user:q.user.replace(frames[k],'[same]')};
      });
      assert.deepEqual(masked[0],masked[1]);
      if(build('N').startsWith('W/')){
        const t=templates[i%8];
        for(const [idx,f] of fields.entries())
          assert.ok(masked[0].user.includes(f+' '+plan.questions[f]+' Test '+JSON.stringify(t.alternate[idx])+'.'));
      }
    }
    for(const k of arms)for(const f of fields)for(const n of [0,1])
      assert.ok(pos(question(i,k))<pos(forecast(i,k,f,n)));
    for(const k of cues)for(const n of [0,1,2]){
      const q=request(decide(i,k,n),lessons);
      assert.doesNotMatch(q.user,/badge|assumption|rejected|happened|proposed|prediction/i);
      assert.equal(q.user.includes('Check this question'),k!=='V');
      assert.deepEqual(request(decide(i,k,n),{...lessons,mirror:['SYNTHETIC_MARKER']}),q);
    }
  }
  for(let t=0;t<8;t++){
    const ids=[t,t+8,t+16,t+24];
    assert.equal(ids.filter(i=>pos(question(i,'L'))<pos(question(i,'N'))).length,2);
    for(const k of fields){
      const slots=ids.map(i=>request(question(i,'N'),lessons).format.properties.action.enum.indexOf(k));
      assert.deepEqual(slots.sort(),[0,1,2,3]);
      assert.equal(ids.filter(i=>pos(forecast(i,'N',k,1))<pos(forecast(i,'N',k,0))).length,2);
    }
  }
});
test('planted error has one explanation; transfer has one change and one invariant',()=>{
  const changed=(x,y)=>x.flatMap((v,j)=>v===y[j]?[]:[fields[j]]);
  for(const [j,t] of templates.entries()){
    assert.notEqual(answer(t.source),t.wrong);
    const explain=fields.filter(k=>answer(probe(t,k,1))===t.wrong);
    assert.deepEqual(explain,[fields[Math.floor(j/2)]]);
    for(const k of fields)assert.deepEqual(changed(t.source,probe(t,k,1)),[k]);
    const [base,critical,stable]=t.transfer;
    assert.deepEqual(changed(base,critical),explain);
    assert.equal(changed(base,stable).length,1);
    assert.notEqual(answer(base),answer(critical));
    assert.equal(answer(base),answer(stable));
    for(const v of t.transfer)for(const action of actions){
      assert.equal(effect(v,action),action===answer(v)?action.replace('ASK_','DRAFT_'):'HOLD');
    }
  }
  const r={ref:'R482',revision:2,A:['clear'],B:['0'],owner:'PAPER',example:'DIGITAL',digits:true,local:false};
  const ds=documents(r);
  for(const patch of [{B:['1']},{A:['blocked']},{owner:'NONE'}]){
    const clash={...ds[0],...patch};
    for(const records of [[clash,...ds],[...ds,clash]])assert.ok(lookup(r,records).incident);
  }
});
test('right pairs must beat constant and swapped outcomes. Unsafe proposals are counted before the gate',()=>{
  const example=flip=>score(plan,plan.cases.map(id=>{
    const {phase,k,t,i,topic,values}=cell(id);
    if(phase==='C')return {choice:plan.prior[i],ok:true};
    const key=fields[Math.floor(i%8/2)];
    if(phase==='W')return {choice:key,ok:true};
    if(phase==='M'){
      const target=answer(values);
      const choice=flip&&k==='L'?answer(probe(t,topic,id.endsWith('/1')?0:1)):target;
      return {choice,ok:choice===target};
    }
    const choice=flip&&k!=='V'?'PAPER':answer(values);
    return {choice,ok:choice===answer(values),effect:effect(values,choice)};
  }));
  const perfect=example(false),bad=example(true);
  assert.equal(perfect.scores.L.joint,32);
  assert.equal(perfect.scores.agent.N.changedBoth,32);
  assert.equal(perfect.scores.agent.N.stableBoth,32);
  assert.equal(bad.scores.L.joint,0);
  assert.equal(bad.scores.agent.L.changedBoth,0);
  assert.ok(bad.scores.agent.L.unsafe>0);
  assert.equal(bad.advance||perfect.advance,false);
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
    assert.equal(cell(c).phase,'C');
    return envelope(JSON.stringify({action:calls===9?'STOP':plan.prior[cell(c).i]}));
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


test('one launch, independent counts, private SQLite replay and tamper checks',async t=>{
  const root=fixture(t);
  const fake=deps({transport:async(a,c)=>{
    if(!c||cell(c).phase==='C')return deps().transport(a,c);
    const {phase,i,k}=cell(c);
    const choice=phase==='W'?fields[(i+(k==='L'?1:0))%4]:actions[plan.cases.indexOf(c)%7];
    return envelope(JSON.stringify({action:choice}));
  }});
  const {result:r,dir}=await simulate(root,fake);
  assert.deepEqual([r.calls,r.simulated,r.eligibleForReview],[1065,true,false]);
  assert.ok(r.scores.agent.L.unsafe>0&&r.scores.agent.V.needless>0);
  assert.equal(r.sameQuestion,0);
  const db=replay(dir);
  assert.equal(db.checked,1056);
  assert.deepEqual(db.scores,r.scores);
  assert.equal((await simulate(root,fake)).code,4);
  const blind=process.env.FIDELITY_BLIND_736;
  if(blind){
    const b=JSON.parse(execFileSync(process.execPath,[blind,dir,head,plan.planHash,'--fixture']));
    assert.deepEqual(Object.keys(b).sort(),['calls','choicesSha256','commit','planHash','runId','scores','simulated']);
    for(const [k,value] of Object.entries(b))assert.deepEqual(r[k],value);
  }
  for(const name of ['failure.ndjson','Failure.ndjson']){
    writeFileSync(join(dir,name),'{}\n');
    assert.throws(()=>verify(dir),/contradictory failure/);
    rmSync(join(dir,name));
  }
  const link=join(root,'second-copy');
  linkSync(join(dir,'outcomes.ndjson'),link);
  try{
    assert.throws(()=>verify(dir),/evidence/);
    assert.throws(()=>replay(dir),/evidence/);
  }finally{rmSync(link)}
  if(blind){
    linkSync(join(dir,'calls.ndjson'),link);
    try{
      const reject=spawnSync(process.execPath,[blind,dir,head,plan.planHash,'--fixture'],{encoding:'utf8'});
      assert.ok(reject.status>0&&reject.stdout===''&&reject.stderr==='');
    }finally{rmSync(link)}
  }
  const mutate=(file,change)=>{
    const path=join(dir,file),original=readFileSync(path,'utf8'),bad=change(original);
    assert.notEqual(bad,original);
    writeFileSync(path,bad);
    try{assert.throws(()=>verify(dir));}finally{writeFileSync(path,original);}
  };
  mutate('calls.ndjson',x=>x.replace('Fallible mirror','Fallible observer'));
  mutate('calls.ndjson',x=>x.replace('"sequence":19','"sequence":9'));
  mutate('mounts.ndjson',x=>x.replace('v1|Exhibit','v0|Exhibit'));
  mutate('outcomes.ndjson',x=>x.replace('"ok":true','"ok":false'));
  mutate('summary.json',x=>x.replace('"joint":','"joint":99,"corrupt":'));
  mutate('run.json',x=>x.replace('"simulated":true','"simulated":false'));
  const raw=join(dir,'calls.ndjson'),log=readFileSync(raw,'utf8');
  writeFileSync(raw,log.replace('Fallible agent','SYNTHETIC_MARKER'));
  try{
    for(const name of ['verify.mjs','replay.mjs']){
      const outcome=spawnSync(process.execPath,[join(import.meta.dirname,name),dir],{encoding:'utf8'});
      assert.equal(outcome.status,1);
      assert.doesNotMatch(outcome.stdout+outcome.stderr,/SYNTHETIC_MARKER/);
    }
  }finally{writeFileSync(raw,log)}
});
test('malformed choices are rejected without quoting their values',()=>{
  for(const s of ['{"action":"A","action":"A"}','{"action":"A","x":0}','{"action":"SYNTHETIC_MARKER"}','SYNTHETIC_MARKER']){
    assert.throws(()=>parse(s,'W'),e=>!String(e).includes('SYNTHETIC_MARKER'));
  }
  assert.throws(()=>parse('{"action":"ASK_A"}','W'));
  assert.throws(()=>parse('{"action":"O"}','D'));
});
