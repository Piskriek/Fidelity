// Node 24, opt-in. The loader replaces exactly one expression in a child
// process only. Neither disk sources nor sandbox workers are patched.
import {spawnSync} from 'node:child_process';
import {registerHooks} from 'node:module';
import {fileURLToPath} from 'node:url';

const cases = {
  risk:['load += br * ir;', 'load += br;'],
  ceiling:['ir > 1)', 'ir > 2)'],
  canary:['rc === undefined ? 0.8 : rc;', 'rc === undefined ? 0.78 : rc;'],
  control:['gated: load > capacity','gated: load >= capacity'],
};
const variant = process.env.FIDELITY_R6_MUTANT;
if (variant) {
  const target=new URL('./alignment_kernel.mjs',import.meta.url).href;
  const [before,after]=cases[variant];
  registerHooks({load(url,ctx,next) {
    const loaded=next(url,ctx);
    if(url!==target) return loaded;
    const source=String(loaded.source);
    if(source.split(before).length!==2) throw Error('Expected exactly one match');
    console.error('APPLIED_'+variant);
    return {...loaded,source:source.replace(before,after)};
  }});
} else {
  const results=[];
  for(const name of ['baseline',...Object.keys(cases)]) {
    const baseline=name==='baseline';
    const args=baseline ? [] : ['--import',import.meta.url];
    const child=spawnSync(process.execPath,[...args,'--test','--test-reporter=tap',
      'alignment_kernel.test.mjs','alignment_duties.test.mjs','alignment_r6.test.mjs'],{
      cwd:fileURLToPath(new URL('.',import.meta.url)), encoding:'utf8',timeout:30000,windowsHide:true,
      env:{SystemRoot:process.env.SystemRoot??'',FIDELITY_R6_MUTANT:baseline?'':name}
    });
    const output=child.stdout+child.stderr;
    const failures=[...output.matchAll(/^not ok \d+ - (.+)$/gm)].map(m=>m[1]);
    if(child.error || child.signal || !/^# tests \d+/m.test(output) ||
        (!baseline && !output.includes('APPLIED_'+name))) {
      throw child.error ?? Error('Invalid sensitivity run '+name+' '+output.slice(-300));
    }
    const expected=name==='control' ? 'S5: capacity' : 'R6: fractional risk';
    const passed=baseline ? child.status===0 && failures.length===0 :
      child.status===1 && output.includes('ERR_ASSERTION') && failures.some(t=>t.startsWith(expected));
    results.push({name,passed,failures});
    if(!passed) process.exitCode=1;
  }
  console.log(JSON.stringify(results,null,2));
}
