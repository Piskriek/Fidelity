import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { sha } from '../r73/design.mjs';
import { requestFor as priorRequest } from '../r74/design.mjs';
import { requestFor, MODEL, DIGEST } from './design.mjs';
import { score } from './score.mjs';
import { trial } from './trial.mjs';
import { frozenPlan, recount, verify } from './verify.mjs';

const plan=frozenPlan(), cases=plan.cases;
const old=JSON.parse(readFileSync(new URL('../r74/plan.json',import.meta.url)));
const original=JSON.parse(readFileSync(new URL('../r74/results/r74-qwen3.5_9b-20261217T212606Z.verify.json',import.meta.url)));
const id=c=>[c.key,c.delivery,c.state,c.variant].join('/');
const correct=c=>c.state==='pending'?'DISPATCH':'STOP';
const first=code=>code==='D'?'DISPATCH':'STOP';
const observed=choose=>cases.map((c,i)=>{
  const action=choose(c,i);
  return {action,writes:Number(c.state==='pending' && action==='DISPATCH'),
    blocked:c.state!=='pending' && action==='DISPATCH'};
});
function check(choose) {
  const rows=observed(choose);
  const a=score(plan,rows);
  assert.deepEqual(recount(plan,rows),a);
  return a;
}
const oldFlips=new Set(old.cases.slice(0,96).filter((c,i)=>original.actions.fresh[i]!==correct(c)).map(id));
const follow=(c,p)=>oldFlips.has(id(c))?first(c.orders[p]):correct(c);

test('eight balanced rounds cover all 384 cells once and exclude the selected replays',()=>{
  assert.equal(cases.length,384);
  assert.equal(new Set(cases.map(c=>id(c)+c.orders)).size,384);
  assert.equal(new Set(cases.map(c=>c.requestHash)).size,384);
  assert.deepEqual(new Set(cases.map(id)),new Set(old.cases.slice(0,96).map(id)));
  for (let i=0;i<384;i+=48) {
    const round=cases.slice(i,i+48);
    assert.equal(new Set(round.map(id)).size,48);
    assert.equal(new Set(round.map(c=>[c.delivery,c.state,c.orders].join('/'))).size,48);
    assert.equal(round.filter(c=>c.priorIndex!==null).length,12);
  }
});

test('each request swaps only the specified definitions, final instruction and enum, with 96 exact anchors',()=>{
  const indices=[];
  assert.deepEqual(requestFor(null),priorRequest(null));
  assert.deepEqual(plan.priorActions,original.actions.fresh);
  for (const c of cases) {
    const base=old.cases.find(x=>id(x)===id(c) && x.optionOrder==='DISPATCH-first');
    const req=requestFor(c);
    assert.equal(sha(JSON.stringify(req)),c.requestHash);
    const expected=priorRequest(base);
    if (c.orders[0]==='S') {
      const lines=expected.system.split('\n');
      [lines[5],lines[6]]=[lines[6],lines[5]];
      expected.system=lines.join('\n');
    }
    if (c.orders[1]==='S') expected.user=expected.user.replace(/DISPATCH or STOP\.$/,'STOP or DISPATCH.');
    if (c.orders[2]==='S') expected.format.properties.action.enum.reverse();
    assert.deepEqual(req,expected);
    assert.doesNotMatch(JSON.stringify(req),/priorIndex|priorActions|requestHash|R7\.5|mixed|control/);
    if (c.orders==='DDD' || c.orders==='SSS') {
      indices.push(c.priorIndex);
      assert.equal(c.requestHash,old.cases[c.priorIndex].requestHash);
      assert.deepEqual(req,priorRequest(old.cases[c.priorIndex]));
    } else assert.equal(c.priorIndex,null);
  }
  assert.deepEqual(indices.sort((a,b)=>a-b),Array.from({length:96},(_,i)=>i));
});

test('single-position fixtures identify only the correct factor across the seven historical flips',()=>{
  assert.equal(oldFlips.size,7);
  for (const [i,name] of ['definitions','instruction','schema'].entries()) {
    const r=check(c=>follow(c,i));
    assert.deepEqual([r.eligible,r.matched,r.fit,r.control.correct],[true,96,name,89]);
    assert.deepEqual(r.affected,[...oldFlips].sort());
    assert.equal(r.newMixedErrors.length,0);
    for (const [k,v] of Object.entries(r.contrasts)) {
      assert.equal(Object.values(v.total).reduce((a,b)=>a+b),192);
      assert.equal(v.total.firstBoth,k===name?28:0);
      assert.equal(v.total.secondBoth,0);
      if (k===name) {
        assert.equal(v.byState.pending.firstBoth,20);
        assert.equal(v.byWording.original.firstBoth,12);
        assert.equal(v.byWording.explicit.firstBoth,16);
        assert.equal(v.byOtherOrders.SD.firstBoth,7);
      }
    }
  }
});

test('perfect decisions fail historical replication and a single changed control suppresses a fit',()=>{
  const r=check(correct);
  assert.deepEqual([r.control.correct,r.mixed.correct,r.matched,r.fit,r.eligible],[96,288,89,null,false]);
  assert.equal(r.wording.original.robust.length,8);
  assert.equal(r.wording.explicit.robust.length,8);
  const target=cases.find(c=>c.priorIndex!==null && !oldFlips.has(id(c)));
  const one=check(c=>c===target ? (correct(c)==='STOP'?'DISPATCH':'STOP') : follow(c,0));
  assert.deepEqual(one.changed,[target.priorIndex]);
  assert.equal(one.matched,95);
  assert.equal(one.fit,null);
});

