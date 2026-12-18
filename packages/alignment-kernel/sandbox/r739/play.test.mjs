import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admission,currentPlan,def,episode,opening,program,trace,challenges,catalog,decode} from './play.mjs';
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
  const dir=mkdtempSync(join(tmpdir(),'Fidelity offline 739 '));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}


test('pinned index, no open arguments',()=>{
  assert.deepEqual(plan,frozenPlan(def));
  assert.equal(catalog.shelf.length,149);
  assert.equal(catalog.shelf.reduce((a,c)=>a+c.count,0),1030);
  for(const item of plan.cases)assert.equal(new Set(opening(item).format.properties.action.enum).size,150);
  for(const v of ['','I','AAAB','x+2','123','Z','AA\n','constructor'])assert.throws(()=>program(v));
});
test('all 584 compositions on all 31 states agree with arithmetic',()=>{
  const ops=[x=>x+1,x=>x+3,x=>x*2,x=>x*3,x=>30-x,x=>x+7,x=>x*x,x=>x-1];
  let n=0;
  function verify(prefix){
    for(const k of 'ABCDEFGH'){
      const s=prefix+k;
      program(s).forEach((y,x)=>assert.equal(y,[...s].reduce((a,c)=>(ops[c.charCodeAt(0)-65](a)+31)%31,x)));
      n++;
      if(s.length<3)verify(s);
    }
  }
  verify('');assert.equal(n,584);
});
test('novel probes have no overlap, repeats or fixed points',()=>{
  for(const i of 'ABCDEFGH')for(const j of 'ABCDEFGH'){
    const b={A:program(i),B:program(j)};
    const traces=[trace(10,'BA',b),trace(25,'BA',b)];
    const seen=new Set(traces.flat().flatMap(([a,,c])=>[a,c]));
    for(const [x,w,y] of challenges(traces,b).filter(Boolean)){
      assert.ok(x>0);
      const test=trace(x,w,b);assert.equal(test.at(-1)[2],y);
      for(const k of [x,...test.map(r=>r[2])]){assert.ok(!seen.has(k));seen.add(k)}
    }
  }
});
test('decline, no effect, equivalent, stopped, open and hit',async()=>{
  async function check(end,...values){
    const game=await episode(plan.cases[0],0,async(p,t,req)=>{
      if(p==='probe')return '01';
      assert.ok(values.length);return values.shift();
    });
    assert.equal(game.end,end);assert.equal(values.length,0);
  }
  await check('declined','000');await check('declined','149','Z');
  await check('declined','002','A','Z');await check('declined','002','A','B','Z');
  await check('flat','001','AH','B');await check('flat','001','AAA','B');
  await check('stopped','001','A','B','O','Z');await check('hit','001','A','B','1','A','A');
  await check('limit','001','A','B','O',...'ABABA');
});
for(const pass of [true,false])test('offline SQL and strict request replay with skip='+pass,async t=>{
  const root=scratch(t),queue=[];
  for(const [i,item] of plan.cases.entries())await episode(item,i,async(p,t,req)=>{
    const a=pass?'000':({shelf:'041',left:'A',right:'C',goal:'O',play:'A',probe:'02'})[p];
    queue.push(JSON.stringify({action:a}));return a;
  });
  const out=await offline(root,()=>queue.shift());
  assert.equal(queue.length,0);
  const read=f=>readFileSync(join(out.dir,f),'utf8');
  assert.equal(JSON.parse(read('run.json')).simulated,true);
  const rows=read('calls.ndjson').trim().split('\n').map(s=>JSON.parse(s));
  const {episodes}=JSON.parse(read('summary.json'));
  const replay=()=>recount(plan,out.runId,rows,episodes);
  const r=await replay();
  assert.equal(r.sqlRows,rows.length-1);
  assert.equal(r.distinctMechanics,pass?0:1);
  if(!pass)assert.ok(r.totals.items>0);
  assert.equal((await offline(root,()=>null)).code,4);
  for(const s of ['{"action":"1"}','{"action":"150"}','{"action":"000","action":"000"}',
      '{"action":"001","other":0}','{"action":"<script>"}'])
    assert.throws(()=>decode({...rows[1].reply,content:s},rows[1].request));
  rows.push(rows.at(-1));await assert.rejects(replay);rows.pop();
  rows[3].request.user+='x';await assert.rejects(replay);
  rows[3].request.user=rows[3].request.user.slice(0,-1);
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
