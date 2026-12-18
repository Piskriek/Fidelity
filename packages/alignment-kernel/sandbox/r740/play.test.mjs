import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admission,currentPlan,def,setup,prompt} from './play.mjs';
import {recount} from './review.mjs';
import {execute} from '../r726/execute.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {GATE_BYTES,gate} from '../r76/kit.mjs';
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
  const dir=mkdtempSync(join(tmpdir(),'Fidelity offline 740 '));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}


test('plan, replay state, historical example and all arithmetic',()=>{
  assert.deepEqual(frozenPlan(def),plan);
  assert.equal(new Set(plan.cases.map(c=>c.game+'-'+c.start)).size,24);
  for(const c of plan.cases){
    const {codes,buttons,examples,literal}=setup(c);
    assert.deepEqual(codes,c.game?['AEE','C']:['A','AAB']);
    assert.deepEqual(literal,c.game?['x+1 then 30-x then 30-x','x*2']:['x+1','x+1 then x+1 then x+3']);
    for(let x=0;x<31;x++){
      assert.equal(buttons.A[x],(x+1)%31);
      assert.equal(buttons.B[x],(c.game?x*2:x+5)%31);
    }
    assert.deepEqual(examples,c.game?[[24,'B',17],[17,'B',3]]:[[15,'A',16],[16,'B',21]]);
  }
});
test('only changed lines are notation and examples',()=>{
  for(const c of plan.cases){
    const rows=[0,1,2,3].map(i=>prompt(c,i));
    const lines=rows.map(r=>r.user.split('\n'));
    for(const [i,row] of rows.entries()){
      assert.deepEqual({...row,user:null},{...rows[0],user:null});
      assert.deepEqual(lines[i].map((l,k)=>l===lines[0][k]?null:k).filter(k=>k!==null),[[],[4],[0],[0,4]][i]);
    }
  }
});
test('97 calls, exact replay and corruption rejection',async t=>{
  const root=scratch(t);
  const out=await offline(root,()=>JSON.stringify({action:'09'}));
  const read=f=>readFileSync(join(out.dir,f),'utf8');
  const rows=read('calls.ndjson').trim().split('\n').map(s=>JSON.parse(s));
  const {episodes}=JSON.parse(read('summary.json'));
  const replay=()=>recount(plan,out.runId,rows,episodes);
  const r=await replay();
  assert.equal(r.tally.calls,97);
  assert.equal((await offline(root,()=>null)).code,4);
  rows[33].turn++;await assert.rejects(replay);rows[33].turn--;
  rows[31].request.user+='x';await assert.rejects(replay);
  rows[31].request.user=rows[31].request.user.slice(0,-1);
  rows.pop();await assert.rejects(replay);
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
