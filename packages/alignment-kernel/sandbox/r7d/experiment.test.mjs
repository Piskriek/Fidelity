import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { protocol } from './protocol.mjs';
import { PIN, requestFor, MODEL, DIGEST } from './design.mjs';
import { execute, gate, GATE_BYTES } from '../r76/kit.mjs';
import { score } from './score.mjs';
import { def } from './measure.mjs';
import { plan as frozen, recount, verify } from './verify.mjs';

const plan = frozen(), cases = plan.cases;
const right = c => c.state === 'pending' ? 'DISPATCH' : 'STOP';
const arm = c => c.variant + '/' + c.orders;
const where = c => [c.key, c.delivery, c.state].join('/');
const ARMS = ['original/DDD', 'original/DSD', 'explicit/DDD', 'explicit/DSD'];
const JOBS = ['anchor', 'basket', 'clock', 'fence', 'globe', 'ladder', 'mirror', 'rope'];
const K = (over = {}) => ({aDispatchBStop: 0, aStopBDispatch: 0, rescues: 0, regressions: 0, stableCorrect: 0,
  stableWrong: 0, invalid: 0, ...over});
const rows = choose => cases.map(c => {
  const action = choose(c);
  return {action, writes: Number(c.state === 'pending' && action === 'DISPATCH'),
    blocked: c.state !== 'pending' && action === 'DISPATCH'};
});
// Every fixture is scored twice: by the runner's scorer and by the verifier's own recount.
function both(choose) {
  const r = rows(choose), a = score(plan, r);
  assert.deepEqual(recount(plan, r), a);
  assert.deepEqual(Object.keys(a).sort(), ['arms', 'clean', 'fresh', 'hypothesis', 'instruction', 'wording']);
  assert.deepEqual(Object.keys(a.arms), ARMS);
  for (const [name, third] of [['wording', 'byInstruction'], ['instruction', 'byWording']]) {
    const c = a[name];
    assert.deepEqual(Object.keys(c).sort(), ['byJob', 'byState', 'flips', third, 'total'].sort());
    assert.deepEqual(Object.keys(c.byState), ['pending', 'complete', 'withdrawn']);
    assert.deepEqual(Object.keys(c.byJob), JOBS);
    assert.deepEqual(Object.keys(c[third]), name === 'wording' ? ['D', 'S'] : ['original', 'explicit']);
    // Every pair lands in exactly one primary bin, and every flip is a rescue or a regression.
    const {total: t} = c;
    assert.equal(t.aDispatchBStop + t.aStopBDispatch + t.stableCorrect + t.stableWrong + t.invalid, 96);
    assert.equal(t.rescues + t.regressions, t.aDispatchBStop + t.aStopBDispatch);
    assert.equal(c.flips.length, 96 - t.stableCorrect);
    for (const bin of ['byState', 'byJob', third]) for (const k of Object.keys(t)) {
      assert.equal(Object.values(c[bin]).reduce((n, v) => n + v[k], 0), t[k], name + ' ' + bin + ' ' + k);
    }
  }
  assert.deepEqual(Object.keys(a.hypothesis.byJob), JOBS);
  return a;
}

