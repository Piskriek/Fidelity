import test from 'node:test';
import assert from 'node:assert/strict';
import {check,query} from './library.mjs';
const rows=Array.from({length:149},(_,i)=>['p'+i+'/main.ts',Buffer.from('X'.repeat(1200)+'interface Test').toString('base64')]);
rows.push(['p0/file.wad','AA=='],['p0/model.md2','AA=='],['p0/file.png','AA==']);
test('agent lookups are indexed, literal and bounded',()=>{
  assert.equal(query(rows,['list']).packages.length,149);
  const files=query(rows,['files','p0']);
  assert.equal(files[1].type,'asset');
  assert.equal(query(rows,['find','p1','interface'])[0].page,1);
  assert.equal(query(rows,['find','p1','X']).length,10);
  assert.equal(query(rows,['read','1','1']).source,'interface Test');
  for(const args of [['read','149'],['read','150'],['read','151'],['find','p0',''],['read','0','2'],['read','../1'],['files','..'],['exec','p1']])
    assert.throws(()=>query(rows,args));
  assert.throws(()=>check(Array(1030).fill(['x','eA=='])));
});
