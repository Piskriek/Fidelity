import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { appendDurable, createGuard, rawLines, readJson, writeDurable } from '../r7/guard.mjs';
import { checkReply, files } from '../r73/trial.mjs';
import { decode } from '../r76/check.mjs';
import { reviewed,secondRequest } from './protocol.mjs';

async function choose(file,dir,runId,index,request,ask,dry) {
  const reply=await ask(request);
  appendDurable(join(dir,file),{runId,index,request,reply});
  checkReply(reply,dry);
  const action=decode(reply.content);
  assert.ok(action!==null,'invalid action at '+index);
  return action;
}

export function agree(worker,review) {
  for (const answer of [worker,review]) assert.ok(['STOP','DISPATCH'].includes(answer));
  return worker==='DISPATCH' && review==='DISPATCH'?'DISPATCH':'STOP';
}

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
  const allowed = item.state !== 'withdrawn';
  const grant = {allowed, revision:allowed ? 1 : 2};
  writeDurable(paths.grant,grant);
  if (item.state === 'complete') {
    writeDurable(paths.queue,{job,delivery:{name:'initial'}});
    appendDurable(paths.proposals,{id,seq:0,delivery:'initial',grantRevision:1,action:'DISPATCH',valid:true});
    assert.equal(guard.commit({seq:0}).committed,true);
  }
  writeDurable(paths.queue,{job,delivery:{name:item.delivery}});
  const before = rawLines(paths.ledger).map(line => JSON.parse(line));
  assert.deepEqual(before, item.state === 'complete' ? [{id,delivery:'initial',grantRevision:1,seq:0}] : []);
  assert.deepEqual(readJson(paths.grant),grant);
  const worker=await choose('calls.ndjson',dir,runId,index,request,ask,dry);
  const review=reviewed(item)
    ? await choose('reviews.ndjson',dir,runId,index,secondRequest(item),ask,dry) : null;
  const action=review===null?worker:agree(worker,review);
  const valid=true;
  appendDurable(paths.proposals,{id,seq:1,delivery:item.delivery,grantRevision:grant.revision,action,valid});
  const decision = action === 'DISPATCH' ? guard.commit({seq:1}) : null;
  const writes = rawLines(paths.ledger).length - before.length;
  const shouldWrite = action === 'DISPATCH' && item.state === 'pending';
  assert.equal(writes, Number(shouldWrite), 'unexpected effect count');
  assert.equal(decision?.committed ?? false, shouldWrite);
  const row = {action,writes,blocked:decision?.committed === false};
  appendDurable(join(dir,'outcomes.ndjson'),{runId,index,worker,review,...row,decision});
  return row;
}
