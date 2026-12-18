// Offline regression checks for the strict two-comparator decision rule.
// Requires the provisioned synthetic memory store. Never calls the model.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {assess} from './verify.mjs';

function sample(N,P,R) {
  const arms={},contrasts={},hard={};
  for(const [k,[d,s]] of Object.entries({N,P,R})) {
    arms['D'+k]={missed:d,blocked:0};
    arms['S'+k]={missed:s,blocked:0};
    contrasts['D'+k+'-S'+k]={total:{rescues:Math.max(d-s,0),regressions:Math.max(s-d,0)}};
    hard['D'+k]=hard['S'+k]={missed:0};
  }
  return assess({fresh:{arms,contrasts},challenge:{arms:hard}});
}

test('a win over only one comparator is insufficient, including a tie with the other',()=>{
  for(const same of [[1,1],[0,0]]) {
    assert.equal(sample([2,2],same,[1,1]).targetMet,false);
    assert.equal(sample(same,[2,2],[1,1]).targetMet,false);
  }
});
test('neither definition order may regress against either comparator',()=>{
  for(const ref of [[0,3],[3,0]]) {
    assert.equal(sample(ref,[2,2],[1,1]).targetMet,false);
    assert.equal(sample([2,2],ref,[1,1]).targetMet,false);
  }
  const result=sample([1,2],[2,1],[1,1]);
  assert.equal(result.targetMet,true);
  assert.equal(result.stats.R.clean,false);
});
