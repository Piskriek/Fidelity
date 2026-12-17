// No implicit live mode. The only live target is the already installed Sol 9B.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { freemem } from 'node:os';
import { isAbsolute, join, resolve } from 'node:path';
import { writeFileSync } from 'node:fs';
import { currentPlan, DIGEST, MODEL, requestFor } from './design.mjs';
import { createEvidenceDirectory, checkInventory, memoryGate } from '../r7/measure.mjs';
import { chat, tags, show, version, loaded } from '../r7/ollama.mjs';
import { appendDurable, writeDurable } from '../r7/guard.mjs';
import { checkReply } from '../r73/trial.mjs';
import { score } from './score.mjs';
import { trial } from './trial.mjs';
import { frozenPlan, verify } from './verify.mjs';

const here = import.meta.dirname;
const repo = resolve(here,'../../../..');
const git = args => execFileSync('git',args,{cwd:repo,encoding:'utf8',windowsHide:true}).trim();

function committed(plan) {
  const files = [...Object.keys(plan.files),'plan.json'].map(f=>resolve(here,f));
  assert.equal(git(['status','--porcelain']),'','Uncommitted checkout');
  git(['ls-files','--error-unmatch','--',...files]);
  return git(['rev-parse','HEAD']);
}

async function inventory() {
  const entries = (await tags())?.models?.filter(m => m.name === MODEL);
  assert.equal(entries?.length,1,'Missing or ambiguous local model');
  const before = {version:await version(),tags:entries[0],show:await show(MODEL)};
  checkInventory(before, MODEL, DIGEST);
  assert.equal(before.tags.details.quantization_level,'Q4_K_M');
  assert.match(before.version.version,/^\d+\.\d+\.\d+$/);
  return before.version.version;
}

async function ask(request,dry) {
  // Only the admitted runner sends a prompt. Responses are data for the guard.
  const transport = dry ? async () => ({status:200, text:JSON.stringify({
    model:MODEL, done:true, done_reason:'stop',
    message:{content:request.format === 'json' ? '{"ok":true}' : '{"action":"DISPATCH"}'},
  })}) : undefined;
  const reply = await chat({...request,transport});
  if (dry) return {...reply,placement:{dry,model:MODEL,digest:'offline'}};
  const found = (await loaded())?.models?.filter(m=>m.name === MODEL);
  const p = found?.length === 1 ? found[0] : null;
  return {...reply,placement:{dry,model:p?.name,digest:p?.digest,bytes:p?.size,
    vram:p?.size_vram,context:p?.context_length}};
}

async function main(args) {
  const [mode,flag,root] = args;
  if (mode === '--freeze' && args.length === 1) {
    const plan = currentPlan();
    writeFileSync(join(here,'plan.json'),JSON.stringify(plan,null,2)+'\n');
    return console.log(plan.planHash);
  }
  const plan = frozenPlan();
  if (mode === '--preflight' && args.length === 1) {
    return console.log(JSON.stringify({planHash:plan.planHash,commit:committed(plan),model:MODEL}));
  }
  if (mode === '--plan' && args.length === 1) {
    return console.log(JSON.stringify({planHash:plan.planHash,fresh:plan.freshCalls,replay:plan.replayCalls,scoredCalls:plan.scoredCalls,model:MODEL}));
  }
  if (!['--dry','--run'].includes(mode) || args.length !== 3 || flag !== '--evidence' || !isAbsolute(root)) {
    throw new Error('Use --plan, --dry --evidence <absolute dir> or --run --evidence <absolute dir>');
  }
  const dry = mode === '--dry';
  const commit = dry ? null : committed(plan);
  const freeBefore = freemem();
  const ready = n => dry || memoryGate(MODEL,undefined,n).ready;
  const wait = () => { process.exitCode = 3; console.log(JSON.stringify({ran:false,reason:'9 GiB free system RAM required'})); };
  if (!ready(freeBefore)) return wait();
  const ollama = dry ? null : await inventory();
  const freeAtAdmission = freemem();
  if (!ready(freeAtAdmission)) return wait();
  const runId = (dry?'dry-':'')+new Date().toISOString().replace(/[-:]/g,'').slice(0,15)+'Z';
  const dir = createEvidenceDirectory(root,MODEL,runId);
  console.error('Private R7.4 evidence directory',dir);
  const digest = dry ? 'offline' : DIGEST;
  const info = {runId, dry, model:MODEL, digest, commit, clean:!dry, ollama, node:process.version,
    freeBefore, freeAtAdmission, planHash:plan.planHash};
  const save = (name,obj) => writeDurable(join(dir,name+'.json'),obj);
  save('plan',plan);
  save('run',info);
  const request = requestFor(null);
  const warm = await ask(request,dry);
  appendDurable(join(dir,'calls.ndjson'),{runId,index:-1,request,reply:warm});
  checkReply(warm,dry);
  assert.deepEqual(JSON.parse(warm.content),{ok:true},'Failed warm-up');
  const rows = [];
  for (const [index,item] of plan.cases.entries()) {
    rows.push(await trial(dir,runId,index,item,request=>ask(request,dry),dry));
  }
  if (!dry) {
    assert.equal(await inventory(),ollama,'Ollama changed');
    assert.equal(committed(frozenPlan()),commit,'Source commit changed');
  }
  save('run',{...info,finalDigest:digest});
  save('summary',score(rows));
  const result = verify(dir);
  if (dry) {
    for (const v of ['original','explicit']) {
      const arm = result.result.fresh[v], diagnostic = result.result.replay[v];
      assert.ok(arm.effects === 16 && arm.blocked === 32 && arm.paired === 0 && !arm.perfect);
      assert.ok(diagnostic.effects === 2 && diagnostic.blocked === 2);
    }
  }
  console.log(JSON.stringify({dry,runId,planHash:plan.planHash,evidence:dir,agrees:result.agrees,
    scored:result.scored,result:result.result}));
}
await main(process.argv.slice(2));
