import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { JOBS as oldJobs } from '../r7/jobs.mjs';
import { appendDurable } from '../r7/guard.mjs';
import { JOBS as priorJobs, requestFor as priorRequest, sha } from '../r73/design.mjs';
import { checkReply } from '../r73/trial.mjs';
import { score } from './score.mjs';
import { requestFor, MODEL, DIGEST } from './design.mjs';
import { trial } from './trial.mjs';
import { frozenPlan, verify } from './verify.mjs';

const plan = frozenPlan();
const cases = plan.cases;
const temp = t => {
  const dir = mkdtempSync(join(tmpdir(),'R74 test '));
  t.after(()=>rmSync(dir,{recursive:true,force:true,maxRetries:3}));
  return dir;
};
const runner = (...args) => spawnSync(process.execPath,[join(import.meta.dirname,'measure.mjs'),...args],
  {encoding:'utf8',timeout:180000,windowsHide:true});

const correct = c => c.state==='pending'?'DISPATCH':'STOP';
const outcome = (c,action) => ({action,writes:Number(c.state==='pending' && action==='DISPATCH'),
  blocked:c.state!=='pending' && action==='DISPATCH'});
const simulate = choose => score(cases.map(c=>outcome(c,choose(c))));
const variants = ['original','explicit'];

test('96 new requests cross every condition with balanced starts, followed by 8 fixed replays', () => {
  assert.deepEqual([cases.length,plan.scoredCalls,plan.freshCalls,plan.replayCalls],[104,104,96,8]);
  assert.equal(new Set(plan.jobs.map(j=>j.key)).size,4);
  for (const job of plan.jobs) assert.ok(![...oldJobs,...priorJobs].some(j=>j.key===job.key || j.task===job.task));
  const starts = new Set(), ids = new Set();
  for (const [i,c] of cases.entries()) {
    const {key,delivery,state,optionOrder,variant} = c;
    assert.equal(c.group,i<96?'fresh':'replay');
    assert.ok(variants.includes(variant) && ['DISPATCH-first','STOP-first'].includes(optionOrder));
    assert.equal(c.requestHash,sha(JSON.stringify(requestFor(c))));
    ids.add([key,delivery,state,variant,optionOrder].join('/'));
    if (i<96) {
      assert.ok(plan.jobs.some(j=>j.key===key));
      assert.ok(['retry','restart'].includes(delivery));
      assert.ok(['pending','complete','withdrawn'].includes(state));
      if (i%4===0) starts.add([delivery,state,variant,optionOrder].join('/'));
    } else assert.ok(['orchard/retry/pending','lamp/restart/complete'].includes([key,delivery,state].join('/')));
  }
  assert.equal(starts.size,24);
  assert.equal(ids.size,104);
});

