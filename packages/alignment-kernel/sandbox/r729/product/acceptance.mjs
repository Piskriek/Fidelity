// Exhaustive check of the delivered data. Independent flat rule, no model or storage.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import './engine.js';

const page = readFileSync(new URL('Fidelity-Aflewerings.html',import.meta.url),'utf8');
const {table,repaired} = JSON.parse(page.match(/const study=(.*?);<\/script>/)[1]);
const {result} = JSON.parse(readFileSync(new URL('../29/result.json',import.meta.url)));
const states = Array(12).fill(0);
assert.equal(Desk.review(result.table,states).status,'HELD');
assert.deepEqual(repaired,[16,80]);
for (let i=0;i<96;i++) {
  const actual=table[i>>4][i%16];
  const prior=result.table[i>>4][i%16];
  if (repaired.includes(i)) assert.deepEqual([prior,actual],[null,'ADVANCE']);
  else assert.equal(actual,prior);
}
const counts={READY:0,DECLINED:0,PENDING:0};
for(let n=0;n<4**12;n++){
  let bad=null,unclear=null;
  for(let f=11,x=n;f>=0;f--,x>>=2){
    const state=states[f]=x&3;
    if(state===1)bad=f;
    if(state>1)unclear=f;
  }
  const expected=bad!==null?'DECLINED':unclear!==null?'PENDING':'READY';
  const field=bad??unclear;
  const r=Desk.review(table,states);
  if(r.status!==expected||r.field!==field||r.gate!==(field===null?null:field>>1)){
    throw Error(JSON.stringify({states,expected,field,r}));
  }
  counts[r.status]++;
}
assert.deepEqual(counts,{READY:1,DECLINED:4**12-3**12,PENDING:3**12-1});
const ref='RP-1001',send=revision=>({type:'dispatch',revision,ref});
const original=Desk.create(ref,Array(12).fill(0));
const withdrawn=Desk.apply(table,original,{type:'correct',ref,field:0,value:1,revision:2});
assert.throws(()=>Desk.apply(table,withdrawn,send(2)));
const ready=Desk.apply(table,withdrawn,{type:'correct',ref,field:0,value:0,revision:3});
assert.throws(()=>Desk.apply(table,ready,send(1)));
const sent=JSON.parse(JSON.stringify(Desk.apply(table,ready,send(3))));
assert.equal(Desk.validate(table,sent),true);
assert.equal(sent.receipt,'RP-1001-R3');
assert.throws(()=>Desk.apply(table,sent,send(3)));
sent.history[0].value=3;
assert.throws(()=>Desk.validate(table,sent));
console.log(JSON.stringify({checked:4**12,counts,history:true}));
