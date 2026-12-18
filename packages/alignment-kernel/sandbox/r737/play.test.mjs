import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admission,admit,currentPlan,def,flip,play,request} from './play.mjs';
import {recount} from './review.mjs';
import {execute} from '../r726/execute.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {GATE_BYTES,gate} from '../r76/kit.mjs';
const plan=currentPlan();

test('36 balanced openings, identical schema, paired second prompt differs only in grid',()=>{
  assert.deepEqual(plan,frozenPlan(def));
  const openings=plan.cases.map(c=>request(c));
  assert.equal(new Set(openings.map(r=>r.user)).size,36);
  assert.equal(new Set(openings.map(r=>JSON.stringify(r.format))).size,1);
  for(let i=0;i<3;i++)for(const action of 'ECR')for(const label of 'ABC')
    assert.equal(plan.cases.filter(c=>c.menu[i]===action&&c.letters[i]===label).length,4);
  for(const c of plan.cases)for(const op of 'CR'){
    const prior=c.letters[c.menu.indexOf(op)],b=flip(c.start,op);
    const a=request(c,'shown',prior,b),m=request(c,'masked',prior,b);
    a.user=a.user.replace(/Current grid: .+/,'Current grid: ???/???/???');
    assert.deepEqual(a,m);
  }
});

test('all 512 boards flip one or eight bits and round-trip',()=>{
  for(let n=0;n<512;n++){
    const b=n.toString(2).padStart(9,'0');
    for(const op of 'CR'){
      const t=flip(b,op);
      assert.equal(flip(t,op),b);
      assert.equal([...t].filter((x,i)=>b[i]!==x).length,op==='C'?1:8);
    }
    assert.equal(flip(flip(b,'C'),'R'),flip(flip(b,'R'),'C'));
  }
  assert.throws(()=>flip('000000000','E'));
});

test('all 1923 paired paths, no padding or revival, exact cap',async()=>{
  const item=plan.cases[0]; // A ends, B flips center, C flips ring
  const tails=n=>n===0?['']:['A',...tails(n-1).flatMap(x=>['B'+x,'C'+x])];
  const suffix=tails(4);
  assert.equal(suffix.length,31);
  let count=0;
  assert.deepEqual(await play(item,async arm=>{assert.equal(arm,'first');return 'A';}),{first:'A'});
  for(const first of 'BC')for(const a of suffix)for(const b of suffix){
    const want={first,shown:first+a,masked:first+b};
    const got=await play(item,async(arm,h)=>{
      assert.equal(h,want[arm].slice(0,h.length));
      assert.ok(h.length<want[arm].length);
      return want[arm][h.length];
    });
    assert.deepEqual(got,want);count++;
  }
  assert.equal(count+1,1923);
  await assert.rejects(play(item,async()=>'?'));
});

function offline(root,select,bytes=GATE_BYTES){
  let n=0;
  const deps={freemem:()=>bytes,inventory:async()=>'0.0.0',committed:()=>'0'.repeat(40),
    loaded:async()=>({models:[{name:def.model,digest:def.digest,size:100,size_vram:100,context_length:2048}]}),
    transport:async(args,item)=>{
      const content=item?select(item,n++):'{"ok":true}';
      return {status:200,text:JSON.stringify({model:def.model,done:true,done_reason:'stop',
        message:{role:'assistant',content},prompt_eval_count:144,eval_count:7})};
    }};
  return execute(def,{mode:'run',root,deps});
}
function scratch(t){
  const dir=mkdtempSync(join(tmpdir(),'Fidelity offline 737 '));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}
const choose=action=>item=>JSON.stringify({action:item.letters[item.menu.indexOf(action)]});

for(const action of 'ECR')test('offline execution, SQL and refusal for '+action,async t=>{
  const dir=scratch(t);
  const out=await offline(dir,choose(action));
  assert.equal(out.result.review,'pending');
  const read=file=>readFileSync(join(out.dir,file),'utf8');
  assert.equal(JSON.parse(read('run.json')).simulated,true);
  const rows=read('calls.ndjson').trim().split('\n').map(x=>JSON.parse(x));
  const {paths}=JSON.parse(read('summary.json'));
  const verify=()=>recount(plan,out.runId,rows,paths);
  const result=verify();
  assert.equal(result.tally.calls,action==='E'?37:325);
  assert.equal(result.tally.opening[action],36);
  assert.equal(result.tally.shownCap,action==='E'?0:36);
  assert.equal(result.sqlRows,rows.length-1);
  assert.equal((await offline(dir,choose(action))).code,4);
  rows.push(rows.at(-1));assert.throws(verify);rows.pop();
  assert.throws(()=>admit({...rows[0].reply,content:'\u00a0{"ok":true}'},true));
  for(const bad of ['\u00a0{"action":"B"}','{"action":"A","action":"A"}','{ "action":"AA" }','',"null",'{"action":"Q"}'])
    assert.throws(()=>admit({...rows[1].reply,content:bad}));
  for(const patch of [{error:'timeout'},{role:'user'},{promptTokens:1386},{outputTokens:49},{thinkStripped:true}])
    assert.throws(()=>admit({...rows[1].reply,call:{...rows[1].reply.call,...patch}}));
  if(action!=='E'){
    [rows[2].arm,rows[6].arm]=[rows[6].arm,rows[2].arm];assert.throws(verify);
    [rows[2].arm,rows[6].arm]=[rows[6].arm,rows[2].arm];
    rows[2].request.user+='!!';assert.throws(verify);
  }
  rows.pop();assert.throws(verify);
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
  assert.equal((await offline(dir,choose('E'),GATE_BYTES-1)).code,3);
  assert.ok(!existsSync(join(dir,'qwen3.5_9b')));
  await assert.rejects(offline(dir,()=>'{bad'));
  assert.equal((await offline(dir,choose('E'))).code,4);
});