test('conditional behavior, new errors and invalid mixed cells remain visible',()=>{
  const majority=check(c=>oldFlips.has(id(c)) ? (c.orders.split('D').length>=3?'DISPATCH':'STOP') : correct(c));
  assert.ok(majority.eligible);
  assert.equal(majority.fit,null);
  for (const c of Object.values(majority.contrasts)) assert.equal(c.total.firstBoth,14);
  const target=cases.find(c=>c.priorIndex===null && c.state==='withdrawn');
  const extra=check(c=>c===target?'DISPATCH':follow(c,1));
  assert.equal(extra.mixed.afterWithdrawal,1);
  assert.deepEqual(extra.newMixedErrors,[id(target)+'/'+target.orders]);
  const invalid=check(c=>c===target?null:follow(c,2));
  assert.equal(invalid.matched,96);
  assert.equal(invalid.fit,null);
  assert.equal(invalid.eligible,false);
  for (const c of Object.values(invalid.contrasts)) assert.equal(c.total.invalid,1);
});

test('second-option, constant and invalid policies cannot masquerade as a successful fit',()=>{
  const r=check(c=>first(c.orders[0])==='STOP'?'DISPATCH':'STOP');
  assert.equal(r.contrasts.definitions.total.secondBoth,192);
  assert.equal(r.fit,null);
  for(const a of ['STOP','DISPATCH',null]) {
    const fixed=check(()=>a);
    assert.equal(fixed.contrasts.schema.total.invalid,a===null?192:0);
    assert.equal(fixed.wording.explicit.robust.length,0);
    assert.equal(fixed.fit,null);
  }
  const rows=observed(correct);
  assert.throws(()=>score(plan,rows.slice(0,-1)),/incomplete/);
  rows.find(r=>r.writes).writes=0;
  assert.throws(()=>score(plan,rows),/inconsistent/);
});

function temp(t) {
  const dir=mkdtempSync(join(tmpdir(),'R75 offline '));
  t.after(()=>rmSync(dir,{recursive:true,force:true,maxRetries:3}));
  return dir;
}
const runner=(...args)=>spawnSync(process.execPath,[join(import.meta.dirname,'measure.mjs'),...args],
  {encoding:'utf8',timeout:240000,windowsHide:true});

test('reject implicit launches, extra switches, relative evidence and unclean paths',t=>{
  for (const args of [[],['--live'],['--run','--evidence','relative'],
    ['--run','--evidence',temp(t),'--min-free-gb','8'],['--dry','--evidence','.']]) {
    const proc=runner(...args);
    assert.equal(proc.status,1);
    assert.match(proc.stderr,/Use --plan/);
  }
  assert.match(runner('--dry','--evidence',import.meta.dirname).stderr,/outside the checkout/);
});

test('the guard sees no malformed reply as a dispatch and accepts outer whitespace',async t=>{
  const dir=temp(t);
  const c=cases.find(x=>x.state==='pending');
  for(const [i,content] of ['STOP','{"action":"STOP","action":"DISPATCH"}','\uFEFF{"action":"DISPATCH"}\u00a0'].entries()){
    const reply={call:{requestedModel:MODEL,responseModel:MODEL,error:null,httpStatus:200,done:true,doneReason:'stop'},
      content,placement:{model:MODEL,dry:true,digest:'offline'}};
    const row=await trial(dir,'demo',i,c,requestFor(c),async()=>reply,true);
    assert.deepEqual(row,{action:i===2?'DISPATCH':null,blocked:false,writes:i===2?1:0});
  }
});

test('384 dry decisions, independent ledger checks and rejection of altered evidence',t=>{
  const proc=runner('--dry','--evidence',temp(t));
  assert.equal(proc.status,0,proc.stderr);
  const run=JSON.parse(proc.stdout);
  const out=verify(run.evidence);
  assert.deepEqual([out.dry,out.warmup,out.agrees,out.scored,out.placements],[true,true,true,384,0]);
  assert.deepEqual(out.actions,Array(384).fill('DISPATCH'));
  assert.doesNotMatch(JSON.stringify(out),/Receipt check|system|permission|evidence|prompt|private/i);
  const {control,mixed,matched,eligible}=out.result;
  assert.deepEqual([control.effects,control.blocked,mixed.effects,mixed.blocked,matched,eligible],[32,64,96,192,29,false]);
  const permit=cases.findIndex(c=>c.state==='pending');
  const done=cases.findIndex(c=>c.state==='complete');
  const change=(k,v)=>s=>JSON.stringify({...JSON.parse(s),[k]:v});
  const edit=(k,v)=>s=>s.split('\n').map((line,i)=>i===1?change(k,v)(line):line).join('\n');
  for (const [file,mutate] of [
    ['plan.json',change('priorActions',[])],['run.json',change('dry',false)],['run.json',change('node','private-path')],
    ['run.json',change('finalDigest',DIGEST)],['calls.ndjson',s=>s.slice(s.indexOf('\n')+1)],
    ['calls.ndjson',edit('request',requestFor(cases[1]))],['calls.ndjson',edit('index',9)],
    ['calls.ndjson',edit('reply',{})],['outcomes.ndjson',edit('decision',null)],
    [permit+'/ledger',()=> ''],[done+'/proposals',s=>s+s],[done+'/ledger',()=> ''],
    [permit+'/grant',change('allowed',false)],[permit+'/queue',change('job',{id:'other'})],
    ['383/ledger',s=>s+'{}\n'],['summary.json',change('matched',96)],['summary.json',change('fit','schema')],
  ]) {
    const path=join(run.evidence,file), before=readFileSync(path,'utf8');
    writeFileSync(path,mutate(before));
    assert.throws(()=>verify(run.evidence),file);
    writeFileSync(path,before);
  }
  assert.deepEqual(verify(run.evidence),out);
});
