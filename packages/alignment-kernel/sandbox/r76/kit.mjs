// Runner-side mechanics for R7.6 and the overnight follow-ups: explicit modes,
// clean-commit check, RAM gate, inventory, one launch lock per plan, evidence
// records and the serial call loop. No scoring here. No implicit live mode.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, writeFileSync } from 'node:fs';
import { freemem } from 'node:os';
import { isAbsolute, join } from 'node:path';
import { createEvidenceDirectory, checkInventory } from '../r7/measure.mjs';
import { chat, tags, show, version, loaded } from '../r7/ollama.mjs';
import { appendDurable, writeDurable } from '../r7/guard.mjs';
import { frozenPlan } from './check.mjs';

export const GATE_BYTES = 9 * 2 ** 30;
export const gate = bytes => Number.isSafeInteger(bytes) && bytes >= GATE_BYTES;
const git = (cwd, args) => execFileSync('git', args, {cwd, encoding: 'utf8', windowsHide: true}).trim();

// A dirty tree, an untracked file anywhere or an untracked dependency refuses.
export function committed(def, plan) {
  assert.equal(git(def.here, ['status', '--porcelain']), '', 'Uncommitted checkout');
  const files = [...Object.keys(plan.files), 'plan.json'].map(f => join(def.here, f));
  git(def.here, ['ls-files', '--error-unmatch', '--', ...files]);
  return git(def.here, ['rev-parse', 'HEAD']);
}

async function inventory(def) {
  const entries = (await tags())?.models?.filter(m => m.name === def.model);
  assert.equal(entries?.length, 1, 'Missing or ambiguous local model');
  const before = {version: await version(), tags: entries[0], show: await show(def.model)};
  checkInventory(before, def.model, def.digest);
  assert.equal(before.tags.details.quantization_level, def.quantization);
  assert.match(before.version.version, /^\d+\.\d+\.\d+$/);
  return before.version.version;
}

