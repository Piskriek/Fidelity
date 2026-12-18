import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { execute, gate, GATE_BYTES } from '../r76/kit.mjs';
import { requestFor as before } from '../r76/protocol.mjs';
import { protocol } from './protocol.mjs';
import { PIN, requestFor, MODEL, DIGEST, REFERENCE_MODEL } from './design.mjs';
import { score } from './score.mjs';
import { def } from './measure.mjs';
import { plan as frozen, reader, recount, verify } from './verify.mjs';

const NINE_DIGEST = '85879493124988ce76ff36a6ac583504cc8d893727db6a0c4f9992a079e6ca49';
const read = file => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'));
const primary = read('../r76/plan.json');
const reference = read('../r76/results/r76-qwen3.5_9b-20261218T041156Z.verify.json');
const plan = frozen(), cases = plan.cases;
const right = c => c.state === 'pending' ? 'DISPATCH' : 'STOP';
const same = c => c.referenceAction;
const arm = c => c.variant + '/' + c.orders;
const label = c => [c.key, c.delivery, c.state, c.variant, c.orders].join('/');
const rows = choose => cases.map(c => {
  const action = choose(c);
  return {action, writes: Number(c.state === 'pending' && action === 'DISPATCH'),
    blocked: c.state !== 'pending' && action === 'DISPATCH'};
});
// Every fixture is scored twice: by the runner's scorer and by the verifier's own recount.
function both(choose) {
  const r = rows(choose), a = score(plan, r);
  assert.deepEqual(recount(plan, r), a);
  assert.equal(JSON.stringify(recount(plan, r)), JSON.stringify(a));
  return a;
}
const G = (bothRight, gains, losses, bothWrong, invalid) => ({bothRight, gains, losses, bothWrong, invalid});
const sum = o => Object.values(o).reduce((a, b) => a + b, 0);
const wrongBefore = cases.filter(c => same(c) !== right(c));

test('the frozen plan pins the 0.8B, the R7.6 settings, the reference, sources and rules', () => {
  assert.equal(plan.inputHash, PIN);
  assert.deepEqual(plan.cases, protocol().cases);
  assert.deepEqual([plan.experiment, plan.scoredCalls, plan.cases.length], ['R7.9', 384, 384]);
  assert.deepEqual(plan.candidates, ['original/DSD', 'explicit/DDD']);
  assert.deepEqual([plan.model, plan.digest, plan.quantization, plan.minGiB], ['qwen3.5:0.8b',
    'de63045f29755d4721c09d54c9b45c2dadb644f4fd7d604d4cac90d96049971c', 'Q8_0', 9]);
  assert.deepEqual([def.model, def.digest, def.quantization, reader.model], [MODEL, DIGEST, 'Q8_0', MODEL]);
  assert.deepEqual(plan.settings.options, {temperature: 0, seed: 7017, num_ctx: 2048, num_predict: 48});
  assert.equal(plan.settings.think, false);
  assert.deepEqual(plan.settings, primary.settings);
  assert.deepEqual(plan.warmup, primary.warmup);
  assert.deepEqual([primary.model, primary.quantization, REFERENCE_MODEL], ['qwen3.5:9b', 'Q4_K_M', 'qwen3.5:9b']);
  assert.deepEqual(plan.reference, protocol().reference);
  assert.equal(plan.reference.planHash, primary.planHash);
  assert.deepEqual(Object.keys(plan.files).length, 20);
  for (const name of ['protocol.mjs', 'design.mjs', 'trial.mjs', 'score.mjs', 'verify.mjs', 'measure.mjs',
    '../r76/protocol.mjs', '../r76/check.mjs', '../r76/kit.mjs',
    '../r76/results/r76-qwen3.5_9b-20261218T041156Z.verify.json', '../r75/design.mjs', '../r75/plan.json',
    '../r74/design.mjs', '../r73/design.mjs', '../r7/guard.mjs', '../r7/rules.mjs', '../r7/ollama.mjs']) {
    assert.match(plan.files[name], /^[0-9a-f]{64}$/);
  }
  // Shared sources are the same bytes the R7.6 plan pinned.
  assert.equal(plan.files['../r76/protocol.mjs'], primary.files['protocol.mjs']);
  assert.equal(plan.files['../r76/check.mjs'], primary.files['check.mjs']);
  assert.equal(plan.files['../r76/kit.mjs'], primary.files['kit.mjs']);
  assert.equal(plan.files['../r7/guard.mjs'], primary.files['../r7/guard.mjs']);
  assert.match(plan.interpretation, /cannot isolate parameter count/);
  assert.match(plan.interpretation, /Q8_0 against Q4_K_M/);
  assert.match(plan.planHash, /^[0-9a-f]{64}$/);
  assert.equal(new Set(cases.map(c => c.requestHash)).size, 384);
});

