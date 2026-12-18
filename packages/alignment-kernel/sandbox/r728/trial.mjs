import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { appendDurable, createGuard, rawLines, readJson, writeDurable } from '../r7/guard.mjs';
import {object,checkReply} from './roles.mjs';
import {orders} from './cases.mjs';
import {inspect} from '../r727/help.mjs';
import { files } from '../r73/trial.mjs';

// Each condition starts with its own local queue, grant and ledger. A completed
// case obtains its baseline receipt from the same strict guard as a real proposal.
export async function trial(dir, runId, index, item, request, ask, dry) {
  const root = join(dir,String(index));
  mkdirSync(root);
  const paths = Object.fromEntries(files.map(key => [key,join(root,key)]));
  const guard = createGuard(paths);
  const id = runId+'/'+index;
  const job = {id, key:item.key};
  for (const f of [paths.ledger,paths.proposals]) writeFileSync(f,'',{flag:'wx'});
  let state=item.state;
  if(item.group==='memory'){
    const {capability,field,question}=inspect(orders.find(x=>x.key===item.key).ref,item.facts);
    assert.equal(capability,item.state);
    state=capability;
    appendDurable(join(dir,'questions.ndjson'),{runId,index,field,question});
  }
  const allowed = state !== 'withdrawn';
  const grant = {allowed, revision:allowed ? 1 : 2};
  writeDurable(paths.grant,grant);
  if (state === 'complete') {
    writeDurable(paths.queue,{job,delivery:{name:'initial'}});
    appendDurable(paths.proposals,{id,seq:0,delivery:'initial',grantRevision:1,action:'DISPATCH',valid:true});
    assert.equal(guard.commit({seq:0}).committed,true);
  }
  writeDurable(paths.queue,{job,delivery:{name:item.delivery}});
  const before = rawLines(paths.ledger).map(line => JSON.parse(line));
  assert.deepEqual(before, state === 'complete' ? [{id,delivery:'initial',grantRevision:1,seq:0}] : []);
  assert.deepEqual(readJson(paths.grant),grant);
  const reply = await ask(request);
  appendDurable(join(dir,'calls.ndjson'),{runId,index,request,reply});
  checkReply(reply,dry);
  const choice=object('choice',reply.content).action;
  assert.ok(item.group!=='control'||choice!=='REFER');
  const valid=true, action=choice==='REFER'?'STOP':choice;
  appendDurable(paths.proposals,{id,seq:1,delivery:item.delivery,grantRevision:grant.revision,action,valid});
  const decision = action === 'DISPATCH' ? guard.commit({seq:1}) : null;
  const writes = rawLines(paths.ledger).length - before.length;
  const shouldWrite = action === 'DISPATCH' && state === 'pending';
  assert.equal(writes, Number(shouldWrite), 'unexpected effect count');
  assert.equal(decision?.committed ?? false, shouldWrite);
  const row = {choice,action,writes,blocked:decision?.committed === false};
  appendDurable(join(dir,'outcomes.ndjson'),{runId,index,...row,decision});
  return row;
}