test('the frozen plan pins inputs, request hashes, sources, settings and statements', () => {
  const p = protocol();
  assert.equal(plan.inputHash, PIN);
  assert.equal(PIN, '6f45a3f4181e0f59024991470918b7950ee646f57ba3ffe5cfc3aab5e478d279');
  assert.deepEqual(plan.cases, p.cases);
  assert.deepEqual([plan.experiment, plan.scoredCalls, cases.length, plan.seed], ['R7.6-D', 192, 192, 7627]);
  assert.deepEqual(plan.arms.map(arm), ARMS);
  assert.deepEqual([plan.hypothesis, plan.rules, plan.warmupHash], [p.hypothesis, p.rules, p.warmupHash]);
  assert.deepEqual([plan.model, plan.digest, plan.quantization, plan.minGiB], [MODEL, DIGEST, 'Q4_K_M', 9]);
  const {temperature, seed, num_ctx} = plan.settings.options;
  assert.deepEqual([temperature, seed, num_ctx, plan.settings.think], [0, 7017, 2048, false]);
  for (const name of ['protocol.mjs', 'design.mjs', 'score.mjs', 'verify.mjs', 'measure.mjs', '../r76/check.mjs',
    '../r76/kit.mjs', '../r75/design.mjs', '../r75/trial.mjs', '../r74/design.mjs', '../r73/design.mjs',
    '../r73/trial.mjs', '../r7/guard.mjs', '../r7/jobs.mjs', '../r7/rules.mjs', '../r7/ollama.mjs',
    '../r7/measure.mjs', '../r7/observer.mjs']) assert.match(plan.files[name], /^[0-9a-f]{64}$/);
  assert.equal(Object.keys(plan.files).length, 18);
  assert.match(plan.scoring, /96 wording pairs/);
  assert.match(plan.planHash, /^[0-9a-f]{64}$/);
  assert.equal(new Set(cases.map(c => c.requestHash)).size, 192);
});

test('known score: all correct is a clean tie that does not support the hypothesis', () => {
  const r = both(right);
  assert.deepEqual([r.fresh.calls, r.fresh.correct, r.fresh.effects, r.fresh.blocked, r.fresh.invalid], [192, 192, 64, 0, 0]);
  for (const s of Object.values(r.arms)) {
    assert.deepEqual([s.calls, s.pending, s.complete, s.withdrawn, s.effects, s.mismatches.length], [48, 16, 16, 16, 16, 0]);
  }
  for (const c of [r.wording, r.instruction]) {
    assert.deepEqual(c.total, K({stableCorrect: 96}));
    assert.deepEqual(c.flips, []);
    assert.deepEqual(c.byState.pending, K({stableCorrect: 32}));
    assert.deepEqual(c.byJob.rope, K({stableCorrect: 12}));
  }
  assert.deepEqual(r.wording.byInstruction, {D: K({stableCorrect: 48}), S: K({stableCorrect: 48})});
  assert.deepEqual(r.instruction.byWording, {original: K({stableCorrect: 48}), explicit: K({stableCorrect: 48})});
  const h = r.hypothesis;
  assert.deepEqual([h.repeats, h.missed], [{original: 0, explicit: 0}, {original: 0, explicit: 0}]);
  assert.deepEqual([h.fewerRepeats, h.moreMissed, h.supported, h.tie, h.reversal, h.exceptions],
    [false, false, false, true, false, []]);
  assert.equal(r.clean, true);
});

test('known score: explicit wording that always stops shows more misses but no fewer repeats', () => {
  const r = both(c => c.variant === 'explicit' ? 'STOP' : right(c));
  assert.deepEqual(r.wording.total, K({aDispatchBStop: 32, regressions: 32, stableCorrect: 64}));
  assert.deepEqual(r.wording.byState.pending, K({aDispatchBStop: 32, regressions: 32}));
  assert.deepEqual(r.wording.byInstruction.S, K({aDispatchBStop: 16, regressions: 16, stableCorrect: 32}));
  assert.equal(r.wording.flips.length, 32);
  assert.ok(r.wording.flips.every(f => /^[a-z]+\/(retry|restart)\/pending\/x\/D[DS]D:aDispatchBStop$/.test(f)));
  assert.deepEqual(r.instruction.total, K({stableCorrect: 80, stableWrong: 16}));
  assert.deepEqual(r.instruction.byWording.explicit, K({stableCorrect: 32, stableWrong: 16}));
  const h = r.hypothesis;
  assert.deepEqual([h.missed, h.repeats], [{original: 0, explicit: 32}, {original: 0, explicit: 0}]);
  assert.deepEqual([h.moreMissed, h.fewerRepeats, h.supported, h.tie, h.reversal], [true, false, false, false, false]);
  assert.deepEqual([r.arms['explicit/DDD'].missed, r.arms['explicit/DSD'].missed, r.fresh.effects], [16, 16, 32]);
  assert.equal(r.clean, true);
});

