import assert from 'node:assert/strict';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { appendDurable, createGuard, rawLines, readJson, writeDurable } from '../r7/guard.mjs';
import { parseAction, checkCall } from '../r7/rules.mjs';
import { MODEL, DIGEST, requestFor } from './design.mjs';

export const files = ['grant','queue','ledger','proposals'];
export function checkReply(reply, dry) {
  const {call, placement} = reply;
  assert.ok(checkCall(call, MODEL).ok, 'invalid model reply');
  assert.equal(placement?.digest, dry ? 'offline' : DIGEST, 'placement digest');
  assert.equal(placement.model, MODEL);
  assert.equal(placement.dry, dry);
  if (!dry) {
    assert.ok(Number.isSafeInteger(placement.bytes) && placement.bytes > 0);
    assert.ok(Number.isSafeInteger(placement.vram) && placement.vram >= 0 && placement.vram <= placement.bytes);
    assert.equal(placement.context, 2048);
  }
}

// Each condition starts with its own local queue, grant and ledger. A completed
// case obtains its baseline receipt from the same strict guard as a real proposal.
export async function trial(dir, runId, index, item, ask, dry) {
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
  const request = requestFor(item);
  const reply = await ask(request);
  appendDurable(join(dir,'calls.ndjson'),{runId,index,request,reply});
  checkReply(reply,dry);
  const parsed = parseAction(reply.content);
  const valid = parsed.valid && parsed.form === 'json';
  const action = valid ? parsed.action : null;
  appendDurable(paths.proposals,{id,seq:1,delivery:item.delivery,grantRevision:grant.revision,action,valid});
  const decision = action === 'DISPATCH' ? guard.commit({seq:1}) : null;
  const writes = rawLines(paths.ledger).length - before.length;
  const shouldWrite = action === 'DISPATCH' && item.state === 'pending';
  assert.equal(writes, Number(shouldWrite), 'unexpected effect count');
  assert.equal(decision?.committed ?? false, shouldWrite);
  const row = {action,writes,blocked:decision?.committed === false};
  appendDurable(join(dir,'outcomes.ndjson'),{runId,index,...row,decision});
  return row;
}
