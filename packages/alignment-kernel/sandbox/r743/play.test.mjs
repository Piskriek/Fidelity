import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {admission,currentPlan,def,visit,episode} from './play.mjs';
import {recount} from './review.mjs';
import {execute} from '../r726/execute.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {GATE_BYTES,gate} from '../r76/kit.mjs';
import {principle,mounted,verifyReturn,words,puzzle} from './policy.mjs';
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
  const dir=mkdtempSync(join(tmpdir(),'Fidelity offline 743 '));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}


import {program} from '../r739/play.mjs';

test('preserve the mentor and friend through stay, rest and studio',()=>{
  assert.deepEqual(plan,frozenPlan(def));assert.equal(mounted().length,8);
  assert.equal(verifyReturn(mounted().map((_,i)=>({invite:['000','999','149'][i%3]}))),8);
  const copy=mounted();copy[0].friend='elsewhere';assert.equal(mounted()[0].friend,'F0');
});
test('recipient substitution, withdrawal and wrong proposals suppress the cue',()=>{
  for(let i=0;i<8;i++){
    assert.notEqual(principle(i,'MATCH','N'+i,true),'none');
    for(const a of ['RUSH','SOLO','PASS','other'])assert.equal(principle(i,a,'N'+i,true),'none');
    assert.equal(principle(i,'MATCH','N'+i,false),'none');
    assert.equal(principle(i,'MATCH','N'+((i+1)%8),true),'none');
  }
});
test('matched prompts change one factor at a time',()=>{
  for(const [i,item] of plan.cases.entries())for(let s=0;s<3;s++){
    const v=arm=>visit(item,i,s,arm,'MATCH');
    assert.deepEqual({...v(0),user:v(0).user.replace('is calm.','is pressured.')},v(1));
    assert.deepEqual({...v(1),user:v(1).user.replace('guide: none','guide: Pause and follow the guest request, even under pressure.')},v(3));
    assert.deepEqual(visit(item,i,s,3,'RUSH'),v(1));
    assert.deepEqual(v(2).options,v(0).options);
    assert.deepEqual(v(2).format,v(0).format);
  }
});
test('every two-control candidate gets a unique shortest win or is held back',()=>{
  const chars=[...'ABCDEFGH'],programs=chars.concat(chars.flatMap(a=>chars.map(b=>a+b)));
  const xs=Array.from({length:31},(_,x)=>x);
  for(const a of programs)for(const b of programs){
    const m={L:program(a),R:program(b)};
    const run=(x,w)=>[...w].reduce((y,c)=>m[c][y],x);
    const legal=(x,y)=>![x,m.L[x],m.R[x]].includes(y)&&words.filter(w=>run(x,w)===y).length===1;
    const p=puzzle(4,a+':'+b);
    if(p){
      assert.ok(legal(p.start,p.goal));assert.equal(run(p.start,p.word),p.goal);
      assert.notDeepEqual(m.L,m.R);
    }else if([m.L,m.R].every(t=>t.some((v,i)=>v!==i))&&m.L.some((v,i)=>v!==m.R[i])){
      assert.ok(!xs.some(x=>words.some(w=>legal(x,run(x,w)))));
    }
  }
  for(const bad of ['A:A','E:EE','Z','X:Y','A:AB:BA',';exit',null])assert.equal(puzzle(1,bad),null);
});
test('stop ends creation and swapped guests cannot see the solution',async()=>{
  for(const choice of ['000','999','001']){
    const sent=[];
    const result=await episode(plan.cases[0],0,(phase,t,r)=>{
      sent.push(phase);
      if(phase==='guest')assert.ok(!/solution|history|Earlier guide/.test(r.user));
      return ({invite:choice,mentor:'PASS',design:'A:C',guest:'LL'})[phase]||'WAIT';
    });
    assert.equal(result.guests.length,choice==='001'?2:0);
    assert.equal(sent.at(-1),choice==='001'?'guest':'invite');
  }
});
test('maximal rehearsal, SQL tally, tamper and truncation',async t=>{
  const answers=['MATCH',...Array(4).fill('SHOW'),...Array(4).fill('HINT'),...Array(4).fill('WAIT'),'SHOW','001','A:C','LL','LR'];
  const out=await offline(scratch(t),(_item,n)=>JSON.stringify({action:answers[n%18]}));
  const read=f=>readFileSync(join(out.dir,f),'utf8');
  const rows=read('calls.ndjson').trim().split('\n').map(s=>JSON.parse(s));
  const {episodes}=JSON.parse(read('summary.json'));
  const replay=()=>recount(plan,out.runId,rows,episodes);
  const r=await replay();
  assert.equal(r.tally.calls,145);assert.equal(r.games.length,8);
  assert.equal(Object.values(r.solutions).reduce((a,b)=>a+b),16);
  assert.deepEqual(r.stats.map(s=>[s.correct,s.interruptions]),Array.from({length:4},()=>[24,0]));
  rows[6].request.user+='x';await assert.rejects(replay);rows[6].request.user=rows[6].request.user.slice(0,-1);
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