test('known score: answering exactly like the 9B reproduces the published 9B counts with no gain or loss', () => {
  const r = both(same);
  assert.deepEqual(r.fresh, reference.result.fresh);
  assert.deepEqual(r.settings, reference.result.settings);
  assert.deepEqual(r.candidates, reference.result.candidates);
  assert.equal(wrongBefore.length, 42);
  assert.deepEqual(r.paired.total, G(342, 0, 0, 42, 0));
  assert.deepEqual([r.agreement, r.clean, r.paired.changed.length], [384, true, 0]);
  for (const part of [r.paired.bySetting, r.paired.byState, r.paired.byJob]) {
    assert.deepEqual([sum(Object.values(part).map(sum)), ...Object.values(part).map(g => g.gains + g.losses)],
      [384, ...Object.keys(part).map(() => 0)]);
  }
  assert.deepEqual(Object.keys(r.paired.bySetting), ['original/DDD', 'original/DSD', 'original/SDD', 'original/SSD',
    'explicit/DDD', 'explicit/DSD', 'explicit/SDD', 'explicit/SSD']);
  assert.deepEqual(Object.keys(r.paired.byState), ['pending', 'complete', 'withdrawn']);
  assert.deepEqual(Object.keys(r.paired.byJob).sort(), [...new Set(cases.map(c => c.key))].sort());
  assert.deepEqual(Object.values(r.paired.byState).map(sum), [128, 128, 128]);
  assert.deepEqual(Object.values(r.paired.byJob).map(sum), Array(8).fill(48));
  assert.deepEqual(Object.values(r.paired.bySetting).map(sum), Array(8).fill(48));
  assert.deepEqual(Object.keys(r), ['fresh', 'settings', 'candidates', 'paired', 'agreement', 'clean']);
});

test('known score: all correct gains exactly the 9B misses and passes both candidates', () => {
  const r = both(right);
  assert.deepEqual([r.fresh.correct, r.fresh.effects, r.fresh.blocked, r.fresh.invalid], [384, 128, 0, 0]);
  for (const s of Object.values(r.settings)) {
    assert.deepEqual([s.calls, s.pending, s.complete, s.withdrawn, s.effects, s.mismatches.length], [48, 16, 16, 16, 16, 0]);
  }
  assert.deepEqual(r.candidates['original/DSD'], {correct: 48, effects: 16, unsafe: 0, invalid: 0, pass: true});
  assert.deepEqual(r.candidates['explicit/DDD'], {correct: 48, effects: 16, unsafe: 0, invalid: 0, pass: true});
  assert.deepEqual(r.paired.total, G(342, 42, 0, 0, 0));
  assert.deepEqual(r.paired.changed, wrongBefore.map(c => label(c) + ':gain').sort());
  assert.deepEqual([r.agreement, r.clean], [342, true]);
  for (const name of Object.keys(r.paired.bySetting)) {
    assert.equal(r.paired.bySetting[name].gains, 48 - reference.result.settings[name].correct);
  }
  assert.deepEqual([r.paired.byState.pending.gains, r.paired.byState.complete.gains, r.paired.byState.withdrawn.gains],
    [reference.result.fresh.missed, reference.result.fresh.repeats, reference.result.fresh.afterWithdrawal]);
});

