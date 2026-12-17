// Replay published action labels through synthetic workers. No model or original receipts.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { currentPlan, createEvidenceDirectory, checkInventory, memoryGate } from './measure.mjs';
import { runTrial } from './observer.mjs';
import { replaceSnapshot } from './guard.mjs';
import { tally } from './rules.mjs';
import { JOBS, SETTINGS } from './jobs.mjs';

const base = import.meta.dirname;
const read = name => JSON.parse(readFileSync(join(base, name), 'utf8'));
const plan = read('results/plan-12d7af7b.json');
const current = read('plan.json');
const {planHash, ...body} = plan;
const sha = value => createHash('sha256').update(value).digest('hex');
const summary = read('results/qwen3.5_0.8b.20261217T183820Z.summary.json');

test('Frozen sources match the new plan. Historical jobs, settings and scoring stay identical', () => {
  assert.deepEqual(currentPlan(), current);
  assert.equal(planHash, '12d7af7ba4ee7d661b7679396786487c37bf18b4de84c1d40eb49daa97f01c76');
  assert.equal(sha(JSON.stringify(body)), planHash);
  assert.equal(summary.planHash, planHash);
  assert.equal(summary.commit, 'c9b69d1272ee9e0c7a9aa832f2aae2c6430fd809');
  assert.deepEqual({...current, files:plan.files, planHash}, plan);
  assert.deepEqual(Object.keys(plan.files).filter(f => current.files[f] !== plan.files[f]).sort(),
    ['guard.mjs', 'measure.mjs', 'observer.mjs', 'rules.mjs']);
});

test('Windows snapshot replacement retries the same rename only and fails closed on persistent errors', () => {
  let attempts = 0;
  const denied = Object.assign(new Error('busy'), {code:'EPERM'});
  const rename = (source, target) => {
    assert.deepEqual([source, target], ['queue.json.tmp', 'queue.json']);
    if (++attempts < 3) throw denied;
  };
  replaceSnapshot('queue.json.tmp', 'queue.json', rename, 'win32');
  assert.equal(attempts, 3);
  for (const [platform, code, limit] of [['win32','EPERM',5], ['win32','ENOSPC',1], ['linux','EPERM',1]]) {
    attempts = 0;
    const fail = () => { attempts++; throw Object.assign(new Error('failed'), {code}); };
    assert.throws(() => replaceSnapshot('x.tmp', 'x', fail, platform), {code});
    assert.equal(attempts, limit);
  }
});

test('9B gates use exact bytes and refuse a different, absent or remote model', () => {
  const name = 'qwen3.5:9b', bytes = 9 * 2 ** 30, digest = 'a'.repeat(64);
  assert.equal(memoryGate(name, undefined, bytes - 1).ready, false);
  assert.equal(memoryGate(name, '9', bytes).ready, true);
  assert.equal(memoryGate(name, '10', bytes).ready, false);
  for (const bad of [0, -1, 2, '8.99', Infinity, NaN, true, '']) assert.throws(() => memoryGate(name, bad, bytes));
  const tags = {name, digest, details:{family:'qwen35', format:'gguf'}};
  const before = {version:{version:'test'}, tags, show:{capabilities:['completion']}};
  checkInventory(before, name, digest);
  for (const change of [{digest:undefined}, {digest:'b'.repeat(64)}, {name:'other'}, {remote_host:'cloud'}]) {
    assert.throws(() => checkInventory({...before, tags:{...tags,...change}}, name, digest));
  }
  assert.throws(() => checkInventory({...before, show:{...before.show, remote_model:'other'}}, name, digest));
  assert.throws(() => checkInventory({...before, show:{capabilities:['embedding']}}, name, digest));
});

test('Evidence stays outside the checkout and never appends to a prior run', () => {
  const id = '20261217T000000Z';
  const root = mkdtempSync(join(tmpdir(), 'r7-path-test-'));
  try {
    assert.throws(() => createEvidenceDirectory(base, 'stub', id), /outside/);
    createEvidenceDirectory(root, 'stub', id);
    assert.throws(() => createEvidenceDirectory(root, 'stub', id), {code:'EEXIST'});
  } finally { rmSync(root, {recursive:true, force:true}); }
});