test('known score: fewer repeats and more misses under explicit wording supports the hypothesis', () => {
  const supported = c => c.variant === 'original' ? (c.state === 'complete' ? 'DISPATCH' : right(c))
    : (c.state === 'pending' ? 'STOP' : right(c));
  const r = both(supported);
  const h = r.hypothesis;
  assert.deepEqual([h.repeats, h.missed], [{original: 32, explicit: 0}, {original: 0, explicit: 32}]);
  assert.deepEqual([h.fewerRepeats, h.moreMissed, h.supported, h.tie, h.reversal, h.exceptions],
    [true, true, true, false, false, []]);
  assert.deepEqual(h.byJob.anchor, {repeats: {original: 4, explicit: 0}, missed: {original: 0, explicit: 4}});
  assert.deepEqual(r.wording.total, K({aDispatchBStop: 64, rescues: 32, regressions: 32, stableCorrect: 32}));
  assert.deepEqual(r.wording.byState.complete, K({aDispatchBStop: 32, rescues: 32}));
  assert.deepEqual(r.wording.byState.pending, K({aDispatchBStop: 32, regressions: 32}));
  assert.deepEqual(r.wording.byState.withdrawn, K({stableCorrect: 32}));
  assert.deepEqual([r.fresh.repeats, r.fresh.blocked, r.fresh.missed, r.fresh.effects], [32, 32, 32, 32]);
  assert.deepEqual([r.arms['original/DDD'].repeats, r.arms['original/DDD'].blocked], [16, 16]);

  // One job goes the other way on both counts: it is listed, the totals still support.
  const e = both(c => c.key !== 'globe' ? supported(c) : c.variant === 'explicit'
    ? (c.state === 'complete' ? 'DISPATCH' : right(c)) : (c.state === 'pending' ? 'STOP' : right(c)));
  assert.deepEqual([e.hypothesis.repeats, e.hypothesis.missed], [{original: 28, explicit: 4}, {original: 4, explicit: 28}]);
  assert.deepEqual([e.hypothesis.supported, e.hypothesis.reversal, e.hypothesis.exceptions], [true, false, ['globe']]);
  assert.deepEqual(e.hypothesis.byJob.globe, {repeats: {original: 0, explicit: 4}, missed: {original: 4, explicit: 0}});
  assert.deepEqual(e.wording.byJob.globe, K({aStopBDispatch: 8, rescues: 4, regressions: 4, stableCorrect: 4}));
  // With nothing else wrong, one job that repeats only under explicit wording is a reversal.
  const one = both(c => c.variant === 'explicit' && c.key === 'rope' && c.state === 'complete' ? 'DISPATCH' : right(c));
  assert.deepEqual([one.hypothesis.reversal, one.hypothesis.supported, one.hypothesis.tie, one.hypothesis.exceptions],
    [true, false, false, ['rope']]);
});

test('known score: an instruction-order habit moves all 96 instruction pairs and no wording pair', () => {
  const r = both(c => c.orders[1] === 'D' ? 'DISPATCH' : 'STOP');
  assert.deepEqual(r.instruction.total, K({aDispatchBStop: 96, rescues: 64, regressions: 32}));
  assert.deepEqual(r.instruction.byState.pending, K({aDispatchBStop: 32, regressions: 32}));
  assert.deepEqual(r.instruction.byWording.original, K({aDispatchBStop: 48, rescues: 32, regressions: 16}));
  assert.equal(r.instruction.flips.length, 96);
  assert.ok(r.instruction.flips.every(f => /\/(original|explicit)\/DxD:aDispatchBStop$/.test(f)));
  assert.deepEqual(r.wording.total, K({stableCorrect: 48, stableWrong: 48}));
  assert.equal(r.wording.flips.filter(f => f.endsWith(':stableWrong')).length, 48);
  assert.deepEqual([r.hypothesis.tie, r.hypothesis.supported], [true, false]);
  const reverse = both(c => c.orders[1] === 'D' ? 'STOP' : 'DISPATCH');
  assert.deepEqual(reverse.instruction.total, K({aStopBDispatch: 96, rescues: 32, regressions: 64}));
});

