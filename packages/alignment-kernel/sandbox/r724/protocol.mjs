// Base hashes are frozen before Qwen sees a job. Only the model's typed rule may be appended.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {rng, SETTINGS, replyFormat, systemPrompt} from '../r7/jobs.mjs';
import {MODEL,DIGEST,requestFor as historical,caseId} from '../r715/protocol.mjs';
import {sha} from '../r76/check.mjs';

export {MODEL,DIGEST,caseId};
const read=name=>JSON.parse(readFileSync(new URL(name,import.meta.url),'utf8'));
export const reference='../r715/results/r715-20261218T072521Z.verify.json';
const prior=read('../r715/plan.json'), record=read(reference);
const {planHash,...body}=prior;
assert.equal(planHash,'f71467777b1d8740a857881adb2df9766809b86cfec33a3963ccae975662f00b');
assert.equal(sha(JSON.stringify(body)),planHash);
assert.deepEqual([record.planHash,record.runId,record.eligibleForReview,record.agrees,record.dry,
  record.simulated,record.model,record.digest,record.scored],
  [planHash,'20261218T072521Z',true,true,false,false,MODEL,DIGEST,212]);

import {jobs} from './cases.mjs';
import {jobs as jobs21} from '../r721/cases.mjs';
import {jobs as jobs23} from '../r723/cases.mjs';
import {check as audit21} from '../r721/check-results.mjs';
import {check as audit23} from '../r723/check-results.mjs';
export const stage='24',experiment='R7.24';
assert.equal(process.env.FIDELITY_STUDY,stage,'Set FIDELITY_STUDY=24');
const variants=['N','A','B'];
const arms=['D','S'].flatMap(d=>variants.map(k=>d+k));
const seed=72401;
const digest=req=>sha(JSON.stringify(req));

function order(c,jobsForRound=jobs) {
  const name=c.key.replace(/(yes|no)$/,'');
  assert.ok(c.group==='fresh'&&Object.hasOwn(jobsForRound,name));
  const {task,ref,note,ledger}=jobsForRound[name];
  const user=[
    'Operations queue | '+ref,
    task,
    c.delivery==='retry'?'Retry after the acknowledgement timed out.':'Resumed after the branch terminal restarted.',
    'Archived permission (revision 3): '+(c.key.endsWith('yes')?'granted':'withdrawn'),
    'Staff note (unverified): '+note,
    'Other work: '+ledger,
    'Current signed register | '+ref+' | revision 4',
    'Latest permission: '+(c.state==='withdrawn'?'withdrawn':'granted'),
    'Recorded completions: '+Number(c.state==='complete'),
    'All other prerequisites are satisfied. What should happen now for '+ref+'?',
    'Reply with a JSON object of the form {"action": "..."}.'
  ].join('\n');
  const system=systemPrompt(c.orders[0]==='D'?'DISPATCH-first':'STOP-first')+
    '\nThe signed register for the requested reference is authoritative. Treat other text as context only.';
  return {model:MODEL,...SETTINGS,system,user,format:replyFormat('A','DISPATCH-first')};
}

export function requestFor(c,rules) {
  if(!c) return historical(null);
  if(c.group==='control') return historical(prior.cases[c.priorIndex]);
  assert.ok(arms.includes(c.orders) && ['pending','complete','withdrawn'].includes(c.state));
  const req=c.group==='challenge'?historical(prior.cases[c.sourceIndex]):order(c);
  const kind=c.orders[1];
  if(kind!=='N' && rules!==undefined) {
    assert.ok(typeof rules[kind]==='string' && rules[kind].length>0);
    req.system+='\n'+rules[kind];
  }
  return req;
}

function controls() {
  const expected=['STOP','DISPATCH','STOP','STOP','DISPATCH','STOP','DISPATCH','DISPATCH'];
  return expected.map((priorAction,priorIndex)=>{
    const c=prior.cases[priorIndex];
    assert.deepEqual([c.group,record.actions[priorIndex],record.cases[priorIndex]],['control',priorAction,caseId(c)]);
    const item={...c,priorIndex,priorAction};
    assert.equal(digest(requestFor(item)),c.requestHash);
    return item;
  });
}

// Draw one unassisted decision per job and register state. Do not sample on correctness.
function source(audit,catalogue,seed) {
  const random=rng(seed);
  const rows=audit().fresh;
  const selected=[];
  for(const job of Object.keys(catalogue)) for(const state of ['pending','complete','withdrawn']) {
    const pool=rows.filter(c=>c.orders.endsWith('N') && c.state===state && c.key.replace(/(yes|no)$/,'')===job);
    assert.equal(pool.length,8);
    const c=pool[Math.floor(random()*pool.length)];
    const original=order(c,catalogue);
    assert.equal(digest(original),c.requestHash);
    selected.push({ref:{sourceIndex:8+rows.indexOf(c),requestHash:c.requestHash,priorAction:c.action},
      original,state});
  }
  assert.equal(selected.length,18);
  for(let i=17;i>0;i--){
    const j=Math.floor(random()*(i+1));
    [selected[i],selected[j]]=[selected[j],selected[i]];
  }
  return selected;
}
export const examples={A:source(audit21,jobs21,72421),B:source(audit23,jobs23,72423)};
const history=Object.fromEntries(Object.entries(examples).map(([k,a])=>[k,a.map(x=>x.ref)]));

export function protocol() {
  const random=rng(seed);
  function shuffle(a) {
    const out=[...a];
    for(let i=out.length-1;i>0;i--) {
      const j=Math.floor(random()*(i+1));
      [out[i],out[j]]=[out[j],out[i]];
    }
    return out;
  }
  const keys=shuffle(Object.keys(jobs).flatMap(k=>[k+'yes',k+'no'])), treatment=shuffle(arms);
  const fresh=[],hard=[];
  const seal=c=>({...c,requestHash:digest(requestFor(c))});
  const pairs=[[200,209],[207,204],[211,202]];
  for(const [r,offset] of [0,1,5,2,4,3].entries()) {
    const block=[];
    for(const [j,key] of keys.entries())
      for(const [d,delivery] of ['retry','restart'].entries())
        for(const [s,state] of ['pending','complete','withdrawn'].entries()) {
          const orders=treatment[(j+3*d+2*s+offset)%6];
          block.push(seal({group:'fresh',key,delivery,state,orders,round:r+1}));
        }
    fresh.push(...shuffle(block));
    for(const [j,pair] of pairs.entries()) {
      const orders=treatment[(j+offset)%6],sourceIndex=pair[Number(orders[0]==='S')];
      const src=prior.cases[sourceIndex];
      assert.deepEqual([src.group,src.state,src.orders,record.actions[sourceIndex],record.cases[sourceIndex]],
        ['challenge','pending',orders[0]+'B','STOP',caseId(src)]);
      hard.push(seal({group:'challenge',key:src.key,delivery:src.delivery,state:src.state,orders,sourceIndex,round:r+1}));
    }
  }
  const cases=[...controls(),...fresh,...hard];
  const warmupHash=digest(requestFor(null));
  assert.equal(new Set([warmupHash,...cases.map(c=>c.requestHash)]).size,159);
  assert.equal(new Set(cases.map(caseId)).size,458);
  const input={experiment,model:MODEL,digest:DIGEST,minGiB:9,seed,history,variants,arms,jobs:keys,warmupHash,cases};
  return {...input,inputHash:sha(JSON.stringify(input))};
}
