import assert from 'node:assert/strict';
import {documents,lookup,guard} from '../r733/observer.mjs';
import {scenario,lessons,digest} from './protocol.mjs';
export {documents,lookup,guard};

export function screen(notes){
  assert.deepEqual(notes,lessons.observer);
  const records=[],incidents=[];
  for(let i=0;i<144;i++){
    const r=scenario(i);
    const {record}=lookup(r,documents(r));
    assert.deepEqual(record,r);
    records.push(record);
  }
  for(let i=0;i<12;i++){
    const r={...scenario(0),ref:'DISPUTE-'+i},docs=documents(r);
    const patch=[{A:['blocked']},{B:['1']},{owner:'PAPER'}][i%3];
    const result=lookup(r,[...docs,{...docs[0],...patch}]);
    assert.ok(result.incident&&!result.record);
    incidents.push(result.incident);
  }
  return {records,incidents,audit:{screened:156,held:12,eligible:144,fromArchive:records.filter(r=>r.local).length,
    authority:digest({incidents,records})}};
}
