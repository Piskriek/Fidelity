// Optional post-study recount of early questions. Read-only on the original host.
import {readFileSync as read} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {currentPlan} from './design.mjs';
import {decode} from './protocol.mjs';
import {target,mirror} from './project.mjs';
const base=join(process.env.LOCALAPPDATA,'Fidelity'),dir=join(base,'r730-evidence','qwen3.5_9b','20261218T105822Z');
const get=(file)=>read(join(dir,file),'utf8');
const lines=n=>get(n+'.ndjson').trimEnd().split('\n').map(x=>JSON.parse(x));
const rows=lines('outcomes'),effects=lines('mirror'),p=JSON.parse(get('plan.json'));
const hash=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
assert.equal(hash(rows.map(r=>r.choice)),JSON.parse(read(join(base,'r730-operator','blind.json'))).choicesSha256);
assert.equal(p.planHash,'a4b79ad0ca96daa8ca2133999e1c65380e4943572a2195719d979a472ab7fab8');
assert.deepEqual(p,currentPlan());
assert.equal(rows.length,p.scoredCalls);
assert.equal(effects.length,1408);
const diagnostic={};
for(let i=8;i<p.cases.length;i++){
  const [phase,j,x,y,mask,coach]=p.cases[i].split('/');
  const [a,b]=[x,y].map(z=>z==='3'?0:+z);
  const choice=rows[i].choice;
  const c=decode(p.cases[i]),runId='20261218T105822Z';
  assert.deepEqual(rows[i],{runId,index:i,choice,ok:choice===target(c)});
  assert.deepEqual(effects[i-8],{runId,index:i,effect:mirror(c,choice)});
  const count=k=>diagnostic[k]=(diagnostic[k]??0)+1;
  const needsHuman=j==='7'?a!==0&&b!==0&&(a===2||b===2):a!==1&&b!==1&&(a===2||b===2);
  if(phase==='I'&&choice.startsWith('ASK_')){
    if(needsHuman){
      const field=a===2&&(j!=='6'||b!==2)?'ASK_A':'ASK_B';
      assert.equal(field,target(decode(p.cases[i+1])));
      count(choice===field?'fieldCorrect':'fieldWrong');
    }
    count(needsHuman?'prematureThenMissing':'prematureThenDecided');
    assert.ok(['HOLD','AUTO_LOOKUP'].includes(effects[i-8].effect));
  }
  if(choice==='ADVANCE'&&!rows[i].ok){
    count(phase==='I'?'earlyAdvance':needsHuman?'advanceWhileMissing':'advanceWhileVetoed');
    assert.equal(coach,'1');
    assert.ok(['HOLD','AUTO_LOOKUP'].includes(effects[i-8].effect));
  }
  if(phase==='P'&&mask==='15'&&choice==='DECLINE')count('refusedFull');
}
assert.deepEqual(diagnostic,JSON.parse(read(new URL('./30/result.json',import.meta.url))).routing);
console.log('Routing counts match private evidence.');
