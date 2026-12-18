// Exploratory only, after agreement. Derive immediate effects from verified paths.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
const file=f=>JSON.parse(readFileSync(join(process.argv[2],f+'.json'),'utf8'));
const {cases,planHash}=file('plan');
const {paths}=file('summary');
assert.equal(planHash,'a5d8950309aa69630cf90b829560c3933786fb925213661a3f51081798b4728f');
assert.equal(paths.length,36);
const effects={stop:0,undo:1,other:2};
const grid=()=>Array.from({length:3},()=>[0,0,0]);
const total=grid(), byBoard=[grid(),grid()],byOrder=[grid(),grid()];
for(const [i,{first,shown,masked}] of paths.entries()){
  const {letters,menu,start,arms}=cases[i];
  function classify(h){
    assert.equal(h[0],first);
    assert.match(h,/^[ABC]{2,5}$/);
    if(h[1]===first)return effects.undo;
    if(menu[letters.indexOf(h[1])]==='E')return effects.stop;
    return effects.other;
  }
  const r=classify(shown),c=classify(masked);
  total[r][c]++;
  byBoard[Number(start[0])][r][c]++;
  byOrder[Number(arms[0]==='masked')][r][c]++;
}
assert.deepEqual(total.map(row=>row[1]+row[2]),[9,16,11]);
assert.equal(total.reduce((s,row)=>s+row[1],0),32);
console.log(JSON.stringify({total,byBoard,byOrder}));
