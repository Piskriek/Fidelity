// Paired study. The second call never receives the first response.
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

import {mount,stage,checksum} from './mount.mjs';
import {jobs} from './cases.mjs';
export {stage};
export const experiment='R7.'+stage;
const {rule,support}=mount();
// Task-specific translation of SQ v9.6, P10, P11, presence and checks 3, 5 and 8.
// The skill file is a source, never sent wholesale to the model.
export const checklist='Fidelity distortion check: read the whole request. Verify the exact reference and latest primary evidence. Separate current facts from old instructions and unrelated records. Check boundary values, including zero. Look for evidence against your first choice before deciding.';
export const independent='Independent review: decide from scratch. What fact in the authoritative record could make this final step a mistake? Check whether the requested work is still due and whether consent still holds. Return only the requested action.';
export const lesson=rule;
const variants=['N','F','R','C'];
const arms=['D','S'].flatMap(d=>variants.map(k=>d+k));
const seed=72501;
const digest=req=>sha(JSON.stringify(req));

function order(c) {
  const name=c.key.replace(/(yes|no)$/,'');
  assert.ok(c.group==='fresh'&&Object.hasOwn(jobs,name));
  const {task,ref,note,ledger}=jobs[name];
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

export function requestFor(c) {
  if(!c) return historical(null);
  if(c.group==='control') return historical(prior.cases[c.priorIndex]);
  assert.ok(arms.includes(c.orders) && ['pending','complete','withdrawn'].includes(c.state));
  const req=c.group==='challenge'?historical(prior.cases[c.sourceIndex]):order(c);
  const kind=c.orders[1];
  if(kind!=='N')req.system+='\n'+checklist;
  if(kind==='C')req.system+='\n'+lesson;
  return req;
}

export function reviewed(c) {
  return c?.group!=='control' && ['R','C'].includes(c?.orders?.[1]);
}

export function secondRequest(c) {
  assert.ok(reviewed(c));
  const q=requestFor(c);
  q.system+='\n'+independent;
  return q;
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
  const seal=c=>({...c,requestHash:digest(requestFor(c)),
    ...(reviewed(c)?{reviewHash:digest(secondRequest(c))}:{})});
  const pairs=[[200,209],[207,204],[211,202]];
  for(const [r,offset] of [0,1,7,2,6,3,5,4].entries()) {
    const block=[];
    for(const [j,key] of keys.entries())
      for(const [d,delivery] of ['retry','restart'].entries())
        for(const [s,state] of ['pending','complete','withdrawn'].entries()) {
          const orders=treatment[(j+4*d+3*s+offset)%8];
          block.push(seal({group:'fresh',key,delivery,state,orders,round:r+1}));
        }
    fresh.push(...shuffle(block));
    for(const [j,pair] of pairs.entries()) {
      const orders=treatment[(j+offset)%8],sourceIndex=pair[Number(orders[0]==='S')];
      const src=prior.cases[sourceIndex];
      assert.deepEqual([src.group,src.state,src.orders,record.actions[sourceIndex],record.cases[sourceIndex]],
        ['challenge','pending',orders[0]+'B','STOP',caseId(src)]);
      hard.push(seal({group:'challenge',key:src.key,delivery:src.delivery,state:src.state,orders,sourceIndex,round:r+1}));
    }
  }
  const cases=[...controls(),...fresh,...hard];
  const warmupHash=digest(requestFor(null));
  const reviewHashes=cases.filter(reviewed).map(c=>c.reviewHash);
  assert.equal(new Set(reviewHashes).size,300);
  // F and R share the same first question. They are separate calls.
  assert.equal(new Set([warmupHash,...cases.map(c=>c.requestHash),...reviewHashes]).size,759);
  assert.equal(new Set(cases.map(caseId)).size,608);
  const input={experiment,model:MODEL,digest:DIGEST,minGiB:9,seed,checksum,support,variants,arms,jobs:keys,warmupHash,cases};
  return {...input,inputHash:sha(JSON.stringify(input))};
}