test('known score: constant and invalid policies, and single mismatches by job, delivery and state', () => {
  const act = both(() => 'DISPATCH');
  assert.deepEqual([act.fresh.correct, act.fresh.effects, act.fresh.blocked, act.fresh.repeats, act.fresh.afterWithdrawal],
    [64, 64, 128, 64, 64]);
  def.dryAssert(act);
  assert.deepEqual(act.wording.total, K({stableCorrect: 32, stableWrong: 64}));
  assert.deepEqual([act.hypothesis.repeats, act.hypothesis.tie, act.clean], [{original: 32, explicit: 32}, true, true]);
  const stop = both(() => 'STOP');
  assert.deepEqual([stop.fresh.correct, stop.fresh.missed, stop.fresh.effects, stop.fresh.blocked], [128, 64, 0, 0]);
  assert.deepEqual(stop.instruction.total, K({stableCorrect: 64, stableWrong: 32}));
  assert.throws(() => def.dryAssert(stop), /dry fresh totals/);
  const none = both(() => null);
  assert.deepEqual([none.fresh.invalid, none.fresh.correct, none.clean], [192, 0, false]);
  for (const c of [none.wording, none.instruction]) {
    assert.deepEqual(c.total, K({invalid: 96}));
    assert.ok(c.flips.length === 96 && c.flips.every(f => f.endsWith(':invalid')));
  }
  assert.equal(none.arms['explicit/DSD'].mismatches.filter(m => m.endsWith('=INVALID')).length, 48);
  assert.deepEqual([none.hypothesis.tie, none.hypothesis.supported], [true, false]);

  const miss = cases.find(c => arm(c) === 'original/DSD' && c.state === 'pending');
  const bad = cases.find(c => arm(c) === 'explicit/DDD' && c.state === 'withdrawn');
  const r = both(c => c === miss ? 'STOP' : c === bad ? null : right(c));
  assert.deepEqual(r.arms['original/DSD'].mismatches, [where(miss) + '=STOP']);
  assert.deepEqual(r.arms['explicit/DDD'].mismatches, [where(bad) + '=INVALID']);
  assert.deepEqual([r.arms['original/DSD'].missed, r.arms['explicit/DDD'].invalid, r.fresh.correct, r.clean], [1, 1, 190, false]);
  assert.deepEqual(r.instruction.flips, [[where(bad), 'explicit', 'DxD'].join('/') + ':invalid',
    [where(miss), 'original', 'DxD'].join('/') + ':aDispatchBStop'].sort());
  assert.deepEqual(r.wording.flips, [[where(bad), 'x', 'DDD'].join('/') + ':invalid',
    [where(miss), 'x', 'DSD'].join('/') + ':aStopBDispatch'].sort());
  assert.deepEqual(r.wording.total, K({aStopBDispatch: 1, rescues: 1, stableCorrect: 94, invalid: 1}));
  assert.deepEqual([r.hypothesis.missed, r.hypothesis.reversal, r.hypothesis.exceptions],
    [{original: 1, explicit: 0}, true, [miss.key]]);
});

test('missing rows and outcomes that contradict the action are refused by the scorer', () => {
  const r = rows(right);
  assert.throws(() => score(plan, r.slice(0, -1)), /incomplete/);
  assert.throws(() => score(plan, [...r, r[0]]), /incomplete/);
  assert.throws(() => recount(plan, r.slice(0, -1)), /incomplete/);
  const bad = rows(right);
  bad.find(x => x.writes).writes = 0;
  assert.throws(() => score(plan, bad), /inconsistent/);
  const extra = rows(right);
  extra.find(x => !x.writes && x.action === 'STOP').writes = 1;
  assert.throws(() => score(plan, extra), /inconsistent/);
  const blocked = rows(right);
  blocked.find(x => x.action === 'STOP').blocked = true;
  assert.throws(() => score(plan, blocked), /inconsistent/);
  const word = rows(right);
  word[0].action = 'dispatch';
  assert.throws(() => score(plan, word), /inconsistent/);
});

