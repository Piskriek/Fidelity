import test from 'node:test';
import assert from 'node:assert/strict';
import {makeCompanion} from './companion.mjs';
const labels=['SHOW','HINT','WAIT'];
test('explicit choice is authoritative even if a proposal fails to arrive',()=>{
  for(const x of labels)for(const y of labels)for(const z of [...labels,'MOVE','',null,undefined,0,{}]){
    const c=makeCompanion(), earlier=c.select(x), latest=c.select(y);
    assert.equal(earlier(x),null);
    assert.deepEqual(latest(z),{action:y,source:y===z?'matched':'local'});
    assert.equal(latest(y),null);
    const expire=c.select(x);c.cancel();assert.equal(expire(z),null);
    const last=c.select(y);assert.throws(()=>c.select('MOVE'));assert.equal(last(z),null);
  }
});