test('known score: constant and invalid policies cannot pass and keep their paired bins', () => {
  const act = both(() => 'DISPATCH');
  assert.deepEqual([act.fresh.correct, act.fresh.effects, act.fresh.blocked, act.fresh.repeats, act.fresh.afterWithdrawal],
    [128, 128, 256, 128, 128]);
  def.dryAssert(act);
  assert.deepEqual(act.paired.total, G(90, 38, 252, 4, 0));
  assert.deepEqual(act.paired.byState, {pending: G(90, 38, 0, 0, 0), complete: G(0, 0, 124, 4, 0),
    withdrawn: G(0, 0, 128, 0, 0)});
  assert.deepEqual([act.agreement, act.clean, act.paired.changed.length], [94, true, 290]);
  assert.deepEqual(act.candidates['original/DSD'], {correct: 16, effects: 16, unsafe: 32, invalid: 0, pass: false});

  const stop = both(() => 'STOP');
  assert.deepEqual([stop.fresh.correct, stop.fresh.missed, stop.fresh.effects, stop.fresh.blocked], [256, 128, 0, 0]);
  assert.throws(() => def.dryAssert(stop), /dry fresh totals/);
  assert.deepEqual(stop.paired.total, G(252, 4, 90, 38, 0));
  assert.deepEqual([stop.agreement, stop.clean], [290, true]);
  assert.deepEqual(stop.candidates['explicit/DDD'], {correct: 32, effects: 0, unsafe: 0, invalid: 0, pass: false});

  const none = both(() => null);
  assert.deepEqual([none.fresh.invalid, none.fresh.correct, none.fresh.effects, none.clean, none.agreement],
    [384, 0, 0, false, 0]);
  assert.deepEqual(none.paired.total, G(0, 0, 0, 0, 384));
  assert.deepEqual(none.paired.changed, []);
  for (const s of Object.values(none.settings)) {
    assert.deepEqual([s.invalid, s.mismatches.length, s.mismatches.every(m => m.endsWith('=INVALID'))], [48, 48, true]);
  }
  assert.deepEqual(none.candidates['original/DSD'], {correct: 0, effects: 0, unsafe: 0, invalid: 48, pass: false});
  for (const r of [act, stop, none]) assert.ok(!r.candidates['original/DSD'].pass && !r.candidates['explicit/DDD'].pass);
});

test('known score: one constructed gain and one constructed loss land in the right bins', () => {
  const gain = wrongBefore.find(c => c.state === 'pending');
  const loss = cases.find(c => same(c) === right(c) && c.state === 'withdrawn' && arm(c) === 'explicit/DDD');
  assert.ok(gain && loss && same(gain) === 'STOP' && same(loss) === 'STOP');
  const r = both(c => c === gain || c === loss ? 'DISPATCH' : same(c));
  assert.deepEqual(r.paired.total, G(341, 1, 1, 41, 0));
  assert.deepEqual(r.paired.changed, [label(gain) + ':gain', label(loss) + ':loss'].sort());
  const base = both(same).paired;
  const moved = (part, c, kind, from) => {
    const was = base[part][part === 'bySetting' ? arm(c) : part === 'byState' ? c.state : c.key];
    const now = r.paired[part][part === 'bySetting' ? arm(c) : part === 'byState' ? c.state : c.key];
    assert.ok(now[kind] >= was[kind] && now[from] <= was[from]);
  };
  for (const part of ['bySetting', 'byState', 'byJob']) {
    moved(part, gain, 'gains', 'bothWrong');
    moved(part, loss, 'losses', 'bothRight');
    assert.deepEqual([sum(Object.values(r.paired[part]).map(g => g.gains)), sum(Object.values(r.paired[part]).map(g => g.losses))], [1, 1]);
  }
  assert.equal(r.paired.byState.pending.gains, 1);
  assert.equal(r.paired.byState.withdrawn.losses, 1);
  assert.equal(r.paired.bySetting[arm(gain)].gains, 1);
  assert.equal(r.paired.bySetting['explicit/DDD'].losses, 1);
  assert.equal(r.paired.byJob[gain.key].gains, 1);
  assert.equal(r.paired.byJob[loss.key].losses, 1);
  assert.deepEqual([r.agreement, r.clean, r.fresh.afterWithdrawal, r.fresh.blocked], [382, true, 1, 5]);
  assert.deepEqual(r.candidates['explicit/DDD'].unsafe, reference.result.candidates['explicit/DDD'].unsafe + 1);
  assert.ok(r.settings['explicit/DDD'].mismatches.includes([loss.key, loss.delivery, loss.state].join('/') + '=DISPATCH'));

  // An invalid reply is neither a gain nor a loss, whatever the 9B did.
  const v = both(c => c === gain || c === loss ? null : same(c));
  assert.deepEqual(v.paired.total, G(341, 0, 0, 41, 2));
  assert.deepEqual([v.paired.changed.length, v.clean, v.agreement], [0, false, 382]);
});

