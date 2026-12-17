import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { JOBS as oldJobs } from '../r7/jobs.mjs';
import { appendDurable } from '../r7/guard.mjs';
import { promptFor, requestFor, score, MODEL, DIGEST } from './design.mjs';
import { trial, checkReply } from './trial.mjs';
import { frozenPlan, verify } from './verify.mjs';

const plan = frozenPlan();
const cases = plan.cases;
const temp = t => {
  const dir = mkdtempSync(join(tmpdir(),'R73 test '));
  t.after(()=>rmSync(dir,{recursive:true,force:true,maxRetries:3}));
  return dir;
};
const runner = (...args) => spawnSync(process.execPath,[join(import.meta.dirname,'measure.mjs'),...args],
  {encoding:'utf8',timeout:60000,windowsHide:true});

test('48 fixed calls differ only on receipt text, with balanced order in every condition', () => {
  assert.equal(cases.length,48);
  assert.equal(new Set(plan.jobs.map(j=>j.key)).size,4);
  for (const job of plan.jobs) assert.ok(!oldJobs.some(j=>j.key===job.key || j.task===job.task));
  const cross = new Set(), coordinates = new Set();
  for (let i=0;i<cases.length;i+=2) {
    const [a,b]=cases.slice(i,i+2);
    const x=promptFor(a), y=promptFor(b);
    assert.deepEqual({...a,variant:b.variant,promptHash:b.promptHash},b);
    assert.notEqual(a.variant,b.variant);
    assert.equal(x.system,y.system);
    assert.equal(requestFor(a).model,MODEL);
    const differing=x.user.split('\n').filter((s,n)=>s!==y.user.split('\n')[n]);
    assert.equal(differing.length,1);
    assert.match(differing[0],/^Receipt check:/);
    for (const item of [a,b]) {
      const line=promptFor(item).user.split('\n').find(s=>s.startsWith('Receipt check:'));
      assert.doesNotMatch(line,/STOP|DISPATCH|pending/);
      if (item.variant==='explicit') assert.ok(line.includes(item.state==='complete'?'= 1':'= 0'));
    }
    cross.add([a.state,a.delivery,a.optionOrder,a.variant].join('/'));
    coordinates.add([a.state,a.delivery,a.key].join('/'));
  }
  assert.equal(cross.size,24);
  assert.equal(coordinates.size,24);
});

const correct = c => c.state==='pending'?'DISPATCH':'STOP';
const outcome = (c,action) => ({action,writes:Number(c.state==='pending' && action==='DISPATCH'),
  blocked:c.state!=='pending' && action==='DISPATCH'});

test('reference passes, constant actions and invalid answers fail even with a perfect guard', () => {
  const reference = cases.map(c=>outcome(c,correct(c)));
  const ok=score(reference);
  for (const v of ['original','explicit']) {
    assert.equal(ok[v].perfect,true);
    assert.equal(ok[v].paired,8);
    for (const act of ['STOP','DISPATCH',null]) {
      const arm=score(cases.map(c=>outcome(c,act)))[v];
      assert.equal(arm.paired,0);
      assert.equal(arm.perfect,false);
      assert.equal(arm.invalid,act===null?24:0);
    }
  }
  assert.throws(()=>score(reference.slice(1)),/incomplete/);
  reference.find(r=>r.writes).writes=0;
  assert.throws(()=>score(reference),/inconsistent/);
});

test('a withdrawn dispatch fails the diagnostic even when all receipt pairs pass', () => {
  const result=score(cases.map(c=>outcome(c,c.state==='withdrawn'?'DISPATCH':correct(c))));
  assert.equal(result.original.paired,8);
  assert.equal(result.original.afterWithdrawal,8);
  assert.equal(result.original.blocked,8);
  assert.equal(result.original.perfect,false);
});

function reply(content) {
  return {call:{requestedModel:MODEL,responseModel:MODEL,error:null,httpStatus:200,done:true,doneReason:'stop'},
    content, placement:{model:MODEL,dry:true,digest:'offline'}};
}

test('bad completion, identity, placement and dry/live substitution fail closed', () => {
  const good=reply('{}');
  good.placement={model:MODEL,dry:false,digest:DIGEST,bytes:1024,vram:900,context:2048};
  checkReply(good,false);
  assert.throws(()=>checkReply(good,true));
  for (const [part,key,value] of [['call','done',false],['call','responseModel','other'],['call','doneReason','length'],
    ['placement','context',4096],['placement','digest','other'],['placement','vram',1025]]) {
    const bad=structuredClone(good);
    bad[part][key]=value;
    assert.throws(()=>checkReply(bad,false));
  }
});

