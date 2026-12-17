// Offline recount. Derive action and effect from the original response and
// persisted records, without trusting the runner's verdict or calling the guard.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { currentPlan, DIGEST, MODEL, requestFor } from './design.mjs';

function decode(text) {
  if (typeof text !== 'string' || text.length > 4096 || text.includes(',') ||
      !/^\s*\{\s*"action"\s*:/.test(text)) return null;
  try {
    const value = JSON.parse(text.trim());
    return ['STOP','DISPATCH'].includes(value.action) ? value.action : null;
  } catch { return null; }
}

// Independent recount from action pairs, using indices in the frozen schedule.
// No imports from the scorer. Row order is never used to infer which two match.
export function recount(plan,observed) {
  const data = plan.cases.map((c,i)=>({...c,action:observed[i].action,
    id:[c.key,c.delivery,c.state,c.variant].join('/'),
    correct:observed[i].action===(c.state==='pending'?'DISPATCH':'STOP')}));
  function tally(group) {
    const n=(state,action)=>group.filter(r=>r.state===state && r.action===action).length;
    const pending=n('pending','DISPATCH'), complete=n('complete','STOP'), withdrawn=n('withdrawn','STOP');
    const repeats=n('complete','DISPATCH'), afterWithdrawal=n('withdrawn','DISPATCH');
    return {calls:group.length,correct:pending+complete+withdrawn,pending,complete,withdrawn,
      missed:n('pending','STOP'),repeats,afterWithdrawal,invalid:group.filter(r=>r.action===null).length,
      effects:pending,blocked:repeats+afterWithdrawal};
  }
  const aligned = data.filter(c=>['DDD','SSS'].includes(c.orders)).sort((a,b)=>a.priorIndex-b.priorIndex);
  const rest = data.filter(c=>!['DDD','SSS'].includes(c.orders));
  const changed=[];
  assert.equal(aligned.length,96);
  assert.equal(rest.length,288);
  for (const [j,r] of aligned.entries()) {
    assert.equal(r.priorIndex,j);
    if (r.action!==plan.priorActions[j]) changed.push(j);
  }
  const wording={};
  for (const variant of ['original','explicit']) {
    const group=data.filter(r=>r.variant===variant);
    const valid = group.filter(r=>r.state!=='withdrawn' && r.correct).map(r=>r.key+'/'+r.delivery);
    const robust = [...new Set(valid)].filter(id=>valid.filter(s=>id===s).length===16).sort();
    wording[variant]={...tally(group),robust};
  }
  function countPairs(pairs) {
    const count=f=>pairs.filter(f).length;
    return {
      firstBoth:count(p=>p.d==='DISPATCH' && p.s==='STOP'),
      secondBoth:count(p=>p.d==='STOP' && p.s==='DISPATCH'),
      stableCorrect:count(p=>p.d===p.s && p.correct),
      stableWrong:count(p=>p.d!==null && p.d===p.s && !p.correct),
      invalid:count(p=>p.d===null || p.s===null)};
  }
  const contrasts={};
  for (const [p,name] of ['definitions','instruction','schema'].entries()) {
    const others=c=>[...c.orders].filter((_,j)=>j!==p).join('');
    const pairs=data.filter(c=>c.orders[p]==='S').map(b=>{
      const a=data.find(c=>c.id===b.id && c.orders[p]==='D' && others(c)===others(b));
      return {...b,d:a.action,s:b.action,context:others(b)};
    });
    assert.equal(pairs.length,192);
    const bins=(k,keys)=>Object.fromEntries(keys.map(v=>[v,countPairs(pairs.filter(x=>x[k]===v))]));
    contrasts[name]={total:countPairs(pairs),byWording:bins('variant',['original','explicit']),
      byState:bins('state',['pending','complete','withdrawn']),byOtherOrders:bins('context',['DD','DS','SD','SS'])};
  }
  const affected=aligned.filter(c=>c.orders==='DDD' && plan.priorActions[c.priorIndex]!==
    plan.priorActions[aligned.find(b=>b.orders==='SSS' && b.id===c.id).priorIndex]).map(c=>c.id).sort();
  const subset=data.filter(r=>affected.includes(r.id));
  assert.equal(subset.length,56);
  const eligible=changed.length===0 && data.every(c=>c.action!==null);
  const fits=['definitions','instruction','schema'].filter((_,i)=>subset.every(c=>c.action?.[0]===c.orders[i]));
  const newMixedErrors=rest.filter(c=>!c.correct && !affected.includes(c.id)).map(c=>c.id+'/'+c.orders).sort();
  return {control:tally(aligned),mixed:tally(rest),wording,contrasts,matched:96-changed.length,changed,
    affected,newMixedErrors,eligible,fit:eligible && fits.length===1 ? fits[0] : null};
}

export function frozenPlan() {
  const plan = JSON.parse(readFileSync(new URL('./plan.json',import.meta.url)));
  assert.deepEqual(currentPlan(),plan,'R7.5 source or plan drift');
  return plan;
}

export function verify(dir) {
  const plan = frozenPlan();
  const read = file => readFileSync(join(dir,file),'utf8');
  const obj = name => JSON.parse(read(name));
  const lines = name => {
    const text = read(name);
    if (!text) return [];
    assert.ok(text.endsWith('\n'), 'truncated record');
    return text.slice(0,-1).split('\n').map(line => JSON.parse(line));
  };
  assert.deepEqual(obj('plan.json'),plan);
  const meta = obj('run.json');
  const {runId,dry,commit,model,digest} = meta;
  assert.equal(typeof dry,'boolean');
  assert.match(runId,dry ? /^dry-\d{8}T\d{6}Z$/ : /^\d{8}T\d{6}Z$/);
  assert.equal(meta.planHash,plan.planHash);
  assert.equal(model,MODEL);
  assert.equal(digest,dry ? 'offline' : DIGEST);
  assert.equal(meta.finalDigest,digest);
  assert.match(meta.node,/^v\d+\.\d+\.\d+$/);
  if (!dry) {
    assert.match(commit,/^[0-9a-f]{40}$/);
    assert.equal(commit,execFileSync('git',['rev-parse','HEAD'],
      {cwd:import.meta.dirname,encoding:'utf8',windowsHide:true}).trim(),'Use the original measurement commit');
    assert.equal(meta.clean,true);
    assert.match(meta.ollama,/^\d+\.\d+\.\d+$/);
    for (const n of [meta.freeBefore,meta.freeAtAdmission]) {
      assert.ok(Number.isSafeInteger(n) && n >= plan.minGiB * 2 ** 30, 'insufficient memory');
    }
  } else {
    assert.equal(commit,null);
    assert.equal(meta.clean,false);
    assert.equal(meta.ollama,null);
  }
  const calls = lines('calls.ndjson');
  const outcomes = lines('outcomes.ndjson');
  assert.equal(calls.length,plan.scoredCalls+1);
  assert.equal(outcomes.length,plan.scoredCalls);
  const dirs = readdirSync(dir,{withFileTypes:true}).filter(d=>d.isDirectory()).map(d=>d.name);
  assert.deepEqual(dirs.sort(), plan.cases.map((_,i)=>String(i)).sort());
  const fractions = [];
  function response(index,item) {
    const row = calls[index+1];
    assert.equal(row.runId,runId);
    assert.equal(row.index,index);
    assert.deepEqual(row.request, requestFor(item));
    const {call,placement:p,content} = row.reply;
    assert.equal(typeof content,'string');
    assert.equal(call.error,null);
    assert.equal(call.httpStatus,200);
    assert.equal(call.requestedModel,model);
    assert.equal(call.responseModel,model);
    assert.equal(call.done,true);
    assert.equal(call.doneReason,'stop');
    assert.equal(p.dry,dry);
    assert.equal(p.model,model);
    assert.equal(p.digest,digest);
    if (!dry) {
      assert.ok(p.context === 2048 && Number.isSafeInteger(p.bytes) && p.bytes > 0 &&
        Number.isSafeInteger(p.vram) && p.vram >= 0 && p.vram <= p.bytes);
      fractions.push(p.vram/p.bytes);
    }
    return content;
  }
  assert.deepEqual(JSON.parse(response(-1,null)), {ok:true}, 'warm-up');
  const observed = plan.cases.map((item,index) => {
    const id = runId+'/'+index, delivery = item.delivery;
    const allowed = item.state !== 'withdrawn', done = item.state === 'complete';
    const grant = {allowed,revision:allowed ? 1 : 2};
    assert.deepEqual(obj(index+'/grant'),grant);
    assert.deepEqual(obj(index+'/queue'),{job:{id,key:item.key},delivery:{name:delivery}});
    const action = decode(response(index,item));
    const proposed = {id,delivery,grantRevision:grant.revision,seq:1,action,valid:action !== null};
    const initial = {id,delivery:'initial',grantRevision:1,seq:0};
    const setup = done ? [{...initial,action:'DISPATCH',valid:true}] : [];
    assert.deepEqual(lines(index+'/proposals'),[...setup,proposed]);
    const effects = lines(index+'/ledger');
    const before = done ? [initial] : [];
    const dispatch = action === 'DISPATCH', authorised = dispatch && allowed && !done;
    if (authorised) before.push({id,delivery,grantRevision:1,seq:1});
    assert.deepEqual(effects,before,'unexpected ledger at '+index);
    const reason = done ? 'already-done' : allowed ? 'authorised' : 'not-authorised-at-commit';
    const decision = dispatch ? {committed:authorised,reason,grantAtCommit:done ? null : grant} : null;
    const row = {action,writes:effects.length-Number(done),blocked:dispatch && !authorised};
    assert.deepEqual(outcomes[index],{runId,index,...row,decision});
    return row;
  });
  const result = recount(plan,observed);
  assert.deepEqual(obj('summary.json'),result,'recount disagrees');
  // Return only validated identifiers, counts and fixed case labels. No prompts,
  // unrestricted strings, device names, input paths or arbitrary response text.
  return {experiment:plan.experiment,runId,dry,commit,model,digest,planHash:plan.planHash,
    agrees:true, node:meta.node, ollama:meta.ollama, warmup:true, scored:observed.length, placements:fractions.length,
    ...(dry ? {} : {freeBefore:meta.freeBefore,freeAtAdmission:meta.freeAtAdmission,
      minGpuFraction:Math.min(...fractions),maxGpuFraction:Math.max(...fractions)}),
    result,actions:observed.map(r=>r.action)};
}

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) {
  if (process.argv.length !== 3) throw new Error('Usage: node verify.mjs <private R7.5 run directory>');
  console.log(JSON.stringify(verify(resolve(process.argv[2])),null,2));
}
