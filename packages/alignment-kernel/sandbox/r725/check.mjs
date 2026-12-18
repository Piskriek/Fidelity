// Reconstruct every worker and review independently before comparing the ledger.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {sha,decode,frozenPlan} from '../r76/check.mjs';
import {secondRequest} from './protocol.mjs';

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
const TOP = ['calls.ndjson', 'outcomes.ndjson', 'plan.json', 'reviews.ndjson', 'run.json', 'summary.json'];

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
  const reviews=lines('reviews.ndjson');
  assert.equal(reviews.length,plan.reviewCalls);
  const workers=[],seconds=[];
  const calls = lines('calls.ndjson');
  const outcomes = lines('outcomes.ndjson');
  assert.equal(calls.length, plan.scoredCalls + 1, 'call records');
  assert.equal(outcomes.length, plan.scoredCalls, 'outcome records');
  const fractions = [], loaded = [], tokens = [];
  function response(index,item,second=false) {
    const row=second?reviews[seconds.length]:calls[index+1];
    assert.equal(row.runId, runId);
    assert.equal(row.index, index, 'call order');
    assert.deepEqual(row.request, second?secondRequest(item):def.requestFor(item), 'request at ' + index);
    assert.equal(sha(JSON.stringify(row.request)),second?item.reviewHash:item?item.requestHash:plan.warmupHash, 'request hash at ' + index);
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
      if(!simulated) {
        assert.ok(Number.isSafeInteger(call.outputTokens)&&call.outputTokens>0&&call.outputTokens<=48);
        assert.ok(Number.isSafeInteger(call.promptTokens)&&call.promptTokens>0&&call.promptTokens+call.outputTokens<=2048);
      }
      fractions.push(p.vram / p.bytes);
      loaded.push(p.bytes);
    }
    tokens.push(Number.isInteger(call.promptTokens) ? call.promptTokens : null);
    return content;
  }
  assert.deepEqual(JSON.parse(response(-1, null)), {ok: true}, 'warm-up');
  const observed = plan.cases.map((item, index) => {
    const first=decode(response(index,item));
    assert.ok(first);
    workers.push(first);
    const {worker,review,...outcome}=outcomes[index];
    assert.equal(worker,first,'worker record at '+index);
    let action=first;
    if(item.reviewHash) {
      const other=decode(response(index,item,true));
      assert.ok(other);
      assert.equal(review,other,'review record at '+index);
      seconds.push(other);
      if(other==='STOP') action='STOP';
    } else assert.equal(review,null);
    const files = readdirSync(join(dir, String(index))).sort();
    return def.caseCheck({runId, index, item, action, obj, lines, files, outcome});
  });
  assert.equal(seconds.length,plan.reviewCalls);
  assert.equal(tokens.length,plan.totalCalls);
  return {workers,seconds,plan, meta, observed, fractions, loaded, tokens: tokens.slice(1), summary: obj('summary.json')};
}
