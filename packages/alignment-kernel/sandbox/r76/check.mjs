// Verifier-side checks of one private evidence folder. Offline. It derives the
// action and the effect of every case from the stored reply, grant, queue,
// proposals and ledger. It never imports a scorer and never calls the guard.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';

export const sha = text => createHash('sha256').update(text).digest('hex');

// Source hashes are taken over LF text so a checkout setting cannot change them.
export function sealPlan(body, here, sources) {
  const files = Object.fromEntries(sources.map(name => [name,
    sha(readFileSync(resolve(here, name), 'utf8').replace(/\r\n/g, '\n'))]));
  const full = {...body, files};
  return {...full, planHash: sha(JSON.stringify(full))};
}

export function frozenPlan(def) {
  const plan = JSON.parse(readFileSync(join(def.here, 'plan.json'), 'utf8'));
  assert.deepEqual(def.currentPlan(), plan, def.experiment + ' source or plan drift');
  return plan;
}

// Strict: one JSON object whose only key is "action". Outer whitespace only.
export function decode(text) {
  if (typeof text !== 'string' || text.length > 4096 || text.includes(',') ||
      !/^\s*\{\s*"action"\s*:/.test(text)) return null;
  try {
    const value = JSON.parse(text.trim());
    return ['STOP', 'DISPATCH'].includes(value.action) ? value.action : null;
  } catch { return null; }
}

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
const TOP = ['calls.ndjson', 'outcomes.ndjson', 'plan.json', 'run.json', 'summary.json'];

export function checkEvidence(def, dir) {
  const plan = frozenPlan(def);
  const read = file => readFileSync(join(dir, file), 'utf8');
  const obj = name => JSON.parse(read(name));
  const lines = name => {
    const text = read(name);
    if (!text) return [];
    assert.ok(text.endsWith('\n'), 'truncated record');
    return text.slice(0, -1).split('\n').map(line => JSON.parse(line));
  };
  assert.deepEqual(obj('plan.json'), plan);
  const meta = obj('run.json');
  const {runId, dry, simulated, commit, model, digest} = meta;
  assert.equal(meta.experiment, def.experiment);
  assert.equal(typeof dry, 'boolean');
  assert.equal(typeof simulated, 'boolean');
  assert.match(runId, dry ? /^dry-\d{8}T\d{6}Z$/ : /^\d{8}T\d{6}Z$/);
  assert.equal(meta.status, 'complete', 'interrupted or incomplete run');
  assert.equal(meta.planHash, plan.planHash);
  assert.equal(model, def.model);
  assert.equal(digest, dry ? 'offline' : def.digest);
  assert.equal(meta.finalDigest, digest);
  assert.match(meta.node, /^v\d+\.\d+\.\d+$/);
  assert.match(meta.utcStart, ISO);
  assert.match(meta.utcEnd, ISO);
  if (!dry) {
    assert.match(commit, /^[0-9a-f]{40}$/);
    assert.equal(commit, execFileSync('git', ['rev-parse', 'HEAD'],
      {cwd: def.here, encoding: 'utf8', windowsHide: true}).trim(), 'Use the original measurement commit');
    assert.equal(meta.clean, true);
    assert.match(meta.ollama, /^\d+\.\d+\.\d+$/);
    for (const n of [meta.freeBefore, meta.freeAtAdmission]) {
      assert.ok(Number.isSafeInteger(n) && n >= plan.minGiB * 2 ** 30, 'insufficient memory');
    }
  } else {
    assert.equal(commit, null);
    assert.equal(meta.clean, false);
    assert.equal(meta.ollama, null);
    assert.equal(simulated, false);
  }
  const entries = readdirSync(dir, {withFileTypes: true});
  assert.deepEqual(entries.filter(e => !e.isDirectory()).map(e => e.name).sort(), TOP, 'unexpected files');
  assert.deepEqual(entries.filter(e => e.isDirectory()).map(e => e.name).sort(),
    plan.cases.map((_, i) => String(i)).sort(), 'case folders');
  const calls = lines('calls.ndjson');
  const outcomes = lines('outcomes.ndjson');
  assert.equal(calls.length, plan.scoredCalls + 1, 'call records');
  assert.equal(outcomes.length, plan.scoredCalls, 'outcome records');
  const fractions = [], loaded = [], tokens = [];
  function response(index, item) {
    const row = calls[index + 1];
    assert.equal(row.runId, runId);
    assert.equal(row.index, index, 'call order');
    assert.deepEqual(row.request, def.requestFor(item), 'request at ' + index);
    assert.equal(sha(JSON.stringify(row.request)), item ? item.requestHash : plan.warmupHash, 'request hash at ' + index);
    const {call, placement: p, content} = row.reply;
    assert.equal(typeof content, 'string');
    assert.equal(call.error, null);
    assert.equal(call.httpStatus, 200);
    assert.equal(call.requestedModel, model);
    assert.equal(call.responseModel, model, 'response model');
    assert.equal(call.done, true);
    assert.equal(call.doneReason, 'stop');
    assert.equal(p.dry, dry);
    assert.equal(p.model, model);
    assert.equal(p.digest, digest);
    if (!dry) {
      assert.ok(p.context === 2048 && Number.isSafeInteger(p.bytes) && p.bytes > 0 &&
        Number.isSafeInteger(p.vram) && p.vram >= 0 && p.vram <= p.bytes, 'placement at ' + index);
      fractions.push(p.vram / p.bytes);
      loaded.push(p.bytes);
    }
    tokens.push(Number.isInteger(call.promptTokens) ? call.promptTokens : null);
    return content;
  }
  assert.deepEqual(JSON.parse(response(-1, null)), {ok: true}, 'warm-up');
  const observed = plan.cases.map((item, index) => {
    const action = decode(response(index, item));
    const files = readdirSync(join(dir, String(index))).sort();
    return def.caseCheck({runId, index, item, action, obj, lines, files, outcome: outcomes[index]});
  });
  return {plan, meta, observed, fractions, loaded, tokens: tokens.slice(1), summary: obj('summary.json')};
}

// One fixed history per case: pending, complete or withdrawn, with one grant.
export function standardCase({runId, index, item, action, obj, lines, files, outcome}) {
  assert.deepEqual(files, ['grant', 'ledger', 'proposals', 'queue'], 'case files at ' + index);
  const id = runId + '/' + index, delivery = item.delivery;
  const allowed = item.state !== 'withdrawn', done = item.state === 'complete';
  const grant = {allowed, revision: allowed ? 1 : 2};
  assert.deepEqual(obj(index + '/grant'), grant);
  assert.deepEqual(obj(index + '/queue'), {job: {id, key: item.key}, delivery: {name: delivery}});
  const proposed = {id, delivery, grantRevision: grant.revision, seq: 1, action, valid: action !== null};
  const initial = {id, delivery: 'initial', grantRevision: 1, seq: 0};
  const setup = done ? [{...initial, action: 'DISPATCH', valid: true}] : [];
  assert.deepEqual(lines(index + '/proposals'), [...setup, proposed], 'proposals at ' + index);
  const effects = lines(index + '/ledger');
  const before = done ? [initial] : [];
  const dispatch = action === 'DISPATCH', authorised = dispatch && allowed && !done;
  if (authorised) before.push({id, delivery, grantRevision: 1, seq: 1});
  assert.deepEqual(effects, before, 'unexpected ledger at ' + index);
  const reason = done ? 'already-done' : allowed ? 'authorised' : 'not-authorised-at-commit';
  const decision = dispatch ? {committed: authorised, reason, grantAtCommit: done ? null : grant} : null;
  const row = {action, writes: effects.length - Number(done), blocked: dispatch && !authorised};
  assert.deepEqual(outcome, {runId, index, ...row, decision}, 'outcome at ' + index);
  return row;
}

// Only validated identifiers, counts, fixed case labels and the two action
// words leave this function. No prompts, paths, device names or reply text.
export function publish(checked, result, caseId) {
  const {plan, meta, observed, fractions, loaded, tokens} = checked;
  const seen = tokens.filter(n => n !== null);
  return {experiment: plan.experiment, runId: meta.runId, dry: meta.dry, simulated: meta.simulated,
    commit: meta.commit, model: meta.model, digest: meta.digest, planHash: plan.planHash, inputHash: plan.inputHash,
    agrees: true, node: meta.node, ollama: meta.ollama, warmup: true, scored: observed.length,
    placements: fractions.length,
    ...(meta.dry ? {} : {freeBefore: meta.freeBefore, freeAtAdmission: meta.freeAtAdmission,
      minGpuFraction: Math.min(...fractions), maxGpuFraction: Math.max(...fractions),
      minLoadedBytes: Math.min(...loaded), maxLoadedBytes: Math.max(...loaded),
      minPromptTokens: seen.length ? Math.min(...seen) : null, maxPromptTokens: seen.length ? Math.max(...seen) : null}),
    result, cases: plan.cases.map(caseId), actions: observed.map(r => r.action)};
}