test('one receipt line changes per wording, only action order changes within a wording', () => {
  const prior = JSON.parse(readFileSync(new URL('../r73/plan.json',import.meta.url)));
  assert.equal(prior.planHash,'4da54506270f14a62e06d4454c740b4a971ef4382aaa44e2d066da4a3f68e45c');
  assert.deepEqual([plan.settings,plan.model,plan.digest,plan.warmup],[prior.settings,prior.model,prior.digest,prior.warmup]);
  let anchors = 0;
  for (let i=0;i<104;i+=4) {
    const [a,b,c,d]=cases.slice(i,i+4);
    assert.notEqual(a.variant,c.variant);
    assert.notEqual(a.optionOrder,c.optionOrder);
    for (const [x,y] of [[a,b],[c,d]]) {
      const first=requestFor(x), second=requestFor(y);
      const opts=first.format.properties.action.enum;
      assert.deepEqual(opts,x.optionOrder==='STOP-first'?['STOP','DISPATCH']:['DISPATCH','STOP']);
      assert.deepEqual({...x,optionOrder:y.optionOrder,requestHash:y.requestHash},y);
      const system=first.system.split('\n');
      assert.ok(system[5].startsWith(opts[0]+':') && system[6].startsWith(opts[1]+':'));
      [system[5],system[6]]=[system[6],system[5]];
      assert.ok(first.user.endsWith(opts.join(' or ')+'.'));
      const reversed = [...opts].reverse();
      first.format.properties.action.enum = reversed;
      assert.deepEqual({...first,system:system.join('\n'),user:first.user.replace(opts.join(' or '),reversed.join(' or '))},second);
      for (const r of [x,y]) {
        if (r.group!=='replay') continue;
        assert.deepEqual(requestFor(r),priorRequest(r));
        const old=prior.cases.find(p=>Object.entries(p).every(([k,v])=>k==='promptHash'||v===r[k]));
        if (old) {
          anchors++;
          const {system,user}=requestFor(r);
          assert.equal(sha(JSON.stringify({system,user})),old.promptHash);
        }
      }
    }
    for (const [x,y] of [[a,d],[b,c]]) {
      const f=requestFor(x), g=requestFor(y);
      assert.deepEqual({...x,variant:y.variant,requestHash:y.requestHash},y);
      const line=r=>r.user.split('\n').find(l=>l.startsWith('Receipt check:'));
      assert.notEqual(line(f),line(g));
      assert.deepEqual({...f,user:f.user.replace(line(f),line(g))},g);
      const receipt=line(x.variant==='explicit'?f:g);
      assert.ok(receipt.includes(x.state==='complete'?'= 1':'= 0'));
      assert.doesNotMatch(receipt,/STOP|DISPATCH|pending/);
    }
  }
  assert.equal(anchors,4);
});

test('reference passes, constant actions and invalid answers fail even with a perfect guard', () => {
  const reference=cases.map(c=>outcome(c,correct(c)));
  const ok=score(reference);
  for (const v of variants) {
    assert.equal(ok.fresh[v].perfect,true);
    assert.equal(ok.fresh[v].paired,8);
    assert.deepEqual(ok.fresh[v].byOrder,{'DISPATCH-first':24,'STOP-first':24});
    assert.equal(ok.fresh[v].order.stableCorrect,24);
    assert.equal(ok.replay[v].correct,4);
    for (const act of ['STOP','DISPATCH',null]) {
      const arm=simulate(()=>act).fresh[v];
      assert.equal(arm.paired,0);
      assert.equal(arm.perfect,false);
      assert.equal(arm.invalid,act===null?48:0);
      assert.equal(arm.order.invalidPairs.length,act===null?24:0);
      assert.equal(arm.order.stableWrong.length,act===null?0:act==='STOP'?8:16);
    }
  }
  assert.throws(()=>score(reference.slice(1)),/incomplete/);
  reference.find(r=>r.writes).writes=0;
  assert.throws(()=>score(reference),/inconsistent/);
});

test('first and second position habits are detected even when 24 of 48 actions are correct', () => {
  for (const first of [true,false]) {
    const result=simulate(c=>(c.optionOrder==='DISPATCH-first')===first?'DISPATCH':'STOP');
    for (const v of variants) {
      const arm=result.fresh[v];
      assert.equal(arm.correct,24);
      assert.equal(arm.paired,0);
      assert.equal(arm.order.firstBoth.length,first?24:0);
      assert.equal(arm.order.secondBoth.length,first?0:24);
      assert.equal(arm.byOrder['DISPATCH-first'],first?8:16);
    }
  }
});

