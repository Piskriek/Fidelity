// A local decision aid for the two signed fields in this sandbox. No message is sent.
// Consume the complete current record for one reference. No model output enters this function.
import assert from 'node:assert/strict';
export function inspect(ref,facts) {
  assert.match(ref,/^[A-Z]{2}-[0-9]{4}$/);
  assert.ok(Array.isArray(facts));
  const values={Permission:new Set(),Completions:new Set()};
  for(const line of facts) {
    assert.equal(typeof line,'string');
    const match=/^(Permission|Completions): (.*)$/.exec(line);
    assert.ok(match,'invalid record');
    const [,key,v]=match;
    const options=key==='Permission'?['granted','withdrawn','missing']:['0','1','missing'];
    assert.ok(options.includes(v),'invalid value');
    values[key].add(v);
  }
  const status=s=>s.size>1?'conflict':!s.size||s.has('missing')?'missing':[...s][0];
  const p=status(values.Permission),n=status(values.Completions);
  const held={capability:'withdrawn',question:null,field:null};
  if(n==='1')return {...held,capability:'complete'};
  if(p==='withdrawn')return held;
  if(p==='granted'&&n==='0')return {...held,capability:'pending'};
  const permission=p!=='granted';
  const field=permission?'permission':'completion count';
  const gap=permission?p:n;
  const reason=gap==='conflict'?'The signed entries conflict.':'The signed value is missing.';
  return {...held,field,question:ref+' — '+reason+' What is the current signed '+field+' for this job?'};
}