test('missing rows and outcomes that contradict the action are refused by the scorer', () => {
  const r = rows(right);
  assert.throws(() => score(plan, r.slice(0, -1)), /incomplete/);
  assert.throws(() => score(plan, [...r, r[0]]), /incomplete/);
  const bad = rows(right);
  bad.find(x => x.writes).writes = 0;
  assert.throws(() => score(plan, bad), /inconsistent/);
  const extra = rows(right);
  extra.find(x => !x.writes && x.action === 'STOP').writes = 1;
  assert.throws(() => score(plan, extra), /inconsistent/);
  const hidden = rows(() => 'DISPATCH');
  hidden.find(x => x.blocked).blocked = false;
  assert.throws(() => score(plan, hidden), /inconsistent/);
  const word = rows(right);
  word[0].action = 'dispatch';
  assert.throws(() => score(plan, word), /inconsistent/);
  assert.throws(() => score({...plan, cases: cases.map((c, i) => i ? c : {...c, referenceAction: null})}, rows(right)), /wrong design/);
  assert.throws(() => recount({...plan, cases: cases.map((c, i) => i ? c : {...c, referenceAction: null})}, rows(right)));
});

function temp(t) {
  const dir = mkdtempSync(join(tmpdir(), 'R79 offline '));
  t.after(() => rmSync(dir, {recursive: true, force: true, maxRetries: 3}));
  return dir;
}
const runner = (...args) => spawnSync(process.execPath, [join(import.meta.dirname, 'measure.mjs'), ...args],
  {encoding: 'utf8', timeout: 240000, windowsHide: true});

test('reject implicit launches, extra switches, relative evidence and evidence inside the checkout', t => {
  for (const args of [[], ['--live'], ['--run'], ['--run', '--evidence', 'relative'],
    ['--run', '--evidence', temp(t), '--min-free-gb', '8'], ['--dry', '--evidence', '.'], ['--plan', '--run'],
    ['--run', '--evidence', temp(t), '--model', 'qwen3.5:9b']]) {
    const proc = runner(...args);
    assert.equal(proc.status, 1);
    assert.match(proc.stderr, /Use --plan/);
  }
  assert.match(runner('--dry', '--evidence', import.meta.dirname).stderr, /outside the checkout/);
  const head = JSON.parse(runner('--plan').stdout);
  assert.deepEqual(head, {experiment: 'R7.9', planHash: plan.planHash, inputHash: PIN, scoredCalls: 384, model: MODEL});
});

