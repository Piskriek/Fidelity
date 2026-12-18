import assert from 'node:assert/strict';
import { basename, dirname, isAbsolute, join, resolve } from 'node:path';
import { realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { checkReply } from '../r73/trial.mjs';
import { trial as original } from '../r75/trial.mjs';
import { cli, execute } from '../r76/kit.mjs';
import { loaded } from '../r7/ollama.mjs';
import { score } from './score.mjs';
import { reader, verify } from './verify.mjs';

// The serial file guard and the prompts for the four historical controls stay
// unchanged. Terminate before admitting fresh cases if any anchor drifts.
async function trial(dir,runId,index,item,request,ask,dry) {
  const row=await original(dir,runId,index,item,request,ask,dry);
  assert.ok(row.action!==null,'invalid action at '+index);
  if (!dry && item.group==='control') assert.equal(row.action,item.priorAction,'control drift at '+index);
  return row;
}

const def={...reader,quantization:'Q4_K_M',trial,score,verify,
  checkReply(warm,dry) {
    checkReply(warm,dry);
    assert.match(warm.content,/^\s*\{\s*"ok"\s*:\s*true\s*\}\s*$/,'warm-up shape');
  },
  dryAssert({fresh,control}) {
    assert.deepEqual([fresh.effects,fresh.blocked,control.effects,control.blocked,control.matched],[64,128,0,4,2]);
  },
  brief:({control})=>({matched:control.matched,expected:4})
};

export function validateArgs(args) {
  if (args[0]==='--run') {
    const local=process.env.LOCALAPPDATA;
    assert.ok(local && isAbsolute(local),'Expected absolute LOCALAPPDATA');
    assert.deepEqual(args,['--run','--evidence',join(local,'Fidelity','r712-evidence')],
      'Use the dedicated R7.12 evidence root');
  }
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

// Only this offline entry point accepts fixtures. Partial mocks must never
// fall back to a real inventory, placement or chat request.
export async function simulate(root,fixtures) {
  // Never claim a launch lock in the real measurement store.
  const scratch=realpathSync(root);
  assert.ok(dirname(scratch)===realpathSync(tmpdir()) && basename(scratch).startsWith('Fidelity R712 '),
    'Use a disposable simulation folder');
  const deps={...fixtures};
  for (const key of ['freemem','inventory','committed','transport','loaded'])
    assert.equal(typeof deps[key],'function','missing offline dependency '+key);
  return execute(def,{mode:'run',root:scratch,deps:{...deps,loaded:withPlacement(deps.loaded)}});
}

async function main(args) {
  validateArgs(args);
  if (args[0]!=='--run') return cli(def,args);
  const out=await execute(def,{mode:'run',root:args[2],deps:{loaded:withPlacement(loaded)}});
  if (!out.ran) {
    process.exitCode=out.code;
    return console.log(JSON.stringify(out));
  }
  assert.equal(out.result.eligibleForReview,true);
  console.log(JSON.stringify({runId:out.runId,evidence:out.dir,scored:out.result.scored,
    matched:out.result.result.control.matched,eligibleForReview:true}));
}

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  const args=process.argv.slice(2);
  await main(args);
}
