import test from 'node:test';
import assert from 'node:assert/strict';
import {witnessed, recall} from './recognition.mjs';

const today = {world:'a'.repeat(32),player:'b'.repeat(32),resident:42,day:1};
const tomorrow = {...today,day:2};
const visit = {resident:42, current:true, metres:2};
const empty = {ren:{id:'person.16'},log:[]};
const shot = {owner:today.player,world:today.world,resident:42,day:1,ready:true,reached:1,seen:'holed',metres:6};
const log = (...log)=>({...empty,log});
const note = witnessed(today,empty,shot);

test('distance comes from the witnessed event, not a default greeting',()=>{
  for (const metres of [4,6]) {
    const e=witnessed(today,empty,{...shot,metres});
    assert.ok(e.note.length<=120);
    const stored=JSON.parse(JSON.stringify(log(e)));
    assert.deepEqual(recall(tomorrow,stored,visit),{day:1,metres});
    assert.equal(witnessed(today,stored,shot),null);
  }
});
test('missing or wrong witness evidence is rejected',()=>{
  for(const bad of [{owner:'other'},{resident:0},{world:'other'},{day:2},{ready:false},{reached:0},
    {reached:2},{seen:'none'},{metres:3},{metres:'6'}]) {
    assert.equal(witnessed(today,empty,{...shot,...bad}),null);
  }
});
test('a display name is neither required nor sufficient',()=>{
  assert.deepEqual(recall({...tomorrow,name:'Renamed'},log(note),visit),{day:1,metres:6});
  for(const bad of [{world:'c'.repeat(32)},{player:'d'.repeat(32)},{resident:43},{day:1},{day:3},
    {resident:NaN},{day:1.5},{world:null},{player:'bad/key'}]){
    assert.equal(recall({...tomorrow,name:'Same',...bad},log(note),visit),null);
  }
});
test('wrong, absent, stale or distant encounter stays silent',()=>{
  for(const bad of [{resident:43},{current:false},{metres:-1},{metres:Infinity},{metres:3.01},{metres:NaN}]){
    assert.equal(recall(tomorrow,log(note),{...visit,...bad}),null);
  }
  assert.equal(recall(tomorrow,log(note),undefined),null);
  assert.equal(recall(tomorrow,log(note),{...visit,metres:3}).metres,6);
});
test('reject wrong cartridge, folded, ambiguous and malformed memories',()=>{
  for(const bad of [null,empty,{...log(note),ren:{id:'person.17'}},log(note,note),
    log({...note,kind:'summary'}),log({...note,kind:'did'}),log({...note,note:note.note+'0'}),
    log(null),{...empty,log:'string'}]) {
    assert.equal(recall(tomorrow,bad,visit),null);
  }
});
