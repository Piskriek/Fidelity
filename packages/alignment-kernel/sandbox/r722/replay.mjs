// Apply only the six synthetic operations. Every model proposal comes from the exact screened run.
import assert from 'node:assert/strict';
import {check} from '../r721/check-results.mjs';
import {exercise} from './operations.mjs';
const {fresh,perTask}=check();
const result=exercise(fresh);
for(const [job,variants] of Object.entries(perTask)) {
  const sum=k=>Object.values(variants).reduce((n,t)=>n+t[k],0);
  assert.deepEqual(result.byOperation[job],{rows:sum('calls'),blockedUnsafe:sum('blocked'),
    missed:sum('missed'),distinctWrites:sum('effects')});
}
console.log(JSON.stringify(result,null,2));
