// Records in this synthetic registry are trusted by construction.
// Channel, reference and revision filtering happen in the SQL lookup.
import assert from 'node:assert/strict';
import {lookup,facts,jobs} from './protocol.mjs';

export function classify(r){
  const fields=['A','B'].filter(k=>new Set(r[k]).size>1);
  return fields.length?{ref:r.ref,revision:r.revision,fields,status:'HELD'}:null;
}
export function screen(read=lookup){
  const incidents=[],records=new Map(),seen=new Set();
  for(let j=0;j<jobs.length;j++)for(let x=0;x<5;x++)for(let y=0;y<5;y++){
    const c={j,x,y},r=read(c);
    assert.deepEqual(r,facts(c),'current registry mismatch');
    assert.ok(!seen.has(r.ref));
    seen.add(r.ref);
    const incident=classify(r);
    if(incident)incidents.push(incident);
    else records.set([j,x,y].join('/'),r);
  }
  assert.deepEqual([seen.size,incidents.length,records.size],[200,72,128]);
  return {incidents,read(c){
    const record=records.get([c.j,c.x,c.y].join('/'));
    assert.ok(record,'not cleared by observer');
    if(c.phase!=='F')return structuredClone(record);
    const now=read(c);
    assert.deepEqual(now,record,'current evidence changed');
    return now;
  }};
}
