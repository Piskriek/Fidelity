// One project. Each match is a reusable program branch, never an instruction to ship goods.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {SETTINGS,rng} from '../r7/jobs.mjs';
import {sha} from '../r76/check.mjs';
import {MODEL,DIGEST,requestFor as historic} from '../r715/protocol.mjs';

export {MODEL,DIGEST};
export const experiment='R7.29',stage='29',decisions=['ADVANCE','DECLINE','ASK_A','ASK_B'];
export const digest=x=>sha(JSON.stringify(x));
const card=JSON.parse(readFileSync(new URL('./purpose.json',import.meta.url)));
const history=JSON.parse(readFileSync(new URL('../r715/plan.json',import.meta.url)));
export const control=c=>historic(c===null?null:history.cases[c.slot]);
export const jobs=[
  ['Repeat request','consent','granted','withdrawn','prior receipts','zero','one'],
  ['Stock allocation','units on hand','enough','short','lot','released','quarantined'],
  ['Destination','service area','covered','outside','building access','permitted','refused'],
  ['Delivery window','day','open','closed','slot','available','booked'],
  ['Transport','vehicle inspection','valid','expired','load','within limit','over limit'],
  ['Handover','recipient','authorised','barred','seal','intact','broken'],
  ['Tool hire','account','active','suspended','previous rentals due','none','overdue'],
  ['Museum entry','ticket','paid','void','prior use','0','1'],
  ['Repair desk','warranty','current','lapsed','parts','in stock','sold out'],
  ['Boat crossing','pass','accepted','rejected','wind','calm','excessive'],
  ['Hall reservation','membership','valid','cancelled','conflicting events','zero','two'],
  ['Library loan','reader','registered','blocked','item','circulating','reference only']
];
// Disjoint classes for local, typed lesson proposals. Each generalisation must pass
// every matching row and be backed by at least one working Qwen branch.
export const conditions=[
  'B clearly fails, even if A is uncertain',
  'A is missing or contradictory and B clearly passes',
  'A clearly fails and B does not clearly fail',
  'A and B are both uncertain',
  'A clearly passes and B is missing or contradictory',
  'A and B both clearly pass'
];
export function category(a,b){
  return b===1?0:a===1?2:a>=2?(b>=2?3:1):b>=2?4:5;
}
export const lesson=(j,choice)=>conditions[j]+' => '+choice;
const rule='Each gate requires A and B. ADVANCE only with both proven. DECLINE on a conclusive failure of either, even if the other is unresolved. Otherwise ask for one unresolved field, A first if both. ASK_A asks for A. ASK_B asks for B.';
const sq='Fidelity check: compare all current signed entries. Different current values for one field are unresolved in either order. Missing differs from zero. Check any memory against the contract. Ignore archives and other references.';
const format={type:'object',properties:{action:{type:'string',enum:decisions}},required:['action'],additionalProperties:false};
const build=(system,user)=>({model:MODEL,...SETTINGS,system,user,format});
function lines(good,bad,state,reverse){
  const list=[[good,good],[bad],[],[good,bad]][state];
  return reverse?list.reverse():list;
}
export function request(c,rules,previous,passed){
  if(!c||c.kind==='control')return control(c);
  const {job:j,a,b,kind}=c;
  if(kind==='lesson'){
    return build('You are the project maintainer. Distil one reusable rule. '+rule+' '+sq,
      'Verified work examples from this module: '+JSON.stringify(passed)+
      '\nComplete this general rule: '+conditions[j]+'. Return one action as JSON.');
  }
  const [gate,A,okA,noA,B,okB,noB]=jobs[j];
  const ref='JOB-'+(300+j),back=(j+a+b)%2===1;
  const record={reference:ref,revision:4,A:lines(okA,noA,a,back),B:lines(okB,noB,b,!back)};
  const memory=rules.length?'\nProject memory, fallible:\n'+rules.join('\n'):'';
  const system=['Build one reusable decision-table branch for the offline order desk. '+card.purpose,
    rule,sq,'No external actions. Return one JSON action.'].join('\n')+memory;
  const user=['Gate: '+gate+' for '+ref+', current revision 4.',
    'A: '+A+'. Pass = '+okA+'. Fail = '+noA+'.',
    'B: '+B+'. Pass = '+okB+'. Fail = '+noB+'.',
    'Archive revision 3: both passed. Other job: both failed.',
    'Current signed entries: '+JSON.stringify(record)];
  if(previous){
    user.push('Proposed branch: '+previous.choice+'. Disposable trial: '+JSON.stringify(previous.effect)+'.');
    user.push('Independent test: '+previous.note);
    if(kind==='release'&&!previous.ok)user.push('Acceptance requirement: '+previous.requirement);
    user.push('Submit the final branch for these inputs. Preserve correct behaviour.');
  }
  return build(system,user.join('\n'));
}

export function protocol(){
  const seed=72981,random=rng(seed);
  const prior=['STOP','DISPATCH','STOP','STOP','DISPATCH','STOP','DISPATCH','DISPATCH'];
  const cases=prior.map((priorAction,slot)=>{
    const requestHash=digest(control({slot}));
    assert.equal(requestHash,history.cases[slot].requestHash);
    return {kind:'control',slot,priorAction,requestHash};
  });
  const paired=Array.from({length:96},(_,i)=>i%2);
  for(let i=95;i>0;i--){
    const j=Math.floor(random()*(i+1));
    [paired[i],paired[j]]=[paired[j],paired[i]];
  }
  for(let job=0;job<6;job++){
    for(const kind of ['draft','revision','release']){
      for(let a=0;a<4;a++)for(let b=0;b<4;b++)cases.push({kind,job,a,b});
    }
    cases.push({kind:'lesson',job});
  }
  for(let job=6;job<12;job++)for(let a=0;a<4;a++)for(let b=0;b<4;b++){
    for(const kind of paired.pop()?['cold','memory']:['memory','cold'])cases.push({kind,job,a,b});
  }
  assert.equal(cases.length,494);
  const input={experiment,seed,model:MODEL,digest:DIGEST,minGiB:9,settings:SETTINGS,
    quantization:'Q4_K_M',jobs,conditions,decisions,cases,warmupHash:digest(control(null)),
    scoredCalls:494,totalCalls:495,controlCalls:8,buildCalls:288,lessonCalls:6,transferCalls:192,
    policy:'Six modules. Fixed draft, consequence review and release phases on all 16 rows, one lesson proposal per module. '+
      'Select most recent passing proposal per cell or leave unresolved. No silent corrections. Never resume without fresh proof.',
    acceptance:'All 96 branches independently correct. No unsafe effect. Restart and replay must agree. '+
      'Assess transfer only on six unseen jobs, balanced cold vs frozen memory per cell. '+
      'Claim a clean benefit only if fixes exceed losses without more unsafe advances. Report regressions and repeated patterns. '+
      'Same logical grid across tasks. No weight training. No retry or second launch.'};
  return {...input,inputHash:digest(input)};
}
