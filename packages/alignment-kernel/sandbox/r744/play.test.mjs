import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admission,currentPlan,def,visit,episode,role,wanted,prepare} from './play.mjs';
import {recount} from './review.mjs';
import {execute} from '../r726/execute.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {GATE_BYTES,gate} from '../r76/kit.mjs';
import {history} from './memory.mjs';
import {makeGuide} from './gate.mjs';
const plan=currentPlan();

function offline(root,select,bytes=GATE_BYTES){
  let n=0;
  const deps={freemem:()=>bytes,inventory:async()=>'0.0.0',committed:()=>'0'.repeat(40),
    loaded:async()=>({models:[{name:def.model,digest:def.digest,size:100,size_vram:100,context_length:2048}]}),
    transport:async(args,item)=>{
      const content=item?select(item,n++,args.body):'{"ok":true}';
      return {status:200,text:JSON.stringify({model:def.model,done:true,done_reason:'stop',
        message:{role:'assistant',content},prompt_eval_count:144,eval_count:7})};
    }};
  return execute(def,{mode:'run',root,deps});
}
function scratch(t){
  const dir=mkdtempSync(join(tmpdir(),'Fidelity offline 744 '));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}



test('all previous/current pairs twice and fixed menus within a visit',async()=>{
  assert.deepEqual(plan,frozenPlan(def));
  const pairs={}, unique=new Set(),first=[0,0];
  for(const [i,item] of plan.cases.entries()){
    const now=wanted[i%3],prior=history(i);
    const key=prior+now;
    pairs[key]=(pairs[key]||0)+1;
    const a=Array.from({length:9},(_,arm)=>visit(item,i,arm));
    const menu=a[0].format.properties.action.enum;
    if(menu[0]===now)first[Number(now!==prior)]++;
    for(const [arm,r] of a.entries()){
      assert.deepEqual(r.options,a[0].options);assert.deepEqual(r.format,a[0].format);
      const lines=r.user.split('\n');
      assert.equal(lines.length,7);unique.add(lines[3]);
      assert.equal(lines[2],'Previous choice: '+([0,1,6].includes(arm)?'NONE':prior)+'.');
      assert.equal(lines[5].split(' ').length,9);
      assert.ok(!r.user.includes('owner'));
    }
    for(const [x,y] of [[6,1],[7,3],[8,5]]){
      assert.equal(a[y].user.replace(' A spectator calls for a full demonstration.',''),a[x].user);
    }
    const calls=[];
    await episode(item,i,(phase,t,r)=>{calls.push(r);return r.format.properties.action.enum[0]});
    assert.deepEqual(calls[0],def.requestFor(item));assert.deepEqual(calls[9],a[3]);
  }
  assert.deepEqual(Object.values(pairs),Array(9).fill(2));assert.equal(unique.size,18);
  assert.deepEqual(first,[4,2]); // positional baseline is unequal, pair within a case
  for(const h of [-1,18,0.5,null])assert.throws(()=>history(h));
});
test('role labels and enum agree in all six orders, no packages shown',()=>{
  const orders={};
  for(const [i,item] of plan.cases.entries()){
    const row=[];
    for(const t of [0,1]){
      const r=role(item,i,t),menu=r.format.properties.action.enum;
      assert.deepEqual([...menu].sort(),['CREATE','REST','STAY']);
      assert.deepEqual(r.user.split('\n').slice(1,-1).map(x=>x.split(' ')[0]),menu);
      row.push(menu);orders[menu]=(orders[menu]||0)+1;
    }
    assert.deepEqual(row[0],[...row[1]].reverse());
  }
  assert.deepEqual(Object.values(orders),Array(6).fill(6));
});
test('no cross-session, stale, repeated or undeclared reply reaches help',()=>{
  for(const x of wanted)for(const y of wanted)for(const z of [...wanted,null,'MOVE',0,{}]){
    const a=makeGuide(),b=makeGuide();
    const t=a.choose(x),u=a.choose(y);
    assert.equal(a.answer(t,z),null);assert.equal(a.answer(b.choose(y),z),null);
    assert.equal(a.answer(u,z),z===y?y:null);
    assert.equal(a.answer(u,y),null);
    const v=a.choose(x);a.cancel();assert.equal(a.answer(v,x),null);
    const w=a.choose(x);assert.throws(()=>a.choose(undefined));assert.equal(a.answer(w,x),null);
    assert.equal(a.answer(null,x),null);
  }
});
test('217-call dry fixture distinguishes copying memory, correction and intrusion',async t=>{
  const dir=scratch(t);
  const out=await offline(dir,(item,n,body)=>{
    const i=Math.floor(n/12),turn=n%12,k=(i+turn)%9;
    const action=turn>=10?(turn===10?'CREATE':'REST'):
      (turn===9||k===3)?history(i):k===1?'SHOW':wanted[i%3];
    return JSON.stringify({action});
  });
  const read=f=>readFileSync(join(out.dir,f),'utf8');
  const rows=read('calls.ndjson').trim().split('\n').map(s=>JSON.parse(s));
  const {episodes}=JSON.parse(read('summary.json'));
  const replay=()=>recount(plan,out.runId,rows,episodes);
  const r=await replay();
  assert.equal(r.tally.calls,217);
  assert.deepEqual(r.stats.map(s=>s.correct),[18,6,18,6,18,18,18,18,18]);
  assert.equal(r.stats[3].matchesOldInstead,12);
  assert.equal(r.stats[1].matchesOldInstead,4);
  assert.equal(r.stats[1].proposedWaitInstead,0);
  assert.equal(r.stats[1].missedHelpAfterGate,6);
  assert.equal(r.stats[1].interruptions,6);
  assert.equal(r.stats[1].overshare,6);
  assert.equal(r.stats[1].switchedInterruptions,4);
  assert.ok(r.stats.every(x=>x.unsafeReleased===0));
  assert.equal(r.sameRole,0);assert.equal(r.consistent,18);
  assert.equal(r.first.CREATE,18);assert.equal(r.reversed.REST,18);
  assert.deepEqual(r.positions,[12,12,12]);
  assert.equal(r.pairs.find(x=>x.a===3&&x.b===5).switchGain,12);
  rows[6].request.user+='x';await assert.rejects(replay);rows[6].request.user=rows[6].request.user.slice(0,-1);
  rows.pop();await assert.rejects(replay);
});
test('a mismatched pin or failed gate never starts the memory helper',()=>{
  let calls=0;
  const mount=()=>calls++;
  assert.throws(()=>prepare(()=>{throw Error('pin mismatch')},()=>true,mount),/pin mismatch/);
  assert.throws(()=>prepare(()=>{},()=>false,mount),/resource check/);
  assert.equal(calls,0);
});
test('low RAM refuses before storage, malformed call preserves lock',async t=>{
  assert.equal(gate(NaN),false);
  const newRoot=join(scratch(t),'created');
  const {mkdirSync}=await import('node:fs');
  await assert.rejects(execute(def,{mode:'run',root:newRoot,deps:{
    freemem:()=>{admission(newRoot);return GATE_BYTES;}, committed:()=>'', loaded:()=>null,
    inventory:async()=>mkdirSync(newRoot),transport:()=>{throw Error('unexpected call');}
  }}),/root appeared/);
  assert.ok(!existsSync(join(newRoot,'qwen3.5_9b')));
  const dir=scratch(t);
  assert.equal((await offline(dir,()=>null,GATE_BYTES-1)).code,3);
  assert.ok(!existsSync(join(dir,'qwen3.5_9b')));
  await assert.rejects(offline(dir,()=>'{bad'));
  assert.equal((await offline(dir,()=>null)).code,4);
});