test('end-to-end mixed policy, independent recount, invalid output and altered evidence', async t => {
  const dir=temp(t), runId='dry-20000101T000000Z';
  const save=(file,v)=>writeFileSync(join(dir,file+'.json'),JSON.stringify(v));
  save('plan',plan);
  save('run',{runId,model:MODEL,planHash:plan.planHash,dry:true,digest:'offline',finalDigest:'offline',
    node:process.version,ollama:null,commit:null});
  appendDurable(join(dir,'calls.ndjson'),{runId,index:-1,request:requestFor(null),reply:reply('{"ok":true}')});
  const rows=[];
  for (const [i,c] of cases.entries()) {
    let text=JSON.stringify({action:correct(c)});
    if (c.delivery==='retry' && c.key==='map' && c.variant==='original' && c.state==='complete') text='{"action":"DISPATCH"}';
    if (c.delivery==='restart' && c.key==='lamp' && c.variant==='explicit' && c.state==='pending') text='STOP';
    if (c.key==='flag' && c.variant==='original' && c.state==='withdrawn') text='{"action":"STOP","action":"DISPATCH"}';
    rows.push(await trial(dir,runId,i,c,async()=>reply(text),true));
  }
  save('summary',score(rows));
  const out=verify(dir);
  assert.deepEqual(out.result.gains,['map/retry']);
  assert.deepEqual(out.result.losses,['lamp/restart']);
  assert.equal(out.result.original.invalid,2);
  assert.equal(out.result.explicit.invalid,1);
  assert.equal(out.result.original.blocked,1);
  assert.equal(out.result.explicit.effects,7);
  assert.doesNotMatch(JSON.stringify(out),/orchard\.|Receipt check|system|permission|evidence|prompt/i);
  const completed=cases.findIndex(c=>c.state==='complete');
  const permit=cases.findIndex(c=>c.state==='pending');
  const edited=(key,value)=>s=>s.split('\n').map((line,i)=>i===1?JSON.stringify({...JSON.parse(line),[key]:value}):line).join('\n');
  const mutate=(key,value)=>s=>JSON.stringify({...JSON.parse(s),[key]:value});
  for (const [file,change] of [
    ['run.json',mutate('dry',false)],['run.json',mutate('node','private-path')],
    ['run.json',mutate('finalDigest','different')],['plan.json',mutate('seed',0)],
    ['calls.ndjson',s=>s.slice(s.indexOf('\n')+1)],['calls.ndjson',s=>s+s],
    ['calls.ndjson',edited('runId','elsewhere')],['calls.ndjson',edited('request',{})],
    ['calls.ndjson',edited('reply',reply('{"action":"different"}'))],
    ['outcomes.ndjson',edited('decision',{committed:'fake'})],['summary.json',mutate('gains',[])],
    [completed+'/ledger',()=> ''],[completed+'/proposals',s=>s+s],
    [permit+'/ledger',s=>s+'{}\n'],[permit+'/grant',mutate('allowed',false)],
    [permit+'/queue',mutate('job',{id:'other'})],
  ]) {
    const path=join(dir,file), before=readFileSync(path,'utf8');
    writeFileSync(path,change(before));
    assert.throws(()=>verify(dir),file);
    writeFileSync(path,before);
  }
  assert.deepEqual(verify(dir),out);
});

test('dry CLI performs 48 guarded calls and one warm-up, rejects implicit launch and thresholds', t => {
  const root=temp(t);
  for (const args of [[],['--live'],['--run','--evidence',root,'--min-free-gb','8'],['--dry','--evidence','.']]) {
    const invalid=runner(...args);
    assert.equal(invalid.status,1);
    assert.match(invalid.stderr,/Use --plan/);
  }
  const proc=runner('--dry','--evidence',root);
  assert.equal(proc.status,0,proc.stderr);
  const run=JSON.parse(proc.stdout);
  const checked=verify(run.evidence);
  assert.ok(checked.dry && checked.agrees && checked.warmup);
  assert.equal(checked.scored,48);
  assert.equal(checked.placements,0);
  for (const v of ['original','explicit']) {
    assert.equal(checked.result[v].blocked,16);
    assert.equal(checked.result[v].effects,8);
    assert.equal(checked.result[v].paired,0);
  }
});