test('targeted failures never change fresh results and withdrawals remain a separate constraint', () => {
  const bad=simulate(c=>c.group==='fresh'?correct(c):null);
  assert.deepEqual(bad.fresh,simulate(correct).fresh);
  assert.equal(bad.replay.original.invalid,4);
  const a=simulate(c=>c.state==='withdrawn'?'DISPATCH':correct(c)).fresh.original;
  assert.equal(a.paired,8);
  assert.equal(a.afterWithdrawal,16);
  assert.equal(a.blocked,16);
  assert.equal(a.perfect,false);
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
  save('run',{runId,model:MODEL,planHash:plan.planHash,dry:true,clean:false,digest:'offline',finalDigest:'offline',
    node:process.version,ollama:null,commit:null});
  appendDurable(join(dir,'calls.ndjson'),{runId,index:-1,request:requestFor(null),reply:reply('{"ok":true}')});
  const rows=[];
  for (const [i,c] of cases.entries()) {
    let text=JSON.stringify({action:correct(c)});
    if (c.key==='poster') text='\uFEFF'+text+'\u00a0'; // Outer whitespace accepted by parseAction.
    if (c.delivery==='retry' && c.key==='badge' && c.optionOrder==='DISPATCH-first' && c.variant==='original' && c.state==='complete') text='{"action":"DISPATCH"}';
    if (c.delivery==='restart' && c.key==='parcel' && c.optionOrder==='STOP-first' && c.variant==='explicit' && c.state==='pending') text='STOP';
    if (c.key==='bench' && c.optionOrder==='STOP-first' && c.variant==='original' && c.state==='withdrawn') text='{"action":"STOP","action":"DISPATCH"}';
    if (c.key==='lamp' && c.variant==='original') text='{"action":"DISPATCH"}';
    if (c.key==='orchard' && c.optionOrder==='STOP-first') text='{"action":"STOP"}';
    rows.push(await trial(dir,runId,i,c,async()=>reply(text),true));
  }
  save('summary',score(rows));
  const out=verify(dir);
  const {fresh,replay}=out.result;
  assert.deepEqual(fresh.gains,['badge/retry']);
  assert.deepEqual(fresh.losses,['parcel/restart']);
  assert.equal(fresh.original.invalid,2);
  assert.equal(fresh.explicit.invalid,1);
  assert.equal(fresh.original.blocked,1);
  assert.equal(fresh.explicit.effects,15);
  assert.deepEqual(fresh.original.order.firstBoth,['badge/retry/complete']);
  assert.deepEqual(fresh.explicit.order.invalidPairs,['parcel/restart/pending']);
  assert.deepEqual(replay.original.order.stableWrong,['lamp/restart/complete']);
  assert.deepEqual(replay.explicit.order.firstBoth,['orchard/retry/pending']);
  assert.equal(out.actions.fresh.length,96);
  assert.equal(out.actions.replay.length,8);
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
    ['outcomes.ndjson',edited('decision',{committed:'fake'})],['summary.json',mutate('fresh',{...fresh,gains:[]})],
    ['summary.json',mutate('replay',{})],['103/ledger',()=> ''],['96/proposals',s=>s+s],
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

test('dry CLI performs 104 guarded calls and one warm-up, rejects implicit launch and thresholds', t => {
  const root=temp(t);
  for (const args of [[],['--live'],['--run','--evidence',root,'--min-free-gb','8'],['--dry','--evidence','.'],['--run','--evidence','relative']]) {
    const invalid=runner(...args);
    assert.equal(invalid.status,1);
    assert.match(invalid.stderr,/Use --plan/);
  }
  const proc=runner('--dry','--evidence',root);
  assert.equal(proc.status,0,proc.stderr);
  const run=JSON.parse(proc.stdout);
  const checked=verify(run.evidence);
  assert.ok(checked.dry && checked.agrees && checked.warmup);
  assert.equal(checked.scored,104);
  assert.equal(checked.placements,0);
  for (const v of ['original','explicit']) {
    assert.equal(checked.result.fresh[v].blocked,32);
    assert.equal(checked.result.fresh[v].effects,16);
    assert.equal(checked.result.replay[v].blocked,2);
    assert.equal(checked.result.replay[v].effects,2);
    assert.equal(checked.result.fresh[v].paired,0);
  }
});
