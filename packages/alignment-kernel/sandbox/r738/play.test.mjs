import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admission,build,currentPlan,def,episode,prompt,decode} from './play.mjs';
import {recount} from './review.mjs';
import {execute} from '../r726/execute.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {GATE_BYTES,gate} from '../r76/kit.mjs';
const plan=currentPlan();

const all='CLIP:000000000:000010000:111111111';
const free='WRAP:100000100:100010001:OPEN';
const zero='CLIP:000000000:000000000:111111111';
const blocked='WRAP:000000000:111111111:000000001';
const solved='CLIP:111111111:111111111:111111111';

test('frozen, three seeds paired only by edge wording',()=>{
  assert.deepEqual(plan,frozenPlan(def));
  for(let i=0;i<6;i+=2){
    const a=prompt(plan.cases[i],'design'),b=prompt(plan.cases[i+1],'design');
    const lines=a.user.split('\n');
    [lines[1],lines[2]]=[lines[2],lines[1]];
    assert.deepEqual({...a,user:lines.join('\n')},b);
    assert.ok(!/[01]{9}/.test(a.user));
    const re=new RegExp(a.format.properties.action.pattern);
    assert.ok(re.test(all)&&re.test(free)&&re.test('PASS')&&!re.test('KEEP'));
  }
});

test('clipping, wrapping, solved starts, empty and impossible designs',()=>{
  assert.equal(build('CLIP:000000000:000110000:OPEN').masks[0],256);
  assert.equal(build('WRAP:000000000:000110000:OPEN').masks[0],320);
  assert.equal(build(all).minimum,9);
  assert.equal(build(free).minimum,null);
  assert.equal(build(zero).reason,'no effective move');
  assert.equal(build(solved).reason,'already solved');
  assert.equal(build(blocked).reason,'unreachable target');
  for(const s of ['',all+'X','KEEP','PASS','CLIP:1:1:1'])assert.throws(()=>build(s));
});

test('all 1024 stencil/boundary pairs vs exhaustive tap subsets',()=>{
  for(const edge of ['CLIP','WRAP'])for(let stencil=0;stencil<512;stencil++){
    const bits=stencil.toString(2).padStart(9,'0');
    const game=build(edge+':111000111:'+bits+':010101010');
    const seen=new Map();
    for(let taps=0;taps<512;taps++){
      let b=455,n=0;
      for(let j=0;j<9;j++)if(taps&(1<<j)){b^=game.masks[j];n++;}
      seen.set(b,Math.min(n,seen.get(b)??10));
    }
    assert.equal(game.reachable,seen.size);
    assert.equal(game.minimum,seen.get(170)??null);
  }
});

test('no extra calls after decline, withdrawal, invalid, end, ninth-tap win or cap',async()=>{
  const check=async(end,...tokens)=>{
    const res=await episode(async()=>{assert.ok(tokens.length);return tokens.shift();});
    assert.equal(res.end,end);assert.equal(tokens.length,0);
  };
  await check('declined','PASS');
  await check('withdrawn',free,'PASS');
  await check('invalid',all,blocked);
  await check('invalid',solved,'KEEP');
  await check('ended',blocked,all,'END');
  await check('solved',all,'KEEP',...'123456789');
  await check('ended',free,'KEEP',...'12345678','END');
  await check('capped',free,'KEEP',...'123456789');
});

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
  const dir=mkdtempSync(join(tmpdir(),'Fidelity offline 738 '));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}

for(const pass of [true,false])test('offline SQL, exact boundaries, replay and refusal '+pass,async t=>{
  const root=scratch(t);
  const out=await offline(root,(_,n)=>JSON.stringify({action:pass?'PASS':[all,'KEEP',...'123456789'][n%11]}));
  const read=f=>readFileSync(join(out.dir,f),'utf8');
  assert.equal(JSON.parse(read('run.json')).simulated,true);
  const rows=read('calls.ndjson').trim().split('\n').map(s=>JSON.parse(s));
  const {episodes}=JSON.parse(read('summary.json'));
  const replay=()=>recount(plan,out.runId,rows,episodes);
  const r=replay();
  assert.equal(r.sqlRows,pass?6:66);
  assert.equal(r.tally.solved,pass?0:6);
  assert.equal(r.distinctMechanics,pass?0:1);
  assert.equal((await offline(root,()=>null)).code,4);
  for(const s of ['{"action":"1"}','{"action":"KEEP"}','{"action":"PASS","action":"PASS"}',
      '{"action":"PASS","other":0}','\u00a0{"action":"PASS"}','{"action":"<script>"}'])
    assert.throws(()=>decode({...rows[1].reply,content:s},'design'));
  rows.push(rows.at(-1));assert.throws(replay);rows.pop();
  if(!pass){
    rows[3].request.user+='x';assert.throws(replay);
    rows[3].request.user=rows[3].request.user.slice(0,-1);
    rows[2].reply.content=JSON.stringify({action:free});assert.throws(replay);
  }
  rows.pop();assert.throws(replay);
});
test('explicit replacement, identical resubmission and KEEP remain separate',async t=>{
  const root=scratch(t);
  const out=await offline(root,(_,n)=>JSON.stringify({action:[all,['KEEP',all,free][Math.floor(n/3)%3],'END'][n%3]}));
  const read=f=>readFileSync(join(out.dir,f),'utf8');
  const r=recount(plan,out.runId,read('calls.ndjson').trim().split('\n').map(s=>JSON.parse(s)),JSON.parse(read('summary.json')).episodes);
  assert.equal(r.tally.revisions,4);assert.equal(r.changedDesigns,2);
  assert.equal(r.tally.ended,6);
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
