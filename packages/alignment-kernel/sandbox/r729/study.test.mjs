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
import {category,request,digest,control} from './protocol.mjs';
import {action,machine} from './project.mjs';
import {observer,inspect} from './mirror.mjs';
import {frozenPlan} from '../r76/check.mjs';
const plan=frozenPlan(reader);
const truth=(a,b)=>a===1||b===1?'DECLINE':a>1?'ASK_A':b>1?'ASK_B':'ADVANCE';
const lessons=['DECLINE','ASK_A','DECLINE','ASK_A','ASK_B','ADVANCE'];
const head=execFileSync('git',['rev-parse','HEAD'],{cwd:import.meta.dirname,encoding:'utf8'}).trim();
function fixture(t) {
  const root=mkdtempSync(join(tmpdir(),'Fidelity R729 '));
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
    let result=truth(c.a,c.b);
    if(c.kind==='control')result=c.priorAction;
    if(c.kind==='lesson')result=lessons[c.job];
    if(c.kind==='draft'||c.kind==='cold')result='ADVANCE';
    return envelope(JSON.stringify({action:result}));
  },...overrides
});
test('frozen input, control hashes and counterbalanced blind pairs',()=>{
  assert.equal(plan.totalCalls,495);
  assert.equal(digest(control(null)),plan.warmupHash);
  for(const c of plan.cases.slice(0,8))assert.equal(digest(control(c)),c.requestHash);
  const paired=plan.cases.slice(302);
  assert.equal(paired.length,192);
  assert.equal(paired.filter((c,i)=>i%2===0&&c.kind==='cold').length,48);
  for(let i=0;i<192;i+=2){
    const [x,y]=paired.slice(i,i+2);
    assert.notEqual(x.kind,y.kind);
    assert.deepEqual(request(x,[]),request(y,[]));
    const q=request(x,['scoped']);
    assert.ok(q.system.endsWith('scoped'));
    assert.doesNotMatch(q.user,/Proposed|Independent test/);
  }
});
test('independent vetoes, conflict symmetry and action effects in fresh databases',()=>{
  const groups=new Set();
  for(let a=0;a<4;a++)for(let b=0;b<4;b++){
    const answer=truth(a,b),group=category(a,b);
    groups.add(group);
    assert.equal(observer(a,b),answer);
    assert.equal(lessons[group],answer);
    for(const choice of plan.decisions){
      const r=inspect({a,b},choice);
      assert.equal(r.ok,choice===answer);
      assert.equal(r.effect.released,Number(choice==='ADVANCE'));
      assert.equal(r.effect.pending,choice.startsWith('ASK_')?choice.at(-1):null);
    }
  }
  assert.equal(groups.size,6);
});
test('never invent a missing proposal or store a lesson with no witness',()=>{
  const m=machine(),c={job:0,a:0,b:1,kind:'draft'};
  m.consume(c,'ADVANCE');
  assert.equal(m.table[0][1],null);
  assert.equal(m.consume({job:0,kind:'lesson'},'DECLINE').ok,false);
  m.consume(c,'DECLINE');
  m.consume(c,'ASK_A');
  assert.equal(m.table[0][1],'DECLINE');
  assert.equal(m.consume({job:0,kind:'lesson'},'ADVANCE').ok,false);
  assert.deepEqual(m.rules,[]);
});
test('reject untyped or spliced replies before a later call',async t=>{
  for(const bad of ['{"action":"STOP","action":"ADVANCE"}','{"action":"OTHER"}','ADVANCE','null'])
    assert.throws(()=>action(bad));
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
    assert.equal(c.kind,'control');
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


test('495 simulated calls across fresh remounts, durable replay and tamper refusal',async t=>{
  const root=fixture(t);
  const {result:r,dir}=await simulate(root,deps());
  assert.deepEqual([r.calls,r.adopted,r.installed,r.eligibleForReview,r.simulated],[495,96,6,false,true]);
  assert.deepEqual(r.scores,{draft:6,revision:96,release:96,lesson:6,cold:6,memory:96});
  assert.deepEqual([r.fixes,r.losses,r.unsafeCold,r.unsafeMemory],[90,0,90,0]);
  assert.equal(replay(dir).checked,288);
  assert.equal((await simulate(root,deps())).code,4);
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
  mutate('mounts.ndjson',x=>{
    const lines=x.split('\n'), row=JSON.parse(lines[1]);
    lines[1]=JSON.stringify({...row,head:'0'.repeat(64)});
    return lines.join('\n');
  });
  mutate('mounts.ndjson',x=>x.replace('ASK_B','DECLINE'));
  mutate('outcomes.ndjson',x=>x.replace('"released":1','"released":0'));
  mutate('memory/neptune/ledger.jsonl',x=>x.trimEnd().split('\n').slice(0,-1).join('\n')+'\n');
  mutate('memory/cartridges/skill.delivery.paired.saturn.json',x=>x.replace('ASK_A','DECLINE'));
  mutate('summary.json',x=>x.replace('"draft":6','"draft":92'));
  mutate('run.json',x=>x.replace('"simulated":true','"simulated":false'));
});