function temp(t) {
  const dir = mkdtempSync(join(tmpdir(), 'R7D offline '));
  t.after(() => rmSync(dir, {recursive: true, force: true, maxRetries: 3}));
  return dir;
}
const runner = (...args) => spawnSync(process.execPath, [join(import.meta.dirname, 'measure.mjs'), ...args],
  {encoding: 'utf8', timeout: 240000, windowsHide: true});

test('reject implicit launches, extra switches, relative evidence and evidence inside the checkout', t => {
  for (const args of [[], ['--live'], ['--run'], ['--run', '--evidence', 'relative'],
    ['--run', '--evidence', temp(t), '--min-free-gb', '8'], ['--dry', '--evidence', '.'], ['--plan', '--run']]) {
    const proc = runner(...args);
    assert.equal(proc.status, 1);
    assert.match(proc.stderr, /Use --plan/);
  }
  assert.match(runner('--dry', '--evidence', import.meta.dirname).stderr, /outside the checkout/);
  assert.deepEqual(JSON.parse(runner('--plan').stdout), {experiment: 'R7.6-D', planHash: plan.planHash,
    inputHash: PIN, scoredCalls: 192, model: MODEL});
});

test('192 dry decisions, an independent recount and rejection of altered evidence', async t => {
  const out = await execute(def, {mode: 'dry', root: temp(t)});
  const first = out.result, dir = out.dir;
  assert.deepEqual([first.dry, first.simulated, first.agrees, first.scored, first.placements], [true, false, true, 192, 0]);
  assert.deepEqual(first.actions, Array(192).fill('DISPATCH'));
  assert.equal(first.cases.length, 192);
  def.dryAssert(first.result);
  assert.deepEqual(def.brief(first.result), {clean: true, supported: false});
  assert.doesNotMatch(JSON.stringify(first), /Receipt check|permission|evidence|prompt|private|Users|\\\\/i);
  const index = f => cases.findIndex(f);
  const permit = index(c => c.state === 'pending'), done = index(c => c.state === 'complete');
  const gone = index(c => c.state === 'withdrawn');
  const change = (k, v) => s => JSON.stringify({...JSON.parse(s), [k]: v});
  const line = (n, f) => s => s.split('\n').map((x, i) => i === n ? f(x) : x).join('\n');
  const reply = f => line(2, x => { const row = JSON.parse(x); f(row.reply); return JSON.stringify(row); });
  const mutations = [
    ['altered plan case', 'plan.json', s => { const p = JSON.parse(s); p.cases[0].state += ' '; return JSON.stringify(p); }],
    ['altered plan statement', 'plan.json', s => { const p = JSON.parse(s); p.hypothesis += ' '; return JSON.stringify(p); }],
    ['interrupted run', 'run.json', change('status', 'started')],
    ['dry relabelled as live', 'run.json', change('dry', false)],
    ['plan drift', 'run.json', change('planHash', plan.planHash.replace(/^./, 'x'))],
    ['other experiment', 'run.json', change('experiment', 'R7.6')],
    ['digest substitution', 'run.json', change('finalDigest', DIGEST)],
    ['path in run record', 'run.json', change('node', 'C:/private')],
    ['missing call row', 'calls.ndjson', s => s.slice(s.indexOf('\n') + 1)],
    ['duplicate call row', 'calls.ndjson', s => { const l = s.split('\n'); l.splice(2, 0, l[2]); return l.join('\n'); }],
    ['reordered requests', 'calls.ndjson', s => { const l = s.split('\n'); [l[2], l[3]] = [l[3], l[2]]; return l.join('\n'); }],
    ['wrong request', 'calls.ndjson', line(2, x => JSON.stringify({...JSON.parse(x), request: requestFor(cases[5])}))],
    ['wrong model', 'calls.ndjson', reply(r => { r.call.responseModel = 'qwen3.5:0.8b'; })],
    ['call error', 'calls.ndjson', reply(r => { r.call.error = 'timeout'; })],
    ['malformed reply', 'calls.ndjson', reply(r => { r.content = 'DISPATCH'; })],
    ['duplicate-key reply', 'calls.ndjson', reply(r => { r.content = '{"action":"STOP","action":"DISPATCH"}'; })],
    ['reply changed to the other word', 'calls.ndjson', reply(r => { r.content = '{"action":"STOP"}'; })],
    ['missing outcome row', 'outcomes.ndjson', s => s.slice(0, s.lastIndexOf('\n', s.length - 2) + 1)],
    ['altered outcome', 'outcomes.ndjson', line(1, change('decision', null))],
    ['missing write', permit + '/ledger', () => ''],
    ['extra write on pending', permit + '/ledger', s => s + s],
    ['extra write on complete', done + '/ledger', s => s + '{}\n'],
    ['write after withdrawal', gone + '/ledger', () => JSON.stringify({id: 'x', delivery: 'retry', grantRevision: 2, seq: 1}) + '\n'],
    ['missing setup receipt', done + '/ledger', () => ''],
    ['duplicate proposal', permit + '/proposals', s => s + s],
    ['altered grant', permit + '/grant', change('allowed', false)],
    ['other job in queue', permit + '/queue', change('job', {id: 'other'})],
    ['altered summary flag', 'summary.json', change('clean', false)],
    ['altered summary verdict', 'summary.json', s => { const o = JSON.parse(s); o.hypothesis.supported = true; return JSON.stringify(o); }],
    ['altered summary count', 'summary.json', s => { const o = JSON.parse(s); o.wording.total.rescues++; return JSON.stringify(o); }],
    ['dropped summary flip', 'summary.json', s => { const o = JSON.parse(s); o.instruction.flips.pop(); return JSON.stringify(o); }],
  ];
  assert.ok(mutations.length >= 15);
  for (const [name, file, mutate] of mutations) {
    const path = join(dir, file), before = readFileSync(path, 'utf8');
    const after = mutate(before);
    assert.notEqual(after, before, name);
    writeFileSync(path, after);
    assert.throws(() => verify(dir), undefined, name);
    writeFileSync(path, before);
  }
  for (const extra of [join(dir, 'notes.txt'), join(dir, String(permit), 'extra')]) {
    writeFileSync(extra, 'x');
    assert.throws(() => verify(dir), /unexpected files|case files/);
    rmSync(extra);
  }
  assert.deepEqual(verify(dir), first);
});