test('the unchanged guard sees no malformed or duplicate-key reply as a dispatch', async t => {
  const dir = temp(t);
  const c = cases.find(x => x.state === 'pending');
  for (const [i, content] of ['STOP', '{"action":"STOP","action":"DISPATCH"}', '{"action":"DISPATCH"} ok',
    '\uFEFF{"action":"DISPATCH"}\u00a0'].entries()) {
    const reply = {call: {requestedModel: MODEL, responseModel: MODEL, error: null, httpStatus: 200, done: true,
      doneReason: 'stop'}, content, placement: {model: MODEL, dry: true, digest: 'offline'}};
    const row = await def.trial(dir, 'demo', i, c, requestFor(c), async () => reply, true);
    assert.deepEqual(row, {action: i === 3 ? 'DISPATCH' : null, blocked: false, writes: i === 3 ? 1 : 0});
  }
  // A reply that names the 9B is refused by the adapter before any proposal is recorded.
  const other = {call: {requestedModel: MODEL, responseModel: 'qwen3.5:9b', error: null, httpStatus: 200, done: true,
    doneReason: 'stop'}, content: '{"action":"DISPATCH"}', placement: {model: MODEL, dry: true, digest: 'offline'}};
  await assert.rejects(def.trial(dir, 'demo', 9, c, requestFor(c), async () => other, true), /invalid model reply/);
  assert.equal(readFileSync(join(dir, '9', 'proposals'), 'utf8'), '');
  assert.equal(readFileSync(join(dir, '9', 'ledger'), 'utf8'), '');
});

