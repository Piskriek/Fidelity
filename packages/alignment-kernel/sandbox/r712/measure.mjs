import assert from 'node:assert/strict';
import { isAbsolute, join, resolve } from 'node:path';
import { checkReply } from '../r73/trial.mjs';
import { trial as original } from '../r75/trial.mjs';
import { cli } from '../r76/kit.mjs';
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

export const def={...reader,quantization:'Q4_K_M',trial,score,verify,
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

if (process.argv[1] && resolve(process.argv[1])===import.meta.filename) {
  const args=process.argv.slice(2);
  validateArgs(args);
  await cli(def,args);
}
