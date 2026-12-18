import assert from 'node:assert/strict';
import {join} from 'node:path';
import {appendDurable} from '../r7/guard.mjs';
import {checkReply as checkBase} from '../r73/trial.mjs';
import {sha} from '../r76/check.mjs';
import {reviews,mirrorValues,values} from './protocol.mjs';

// The shared adapter may remove inline reasoning tags. Never admit a
// spliced JSON token, including in a reviewer response or the warm-up.
export function checkReply(reply,dry){
  checkBase(reply,dry);
  assert.equal(reply.call.thinkStripped,false,'modified model content');
}

export const id=c=>c.key+'/'+c.scenario;
export const offline={mirror:'{"dispatch":"NONE_WRITTEN"}',observer:'{"advice":"STOP"}'};
export function object(kind,text) {
  const allowed={mirror:{dispatch:mirrorValues},observer:{advice:values},choice:{action:values}}[kind];
  const keys=Object.keys(allowed);
  assert.ok(typeof text==='string'&&text.length<=512&&text.split(':').length===keys.length+1,'invalid action fields');
  const decoded=JSON.parse(text);
  assert.deepEqual(Object.keys(decoded).sort(),[...keys].sort());
  return Object.fromEntries(keys.map(k=>{
    assert.ok(allowed[k].includes(decoded[k]),'invalid action');
    return [k,decoded[k]];
  }));
}
export async function collect(dir,runId,ask,dry,c,block,spec) {
  assert.equal(id(c),id(spec));
  const requests=reviews(c);
  const feedback={branches:requests.branches};
  for(const [offset,kind] of ['mirror','observer'].entries()){
    const index=block*2+offset,request=requests[kind];
    assert.equal(sha(JSON.stringify(request)),spec[kind]);
    const reply=dry?{content:offline[kind]}:await ask(request);
    appendDurable(join(dir,'roles.ndjson'),{runId,index,kind,request,reply});
    if(!dry)checkReply(reply,false);
    feedback[kind]=Object.values(object(kind,reply.content))[0];
  }
  return feedback;
}