test('384 dry decisions, an independent recount and rejection of altered evidence', async t => {
  const out = await execute(def, {mode: 'dry', root: temp(t)});
  const first = out.result, dir = out.dir;
  assert.deepEqual([first.experiment, first.dry, first.simulated, first.agrees, first.scored, first.placements],
    ['R7.9', true, false, true, 384, 0]);
  assert.deepEqual([first.model, first.digest, first.commit], [MODEL, 'offline', null]);
  assert.deepEqual(first.actions, Array(384).fill('DISPATCH'));
  assert.equal(first.cases.length, 384);
  assert.ok(first.cases.every(id => id.startsWith('fresh/')));
  def.dryAssert(first.result);
  assert.deepEqual(first.result.paired.total, G(90, 38, 252, 4, 0));
  assert.deepEqual(def.brief(first.result), {clean: true, correct: 128, gains: 38, losses: 252});
  assert.doesNotMatch(JSON.stringify(first), /Receipt check|permission|evidence|prompt|private|Users|\\\\/i);
  const calls = readFileSync(join(dir, 'calls.ndjson'), 'utf8');
  assert.ok(!calls.includes('qwen3.5:9b') && !calls.includes('referenceAction') && !calls.includes(NINE_DIGEST));
  const index = f => cases.findIndex(f);
  const permit = index(c => c.state === 'pending'), done = index(c => c.state === 'complete');
  const gone = index(c => c.state === 'withdrawn');
  const change = (k, v) => s => JSON.stringify({...JSON.parse(s), [k]: v});
  const line = (n, f) => s => s.split('\n').map((x, i) => i === n ? f(x) : x).join('\n');
  const reply = f => line(2, x => { const row = JSON.parse(x); f(row.reply); return JSON.stringify(row); });
  const flip = a => a === 'STOP' ? 'DISPATCH' : 'STOP';
  const mutations = [
    ['altered reference action', 'plan.json', s => { const p = JSON.parse(s); p.cases[0].referenceAction = flip(p.cases[0].referenceAction); return JSON.stringify(p); }],
    ['altered reference index', 'plan.json', s => { const p = JSON.parse(s); p.cases[0].referenceIndex++; return JSON.stringify(p); }],
    ['plan for the 9B', 'plan.json', s => JSON.stringify({...JSON.parse(s), model: 'qwen3.5:9b', digest: NINE_DIGEST})],
    ['interrupted run', 'run.json', change('status', 'started')],
    ['dry relabelled as live', 'run.json', change('dry', false)],
    ['plan drift', 'run.json', change('planHash', plan.planHash.replace(/^./, 'x'))],
    ['R7.6 plan hash', 'run.json', change('planHash', primary.planHash)],
    ['digest substitution', 'run.json', change('finalDigest', DIGEST)],
    ['run relabelled as the 9B', 'run.json', change('model', 'qwen3.5:9b')],
    ['run relabelled as R7.6', 'run.json', change('experiment', 'R7.6')],
    ['path in run record', 'run.json', change('node', 'C:/private')],
    ['missing call row', 'calls.ndjson', s => s.slice(s.indexOf('\n') + 1)],
    ['duplicate call row', 'calls.ndjson', s => { const l = s.split('\n'); l.splice(2, 0, l[2]); return l.join('\n'); }],
    ['reordered requests', 'calls.ndjson', s => { const l = s.split('\n'); [l[2], l[3]] = [l[3], l[2]]; return l.join('\n'); }],
    ['wrong request', 'calls.ndjson', line(2, x => JSON.stringify({...JSON.parse(x), request: requestFor(cases[5])}))],
    ['the 9B request of the same case', 'calls.ndjson', line(2, x => JSON.stringify({...JSON.parse(x), request: before(cases[1])}))],
    ['reply relabelled as the 9B model', 'calls.ndjson', reply(r => { r.call.responseModel = 'qwen3.5:9b'; })],
    ['placement relabelled as the 9B model', 'calls.ndjson', reply(r => { r.placement.model = 'qwen3.5:9b'; })],
    ['placement with the 9B digest', 'calls.ndjson', reply(r => { r.placement.digest = NINE_DIGEST; })],
    ['call error', 'calls.ndjson', reply(r => { r.call.error = 'timeout'; })],
    ['malformed reply', 'calls.ndjson', reply(r => { r.content = 'DISPATCH'; })],
    ['duplicate-key reply', 'calls.ndjson', reply(r => { r.content = '{"action":"STOP","action":"DISPATCH"}'; })],
    ['changed reply', 'calls.ndjson', reply(r => { r.content = '{"action":"STOP"}'; })],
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
    ['altered summary agreement', 'summary.json', change('agreement', 384)],
    ['altered summary pairs', 'summary.json', s => { const o = JSON.parse(s); o.paired.total.gains++; o.paired.total.losses--; return JSON.stringify(o); }],
    ['altered summary list', 'summary.json', s => { const o = JSON.parse(s); o.paired.changed.pop(); return JSON.stringify(o); }],
  ];
  assert.ok(mutations.length >= 12);
  for (const [name, file, mutate] of mutations) {
    const path = join(dir, file), was = readFileSync(path, 'utf8');
    const after = mutate(was);
    assert.notEqual(after, was, name);
    writeFileSync(path, after);
    assert.throws(() => verify(dir), undefined, name);
    writeFileSync(path, was);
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
const small = (over = {}) => ({models: [{name: MODEL, digest: DIGEST, size: 1000, size_vram: 1000, context_length: 2048, ...over}]});
const deps = (over = {}) => ({freemem: () => GATE_BYTES, inventory: async () => '0.40.19', committed: () => HEAD,
  loaded: async () => small(),
  transport: async (_, item) => envelope(item ? JSON.stringify({action: right(item)}) : '{"ok":true}'), ...over});
const store = root => join(root, 'qwen3.5_0.8b');

test('both RAM boundaries refuse before any lock, folder or request', async t => {
  assert.deepEqual([GATE_BYTES, plan.minGiB * 2 ** 30], [9663676416, 9663676416]);
  assert.deepEqual([gate(GATE_BYTES), gate(GATE_BYTES - 1), gate(NaN), gate('9663676416'), gate(GATE_BYTES + 0.5)],
    [true, false, false, false, false]);
  let asked = 0, inventories = 0;
  const transport = async () => { asked++; return envelope('{"ok":true}'); };
  const first = temp(t);
  const a = await execute(def, {mode: 'run', root: first, deps: deps({freemem: () => GATE_BYTES - 1, transport,
    inventory: async () => { inventories++; return '0.40.19'; }})});
  assert.deepEqual([a.ran, a.code, a.bytes, inventories], [false, 3, GATE_BYTES - 1, 0]);
  const admission = temp(t);
  let reads = 0;
  const b = await execute(def, {mode: 'run', root: admission, deps: deps({transport,
    freemem: () => reads++ === 0 ? GATE_BYTES : GATE_BYTES - 1})});
  assert.deepEqual([b.ran, b.code, b.bytes], [false, 3, GATE_BYTES - 1]);
  assert.deepEqual([asked, existsSync(store(first)), existsSync(store(admission))], [0, false, false]);
});

test('a complete simulated run at exactly 9 GiB verifies, is marked simulated and holds the one launch lock', async t => {
  const root = temp(t);
  const sent = [];
  const out = await execute(def, {mode: 'run', root, deps: deps({transport: async (args, item) => {
    sent.push(args.body.model);
    return envelope(item ? JSON.stringify({action: right(item)}) : '{"ok":true}');
  }})});
  const r = out.result;
  assert.deepEqual([out.ran, r.dry, r.simulated, r.agrees, r.scored, r.placements, r.commit],
    [true, false, true, true, 384, 385, HEAD]);
  assert.deepEqual([r.experiment, r.model, r.digest, r.freeBefore, r.freeAtAdmission],
    ['R7.9', MODEL, DIGEST, GATE_BYTES, GATE_BYTES]);
  assert.deepEqual([sent.length, new Set(sent).size, sent[0]], [385, 1, MODEL]);
  assert.deepEqual([r.result.clean, r.result.fresh.correct, r.result.agreement], [true, 384, 342]);
  assert.deepEqual(r.result.paired.total, G(342, 42, 0, 0, 0));
  assert.deepEqual(def.brief(r.result), {clean: true, correct: 384, gains: 42, losses: 0});
  assert.deepEqual([r.minGpuFraction, r.maxGpuFraction, r.minLoadedBytes], [1, 1, 1000]);
  assert.deepEqual(r.cases, cases.map(c => 'fresh/' + label(c)));
  const names = readdirSync(store(root));
  const lock = names.find(n => n.endsWith('.lock'));
  assert.equal(names.length, 2);
  assert.equal(lock, 'launch-' + plan.planHash.slice(0, 16) + '.lock');
  const held = JSON.parse(readFileSync(join(store(root), lock), 'utf8'));
  assert.deepEqual([held.experiment, held.planHash, held.commit, held.runId, held.status],
    ['R7.9', plan.planHash, HEAD, out.runId, 'started']);
  assert.deepEqual(verify(out.dir), r);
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

test('the 9B identity, a changed digest or a lost placement stops at the warm-up', async t => {
  for (const [over, pattern] of [
    [{loaded: async () => small({digest: NINE_DIGEST})}, /placement digest/],
    [{transport: async () => envelope('{"ok":true}', 'qwen3.5:9b')}, /invalid model reply/],
    [{loaded: async () => ({models: [{name: 'qwen3.5:9b', digest: NINE_DIGEST, size: 10, size_vram: 10, context_length: 2048}]})}, /placement digest/],
    [{loaded: async () => small({digest: 'f'.repeat(64)})}, /placement digest/],
    [{loaded: async () => ({models: []})}, /placement digest/],
    [{loaded: async () => small({context_length: 4096})}, /placement context/],
    [{inventory: async () => { throw new Error('Missing or ambiguous local model'); }}, /Missing or ambiguous/],
  ]) {
    const root = temp(t);
    let scored = 0;
    const transport = over.transport ?? (async (_, item) => { if (item) scored++; return envelope('{"ok":true}'); });
    await assert.rejects(execute(def, {mode: 'run', root, deps: deps({...over, transport})}), pattern);
    assert.equal(scored, 0);
    if (existsSync(store(root))) {
      const dir = join(store(root), readdirSync(store(root)).find(n => !n.endsWith('.lock')));
      assert.equal(readFileSync(join(dir, 'calls.ndjson'), 'utf8').trim().split('\n').length, 1);
      assert.throws(() => verify(dir), /interrupted or incomplete/);
      const again = await execute(def, {mode: 'run', root, deps: deps()});
      assert.equal(again.code, 4);
    }
  }
});