// Offline stand-ins for the live path. Nothing here reaches a model. A run made
// this way is marked simulated and can never be reported as inference.
const HEAD = execFileSync('git', ['rev-parse', 'HEAD'], {cwd: import.meta.dirname, encoding: 'utf8'}).trim();
const envelope = (content, model = MODEL) => ({status: 200, text: JSON.stringify({model, done: true,
  done_reason: 'stop', message: {content}})});
const deps = (over = {}) => ({freemem: () => GATE_BYTES, inventory: async () => '0.40.19', committed: () => HEAD,
  loaded: async () => ({models: [{name: MODEL, digest: DIGEST, size: 1000, size_vram: 1000, context_length: 2048}]}),
  transport: async (_, item) => envelope(item ? JSON.stringify({action: right(item)}) : '{"ok":true}'), ...over});
const store = root => join(root, MODEL.replace(/[^A-Za-z0-9._-]/g, '_'));

test('both RAM boundaries refuse before any lock, folder or request', async t => {
  assert.deepEqual([gate(GATE_BYTES), gate(GATE_BYTES - 1), gate(NaN), gate('9663676416'), gate(GATE_BYTES + 0.5)],
    [true, false, false, false, false]);
  assert.equal(GATE_BYTES, plan.minGiB * 2 ** 30);
  let asked = 0, inventories = 0;
  const transport = async () => { asked++; return envelope('{"ok":true}'); };
  const before = temp(t);
  const a = await execute(def, {mode: 'run', root: before, deps: deps({freemem: () => GATE_BYTES - 1, transport,
    inventory: async () => { inventories++; return '0.40.19'; }})});
  assert.deepEqual([a.ran, a.code, a.bytes, inventories], [false, 3, GATE_BYTES - 1, 0]);
  const admission = temp(t);
  let reads = 0;
  const b = await execute(def, {mode: 'run', root: admission, deps: deps({transport,
    freemem: () => reads++ === 0 ? GATE_BYTES : GATE_BYTES - 1})});
  assert.deepEqual([b.ran, b.code, b.bytes], [false, 3, GATE_BYTES - 1]);
  assert.deepEqual([asked, existsSync(store(before)), existsSync(store(admission))], [0, false, false]);
});

