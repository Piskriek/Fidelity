import assert from 'node:assert/strict';
import {join} from 'node:path';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply} from '../r73/trial.mjs';
import {sha} from '../r76/check.mjs';
import {extraction,statuses,values} from './protocol.mjs';

export const id=c=>c.key+'/'+c.scenario;
export const offline='{"permission":"MISSING","completions":"MISSING"}';
export function object(kind,text) {
  const allowed=kind==='facts'?statuses:{action:values};
  const keys=Object.keys(allowed);
  assert.ok(typeof text==='string'&&text.length<=512&&text.split(':').length===keys.length+1,'invalid action fields');
  const decoded=JSON.parse(text);
  assert.deepEqual(Object.keys(decoded).sort(),[...keys].sort());
  return Object.fromEntries(keys.map(k=>{
    assert.ok(allowed[k].includes(decoded[k]),'invalid action');
    return [k,decoded[k]];
  }));
}
export async function collect(dir,runId,ask,dry,plan) {
  const answers=new Map();
  for(const [index,spec] of plan.extract.entries()) {
    const c=plan.cases.find(c=>id(c)===id(spec));
    const request=extraction(c.facts);
    assert.equal(sha(JSON.stringify(request)),spec.requestHash);
    const reply=dry?{content:offline}:await ask(request);
    appendDurable(join(dir,'facts.ndjson'),{runId,index,request,reply});
    if(!dry)checkReply(reply,false);
    answers.set(id(spec),object('facts',reply.content));
  }
  assert.equal(answers.size,32);
  return answers;
}