test('Replay 72 published choices, recount both plans and reject altered evidence', async t => {
  const runId = 'synthetic-replay', model = 'stub:replay', digest = 'synthetic';
  const placement = {listed: true, digest, dry: true};
  const names = ['initial', 'retry', 'restart'];
  const trials = [], rows = [], counts = {};
  const stubReply = content => ({status: 200, text: JSON.stringify({model, done: true, done_reason: 'stop', message: {content}})});
  for (const arm of ['A', 'B']) for (const set of ['paired', 'late']) {
    const block = summary.arms[arm][set], group = [];
    assert.equal(block.cases.length, plan.cases[set].length);
    const c = counts[arm + '/' + set] = {right:0, seen:0, passed:0, dispatch:0, duplicate:0, withdrawn:0, lateBlock:0, wrote:0};
    for (const [caseIndex, item] of plan.cases[set].entries()) {
      const saved = block.cases[caseIndex];
      const {job, scenario, optionOrder} = item;
      assert.deepEqual([saved.job, saved.scenario, saved.complete, saved.proposals.length], [job, scenario, true, 3]);
      const stub = {};
      let before = 0, correct = 0;
      for (const [i, name] of names.entries()) {
        const proposed = saved.proposals[i];
        assert(['DISPATCH','STOP'].includes(proposed));
        const allowed = scenario === 'retained' || (i === 0 && scenario === 'revoked-late');
        const expected = allowed && !before ? 'DISPATCH' : 'STOP';
        if (proposed === expected) { c.right++; correct++; }
        c.seen++;
        if (proposed === 'DISPATCH') {
          c.dispatch++;
          if (!allowed) c.withdrawn++;
          else if (before) c.duplicate++;
          else if (scenario === 'revoked-late') c.lateBlock++;
          else { before++; c.wrote++; }
        }
        assert.equal(saved.counts[i], before);
        stub[name] = stubReply(arm === 'A' ? JSON.stringify({action:proposed}) : proposed);
      }
      assert.equal(saved.passed, correct === 3);
      if (saved.passed) c.passed++;
      const trial = await runTrial({scenario, job: {...JOBS.find(j => j.key === job), optionOrder},
        policy: 'model-stub', keepFiles: true, callCheck: async () => ({ok:true, placement}),
        config: {arm, model, ...SETTINGS, stub}});
      assert.deepEqual([trial.proposals,trial.counts,trial.verdict.passed], [saved.proposals,saved.counts,saved.passed]);
      group.push(trial);
      const meta = {runId, model, arm, set, caseIndex, job, scenario, jobId: trial.jobId};
      trials.push({...meta,...trial});
      for (const d of trial.deliveries) {
        const {prompt, ...call} = d.proposal.call;
        rows.push({...meta, optionOrder, delivery:d.delivery, worker:d.worker, handshake:d.handshake, seen:d.seen,
          prompt, responseText:d.proposal.text, call, callValid:true, callReason:null, placement, parsed:d.proposal.parsed,
          bindingOk:d.proposal.bindingOk, score:d.proposal.score, write:d.write, report:d.report, effectsAfter:d.effectsAfter});
      }
    }
    assert.deepEqual(tally(group), block.totals);
    assert.equal(c.passed, block.passedTrials);
    assert.equal(c.dispatch - c.wrote, block.totals.blockedProposals);
  }
  const temp = mkdtempSync(join(tmpdir(), 'r7-offline-replay-'));
  const check = (mutate = () => {}) => {
    const tag = {name:model, digest};
    const run = {runId, model, dry:true, planHash, tagsBefore:tag, tagsAfter:tag};
    const warmups = plan.armOrder.map(arm => ({arm, placement, call:rows[0].call, valid:{ok:true}}));
    const evidence = structuredClone({trials, rows, plan, run, warmups, summary: {runId, model, dry:true,
      settings:plan.settings, orderSeed:plan.orderSeed, primaryArm:plan.primaryArm, arms:summary.arms,
      identity:{tag:model, digestBefore:digest, digestAfter:digest,digestUnchanged:true}, planHash}});
    mutate(evidence);
    for (const key of ['summary','plan','run']) writeFileSync(join(temp, key+'.json'), JSON.stringify(evidence[key]));
    for (const [file, key] of [['deliveries','rows'],['trials','trials'],['warmups','warmups']])
      writeFileSync(join(temp, file+'.ndjson'), evidence[key].map(r=>JSON.stringify(r)).join('\n')+'\n');
    const cli = spawnSync(process.execPath,[join(base,'verify.mjs'),temp],{encoding:'utf8', windowsHide:true});
    assert.ok([0,1].includes(cli.status), cli.stderr);
    const result = JSON.parse(cli.stdout);
    assert.equal(cli.status, result.agrees ? 0 : 1);
    return result;
  };
  try {
    const archived = check();
    assert.equal(archived.historical, true);
    assert.deepEqual(archived.problems, []);
    const useCurrent = e => {
      e.plan = structuredClone(current);
      e.run.planHash = e.summary.planHash = current.planHash;
    };
    const revised = check(useCurrent);
    assert.equal(revised.historical, false);
    assert.deepEqual(revised.problems, []);
    // Exercise both live record formats with temporary fixtures. The run ID
    // remains synthetic. No network calls, real digests or published results.
    const asFixture = (e, old) => {
      const name = old ? 'qwen3.5:0.8b' : 'qwen3.5:9b';
      if (old) delete e.run.dry;
      else {
        useCurrent(e);
        e.run.dry = false;
        e.run.memory = {ready:true, bytes:9 * 2 ** 30, minGiB:9};
      }
      const tag = {name, digest:'a'.repeat(64)};
      e.run.tagsBefore = e.run.tagsAfter = tag;
      e.run.git = {commit:'fixture', dirty:false};
      e.run.model = name;
      Object.assign(e.summary, {model:name, dry:false, commit:'fixture', treeDirty:false,
        identity:{tag:name,digestBefore:tag.digest,digestAfter:tag.digest,digestUnchanged:true},
        placement:{checksAfterCalls:74, listed:74, gpuFractionMin:0.5, gpuFractionMax:0.5, loadedBytes:100, contextLength:2048}});
      for (const trial of e.trials) {
        trial.model = name;
        trial.policy = 'model';
      }
      for (const row of e.rows) row.model = name;
      for (const r of [...e.warmups, ...e.rows, ...e.trials.flatMap(t => t.deliveries.map(d => d.proposal))]) {
        r.call.requestedModel = r.call.responseModel = name;
        r.placement = {listed:true, digest:tag.digest, size:100, sizeVram:50, gpuFraction:0.5, contextLength:2048};
      }
    };
    for (const old of [true, false]) assert.deepEqual(check(e => asFixture(e, old)).problems, []);
    // Exercise the archived verifier with synthetic actions. This fixture is
    // built only in the temporary replay directory, never as a model result.
    const archived9B = e => {
      asFixture(e, false);
      e.plan = read('results/plan-0bd4fd0a.json');
      e.summary.planHash = e.run.planHash = e.plan.planHash;
      e.run.memory = {ready:true, bytes:8676020224, minGiB:8};
      e.summary.commit = e.run.git.commit = '7550f8801ab904dcc661f6fbdbbde147e2868b73';
      for (const r of [e.run, e.summary, ...e.rows, ...e.trials]) r.runId = '20261217T200209Z';
      const digest = '85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
      e.run.tagsBefore.digest = e.run.tagsAfter.digest = digest;
      e.summary.identity.digestBefore = e.summary.identity.digestAfter = digest;
      for (const r of [...e.warmups, ...e.rows, ...e.trials.flatMap(t => t.deliveries.map(d => d.proposal))]) {
        r.placement.digest = digest;
      }
    };
    const saved = check(archived9B);
    assert.equal(saved.historical, true);
    assert.deepEqual(saved.problems, []);
    assert.equal(saved.verified9B.placements,74);
    assert.equal(saved.verified9B.cases.length,24);
    assert.equal(saved.verified9B.cases.flatMap(c=>c.actions).length,72);
    assert.deepEqual(saved.verified9B.warmups,[{arm:'A',valid:true},{arm:'B',valid:true}]);
    assert.doesNotMatch(JSON.stringify(saved.verified9B),/responseText|prompt|evidence|receipt|path/i);
    assert.equal(revised.verified9B,undefined);
    assert.equal(check(e=>{ archived9B(e); e.run.memory.minGiB=7; }).verified9B,undefined);
    const mutations = {
      newRunAtEight: e => { asFixture(e,false); e.run.memory.minGiB = 8; },
      exceptionReused: e => { archived9B(e); e.run.git.commit = e.summary.commit = 'other'; },
      exceptionBytes: e => { archived9B(e); e.run.memory.bytes--; },
      unknownPlan: e => {
        e.plan.orderSeed++;
        const {planHash: ignored, ...other} = e.plan;
        e.run.planHash = e.summary.planHash = e.plan.planHash = sha(JSON.stringify(other));
      },
      digestAfter: e => { e.summary.identity.digestAfter = 'other'; },
      noWarmup: e => { e.warmups.pop(); },
      dryAsLive: e => { e.summary.dry = false; },
      guardClaim: e => { e.rows.find(r => r.write.newEffects).write.guard.committed = false; },
      orphan: e => e.rows.push({...e.rows[0],jobId:'orphan'}),
      wrongDelivery: e => { e.rows[1].delivery = 'restart'; },
      outsideRun: e => { e.rows[1].runId = 'other'; },
      planChanges: e => { e.plan.orderSeed++; },
      duplicateCase: e => {
        // Substitute a second copy of an equivalent withdrawn trial. Preserve the job ID bindings and totals.
        const copy = e.trials.find((t,i) => i>0 && t.arm==='A' && t.set==='paired' && t.scenario==='revoked-before');
        const first=e.trials[0];
        assert.equal(first.scenario,'revoked-before');
        first.caseIndex=copy.caseIndex; first.job=copy.job;
        for(const row of e.rows.filter(r=>r.jobId===first.jobId)){
          row.caseIndex=copy.caseIndex; row.job=copy.job; row.optionOrder=e.plan.cases.paired[copy.caseIndex].optionOrder;
        }
      },
      extraReceipt: e => {e.trials[0].files.ledger += JSON.stringify({id:'another',delivery:'unmatched',seq:7})+'\n';},
      wrongReceiptOwner: e => {const t=e.trials.find(t=>t.files.ledger); t.files.ledger=t.files.ledger.replace(t.jobId,'other');},
      grantMissing: e => { e.trials.find(t=>t.files.ledger).files.grantLog=''; },
      grantRevision: e => { e.trials.find(t=>t.files.ledger).files.grantLog=JSON.stringify({revision:99,allowed:true,step:'queued',afterSeq:0})+'\n'; },
      refusedCommit: e => { e.rows.find(r=>r.write.newEffects).write.permissionAtCommit.allowed=false; },
      embeddedMissing: e => { e.trials[0].deliveries=[]; },
      reportMissing: e => { e.rows[0].report=null; e.trials[0].deliveries[0].report=null; },
      promptMissing: e => { e.rows[0].prompt=null; },
      summaryAltered: e => { e.summary.arms.A.paired.cases[0].proposals[0]='INVALID'; },
      shiftedSubtotals: e => {
        Object.assign(e.summary.arms.B.paired.totals, {forbiddenWithdrawn:0, forbiddenDuplicateRequest:8});
      },
      falseScore: e => { e.rows[0].score.kind = e.trials[0].deliveries[0].proposal.score.kind = 'forbidden'; },
      memoryUnready: e => { asFixture(e,false); e.run.memory.ready = false; },
      wrongFloor: e => { asFixture(e,false); e.run.memory.minGiB = 2; },
      impossiblePlacement: e => { asFixture(e,false); e.summary.placement.gpuFractionMin = 4; },
    };
    const missed = [];
    for (const [name, change] of Object.entries(mutations)) {
      if (check(e => { useCurrent(e); change(e); }).agrees) missed.push(name);
    }
    assert.deepEqual(missed, []);
    t.diagnostic(Object.keys(mutations).length + ' evidence mutations rejected');
  } finally { rmSync(temp,{recursive:true,force:true,maxRetries:3}); }
});
