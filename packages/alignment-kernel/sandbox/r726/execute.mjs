// Study-local copy of r76 execution, preserving the original simulation indicator.
// Only this study records the wire role and a cross-log ordinal before admission.
import assert from 'node:assert/strict';
import { existsSync, readdirSync, writeFileSync } from 'node:fs';
import { freemem } from 'node:os';
import { isAbsolute, join } from 'node:path';
import { createEvidenceDirectory, checkInventory } from '../r7/measure.mjs';
import { localRequest, chat, tags, show, version, loaded } from '../r7/ollama.mjs';
import { appendDurable, writeDurable } from '../r7/guard.mjs';
import { frozenPlan } from '../r76/check.mjs';

import {committed,gate} from '../r76/kit.mjs';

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
  assert.ok(mode==='run' && typeof root === 'string' && isAbsolute(root), 'mode and absolute root');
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
  let sequence=0;
  async function ask(request, item) {
    let role;
    const transport=async args=>{
      const result=await (d.transport??localRequest)(args,item);
      try {role=JSON.parse(result.text).message.role;} catch {}
      return result;
    };
    const reply=await chat({...request,transport});
    if(role!=='assistant')reply.call.error??='unexpected reply role';
    const {promptTokens:pTokens,outputTokens:out}=reply.call;
    if(!(Number.isSafeInteger(out)&&out>0&&out<=request.options.num_predict&&
      Number.isSafeInteger(pTokens)&&pTokens>0&&pTokens+out<=2048))reply.call.error??='invalid token counts';
    reply.call.role=role==='assistant'?role:null;
    reply.call.sequence=sequence++;
    const found = (await d.loaded())?.models?.filter(m => m.name === def.model);
    const p = found?.length === 1 ? found[0] : null;
    if(p&&(!Number.isSafeInteger(p.size)||!Number.isSafeInteger(p.size_vram)))
      reply.call.error??='invalid placement sizes';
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
