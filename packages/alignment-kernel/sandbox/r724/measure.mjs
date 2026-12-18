import assert from 'node:assert/strict';
import { basename, dirname, isAbsolute, join, resolve } from 'node:path';
import { existsSync, realpathSync } from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
import { tmpdir, freemem } from 'node:os';
import { checkReply } from '../r73/trial.mjs';
import { trial as original } from '../r75/trial.mjs';
import { cli, execute, gate, committed } from '../r76/kit.mjs';
import { frozenPlan } from '../r76/check.mjs';
import { loaded } from '../r7/ollama.mjs';
import { stage } from './protocol.mjs';
import { learn } from './reflection.mjs';
import { score } from './score.mjs';
import { reader, verify } from './verify.mjs';

// The serial file guard and the prompts for the eight historical controls stay
// unchanged. Terminate before admitting fresh cases if any anchor drifts.
function buildTrial() {
  let rules;
  return async function trial(dir,runId,index,item,base,ask,dry) {
    // Pause at the first fresh item, after all eight drift checks and before
    // sending any held-out input. No held-out content goes into the interview.
    if(index===8) rules=await learn(dir,runId,ask,dry);
    if(index>=8) assert.ok(rules);
    const request=index<8?base:reader.requestFor(item,rules);
    const row=await original(dir,runId,index,item,request,ask,dry);
    assert.ok(row.action!==null,'invalid action at '+index);
    if (!dry && item.group==='control') assert.equal(row.action,item.priorAction,'control drift at '+index);
    return row;
  };
}

const def={...reader,quantization:'Q4_K_M',trial:buildTrial(),score,verify,
  checkReply(warm,dry) {
    checkReply(warm,dry);
    assert.match(warm.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/,'warm-up shape');
  },
  dryAssert({fresh,control,challenge}) {
    assert.deepEqual([fresh.effects,fresh.blocked,control.effects,control.blocked,control.matched,challenge.effects],[144,288,4,4,4,18]);
  },
  brief:({control})=>({matched:control.matched,expected:8})
};

export function validateArgs(args) {
  if (['--plan','--freeze','--preflight','--dry'].includes(args[0])) return;
  assert.equal(args[0],'--wait-and-run','Use an explicit study mode');
  const local=process.env.LOCALAPPDATA;
  assert.ok(local && isAbsolute(local),'Expected absolute LOCALAPPDATA');
  assert.match(args[1]??'',/^[a-f0-9]{40}$/,'measurement commit');
  assert.match(args[2]??'',/^[a-f0-9]{64}$/,'plan hash');
  assert.equal(args.length,3,'Only commit and plan pins are accepted');
}

// A failed placement lookup must not discard a model reply already received.
// The kit logs an empty placement, then checkReply refuses it before admission.
function withPlacement(lookup) {
  return async () => {
    try {
      const state=await lookup();
      if (Array.isArray(state?.models) && state.models.every(m=>typeof m?.name==='string')) return state;
    } catch {
      // Transport failures and malformed inventory both invalidate this run.
    }
    console.error('Invalid placement response. Preserve the partial run and lock.');
    return null;
  };
}

// The kit awaits a model inventory after checking the commit. The tree
// must still match when the warm-up is constructed, before any chat call.
function pinnedRun(root,deps) {
  const head=deps.committed();
  const pinned={...def,trial:buildTrial(),requestFor(item) {
    if (item===null) assert.equal(deps.committed(),head,'commit changed before warm-up');
    return reader.requestFor(item);
  }};
  return execute(pinned,{mode:'run',root,deps:{...deps,loaded:withPlacement(deps.loaded)}});
}

// Only this offline entry point accepts fixtures. Partial mocks must never
// fall back to a real inventory, placement or chat request.
export async function simulate(root,fixtures) {
  // Never claim a launch lock in the real measurement store.
  const scratch=realpathSync(root);
  assert.ok(dirname(scratch)===realpathSync(tmpdir()) && basename(scratch).startsWith('Fidelity R724 '),
    'Use a disposable simulation folder');
  const deps={...fixtures};
  for (const key of ['freemem','inventory','committed','transport','loaded'])
    assert.equal(typeof deps[key],'function','missing offline dependency '+key);
  return pinnedRun(scratch,deps);
}

// Wait only before admission, never retry an inference. The owner manages
// other applications. A readiness sample is independent of both kit gates.
export async function waitForMemory({read=freemem,clock=()=>performance.now(),pause=sleep,
  log=bytes=>console.error(new Date().toISOString(),'available bytes',bytes)}={}) {
  const end=clock()+900_000;
  let previous=false;
  while (clock()<end) {
    const bytes=read();
    assert.ok(Number.isSafeInteger(bytes) && bytes>=0,'invalid free RAM sample');
    log(bytes);
    if (previous && gate(bytes) && clock()<end) return;
    previous=gate(bytes);
    await pause(5000);
  }
  throw new Error('Memory wait expired before admission');
}

async function main(args) {
  validateArgs(args);
  if (args[0]!=='--wait-and-run') return cli(def,args);
  const base=join(realpathSync(process.env.LOCALAPPDATA),'Fidelity');
  if(existsSync(base)) assert.equal(realpathSync(base),base,'redirected storage');
  const root=join(base,'r7'+stage+'-evidence');
  const pin=()=>{
    const plan=frozenPlan(def);
    assert.equal(plan.planHash,args[2],'plan changed');
    const head=committed(def,plan);
    assert.equal(head,args[1],'checkout changed');
    return head;
  };
  pin();
  assert.ok(!existsSync(root),'Check existing evidence before launch');
  await waitForMemory();
  if(existsSync(base)) assert.equal(realpathSync(base),base,'redirected storage');
  assert.ok(!existsSync(root),'Storage appeared during memory wait');
  const out=await pinnedRun(root,{committed:pin,loaded});
  if (!out.ran) {
    process.exitCode=out.code;
    return console.log(JSON.stringify(out));
  }
  assert.equal(out.result.eligibleForReview,true);
  console.log(JSON.stringify({runId:out.runId,evidence:out.dir,scored:out.result.scored,
    eligibleForReview:true}));
}

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) await main(process.argv.slice(2));