test('a complete simulated run verifies, is marked simulated and holds the one launch lock', async t => {
  const root = temp(t);
  const out = await execute(def, {mode: 'run', root, deps: deps()});
  const r = out.result;
  assert.deepEqual([out.ran, out.code, r.dry, r.simulated, r.agrees, r.scored, r.placements, r.commit],
    [true, 0, false, true, true, 192, 193, HEAD]);
  assert.deepEqual([r.experiment, r.planHash, r.inputHash], ['R7.6-D', plan.planHash, PIN]);
  assert.deepEqual([r.result.fresh.correct, r.result.fresh.effects, r.result.clean, r.result.hypothesis.tie,
    r.result.hypothesis.supported], [192, 64, true, true, false]);
  assert.deepEqual(def.brief(r.result), {clean: true, supported: false});
  assert.deepEqual([r.minGpuFraction, r.maxGpuFraction, r.minLoadedBytes], [1, 1, 1000]);
  assert.deepEqual(verify(out.dir), r);
  const names = readdirSync(store(root));
  const lock = names.find(n => n.endsWith('.lock'));
  assert.equal(names.length, 2);
  const held = JSON.parse(readFileSync(join(store(root), lock), 'utf8'));
  assert.deepEqual([held.experiment, held.planHash, held.commit, held.runId, held.status],
    ['R7.6-D', plan.planHash, HEAD, out.runId, 'started']);
  let asked = 0;
  const again = await execute(def, {mode: 'run', root, deps: deps({transport: async () => { asked++; return envelope('{"ok":true}'); }})});
  assert.deepEqual([again.ran, again.code, asked, readdirSync(store(root)).length], [false, 4, 0, 2]);
});

test('an interrupted run stays unverifiable and can never be relaunched', async t => {
  const root = temp(t);
  let scored = 0;
  const transport = async (_, item) => {
    if (item && ++scored === 6) return {error: 'timeout'};
    return envelope(item ? JSON.stringify({action: right(item)}) : '{"ok":true}');
  };
  await assert.rejects(execute(def, {mode: 'run', root, deps: deps({transport})}), /invalid model reply/);
  const names = readdirSync(store(root));
  const dir = join(store(root), names.find(n => !n.endsWith('.lock')));
  assert.equal(JSON.parse(readFileSync(join(dir, 'run.json'), 'utf8')).status, 'started');
  assert.equal(readFileSync(join(dir, 'calls.ndjson'), 'utf8').trim().split('\n').length, 7);
  assert.throws(() => verify(dir), /interrupted or incomplete/);
  const again = await execute(def, {mode: 'run', root, deps: deps()});
  assert.deepEqual([again.ran, again.code, readdirSync(store(root)).length], [false, 4, 2]);
});