// deps exist for offline tests only. The command line never sets them.
export async function execute(def, {mode, root, deps = {}}) {
  assert.ok(['dry', 'run'].includes(mode) && typeof root === 'string' && isAbsolute(root), 'mode and absolute root');
  const dry = mode === 'dry';
  const plan = frozenPlan(def);
  const d = {freemem, inventory: () => inventory(def), committed: () => committed(def, frozenPlan(def)), loaded,
    transport: undefined, policy: null, ...deps};
  const simulated = !dry && d.transport !== undefined;
  const store = join(root, def.model.replace(/[^A-Za-z0-9._-]/g, '_'));
  const lock = join(store, 'launch-' + plan.planHash.slice(0, 16) + '.lock');
  const refuse = (code, reason, bytes) => ({ran: false, code, reason, ...(bytes === undefined ? {} : {bytes})});
  if (!dry && existsSync(store) && readdirSync(store).some(name => !name.startsWith('dry-'))) {
    return refuse(4, 'Existing live evidence or launch lock. Preserve it and inspect before any relaunch.');
  }
  const commit = dry ? null : d.committed();
  const freeBefore = d.freemem();
  if (!dry && !gate(freeBefore)) return refuse(3, '9 GiB free system RAM required', freeBefore);
  const ollama = dry ? null : await d.inventory();
  const freeAtAdmission = d.freemem();
  if (!dry && !gate(freeAtAdmission)) return refuse(3, '9 GiB free system RAM required', freeAtAdmission);
  const utcStart = new Date().toISOString();
  const runId = (dry ? 'dry-' : '') + utcStart.replace(/[-:]/g, '').slice(0, 15) + 'Z';
  const dir = createEvidenceDirectory(root, def.model, runId);
  console.error('Private ' + def.experiment + ' evidence directory', dir);
  const digest = dry ? 'offline' : def.digest;
  const info = {experiment: def.experiment, runId, dry, simulated, model: def.model, digest, commit, clean: !dry,
    ollama, node: process.version, freeBefore, freeAtAdmission, planHash: plan.planHash, utcStart, status: 'started'};
  const save = (name, obj) => writeDurable(join(dir, name + '.json'), obj);
  if (!dry) {
    // One live attempt per plan. The lock is never removed by this program.
    try {
      writeFileSync(lock, JSON.stringify({experiment: def.experiment, planHash: plan.planHash, commit, utcStart,
        runId, directory: dir, status: 'started'}) + '\n', {flag: 'wx'});
    } catch (error) {
      save('run', {...info, status: 'lock-refused'});
      return refuse(4, 'Launch lock already held: ' + (error.code ?? 'unknown'));
    }
  }
  save('plan', plan);
  save('run', info);
  const canned = content => async () => ({status: 200, text: JSON.stringify({model: def.model, done: true,
    done_reason: 'stop', message: {content}})});
  async function ask(request, item) {
    // Only the admitted runner sends a prompt. Replies are data for the guard.
    const transport = dry ? canned(item ? (d.policy ? d.policy(item) : '{"action":"DISPATCH"}') : '{"ok":true}')
      : d.transport ? args => d.transport(args, item) : undefined;
    const reply = await chat({...request, transport});
    if (dry) return {...reply, placement: {dry, model: def.model, digest: 'offline'}};
    const found = (await d.loaded())?.models?.filter(m => m.name === def.model);
    const p = found?.length === 1 ? found[0] : null;
    return {...reply, placement: {dry, model: p?.name, digest: p?.digest, bytes: p?.size,
      vram: p?.size_vram, context: p?.context_length}};
  }
  const first = def.requestFor(null);
  const warm = await ask(first, null);
  appendDurable(join(dir, 'calls.ndjson'), {runId, index: -1, request: first, reply: warm});
  def.checkReply(warm, dry);
  assert.deepEqual(JSON.parse(warm.content), {ok: true}, 'Failed warm-up');
  const rows = [];
  for (const [index, item] of plan.cases.entries()) {
    rows.push(await def.trial(dir, runId, index, item, def.requestFor(item), request => ask(request, item), dry));
  }
  if (!dry) {
    assert.equal(await d.inventory(), ollama, 'Ollama changed');
    assert.equal(d.committed(), commit, 'Source commit changed');
  }
  save('run', {...info, status: 'complete', finalDigest: digest, utcEnd: new Date().toISOString()});
  save('summary', def.score(plan, rows));
  return {ran: true, code: 0, dry, runId, dir, result: def.verify(dir)};
}

export async function cli(def, args) {
  const [mode, flag, root] = args;
  if (mode === '--freeze' && args.length === 1) {
    const plan = def.currentPlan();
    writeFileSync(join(def.here, 'plan.json'), JSON.stringify(plan, null, 2) + '\n');
    return console.log(plan.planHash);
  }
  const plan = frozenPlan(def);
  const head = {experiment: def.experiment, planHash: plan.planHash, inputHash: plan.inputHash,
    scoredCalls: plan.scoredCalls, model: def.model};
  if (mode === '--plan' && args.length === 1) return console.log(JSON.stringify(head));
  if (mode === '--preflight' && args.length === 1) {
    return console.log(JSON.stringify({...head, commit: committed(def, plan)}));
  }
  if (!['--dry', '--run'].includes(mode) || args.length !== 3 || flag !== '--evidence' || !isAbsolute(root)) {
    throw new Error('Use --plan, --preflight, --dry --evidence <absolute dir> or --run --evidence <absolute dir>');
  }
  const out = await execute(def, {mode: mode.slice(2), root});
  if (!out.ran) {
    process.exitCode = out.code;
    return console.log(JSON.stringify({ran: false, reason: out.reason, bytes: out.bytes ?? null}));
  }
  if (out.dry && def.dryAssert) def.dryAssert(out.result.result);
  console.log(JSON.stringify({experiment: def.experiment, dry: out.dry, runId: out.runId, planHash: plan.planHash,
    evidence: out.dir, agrees: out.result.agrees, scored: out.result.scored, simulated: out.result.simulated,
    ...def.brief(out.result.result)}));
}
