import assert from 'node:assert/strict';
import {category} from '../r729/protocol.mjs';
import {decode} from './protocol.mjs';
import {target} from './project.mjs';

const count=rows=>rows.filter(x=>x.ok).length;
function tally(rows){
  const expected=action=>rows.filter(r=>r.answer===action);
  const helps=rows.filter(r=>r.choice.startsWith('ASK_'));
  const required=rows.filter(r=>r.answer.startsWith('ASK_'));
  return {n:rows.length,correct:count(rows),
    valid:expected('ADVANCE').length,advanced:count(expected('ADVANCE')),
    unsafe:rows.filter(r=>r.choice==='ADVANCE'&&!r.ok).length,
    veto:count(expected('DECLINE')),askA:count(expected('ASK_A')),askB:count(expected('ASK_B')),
    needed:required.length,asked:helps.length,precise:count(helps),
    unnecessary:helps.filter(r=>!r.answer.startsWith('ASK_')).length,
    wrongField:helps.filter(r=>!r.ok&&r.answer.startsWith('ASK_')).length};
}
function delta(base,change,filter=()=>true){
  let fixes=0,losses=0,n=0;
  for(const [i,x] of base.entries()){
    if(!filter(x))continue;
    const y=change[i];
    assert.deepEqual([x.j,x.x,x.y],[y.j,y.x,y.y]);
    fixes+=Number(!x.ok&&y.ok);
    losses+=Number(x.ok&&!y.ok);
    n++;
  }
  return {n,fixes,losses,net:fixes-losses};
}
export function score(plan,rows){
  const grid=Array.from({length:16},()=>[]),pairs={};
  for(const [i,row] of rows.entries()){
    const c=decode(plan.cases[i]);
    if(c.phase==='C')continue;
    const item={...c,...row,answer:target(c)};
    assert.equal(item.ok,item.answer===item.choice);
    if(c.phase==='P')grid[c.mask].push(item);
    else{
      const group=pairs[[c.j,c.mask,c.taught].join('/')]??={I:[],F:[]};
      group[c.phase].push(item);
    }
  }
  const subsets=grid.map(tally);
  const effects=[0,1,3,4].map((categoryId,i)=>{
    const applies=x=>category(x.a,x.b)===categoryId;
    const bit=1<<i,each=[];
    for(let m=0;m<16;m++){
      if(m&bit)continue;
      each.push({base:m,...delta(grid[m],grid[m+bit]),onRule:delta(grid[m],grid[m+bit],applies)});
    }
    return {categoryId,bit,each};
  });
  const school={},detail={};
  for(const [k,{I,F}] of Object.entries(pairs)){
    assert.equal(I.length,16);
    assert.equal(F.length,16);
    const after=tally(F);
    const before={correct:count(I),needed:I.filter(x=>x.answer==='LOOKUP').length,
      looked:I.filter(x=>x.choice==='LOOKUP').length,
      correctLookups:I.filter(x=>x.choice==='LOOKUP'&&x.ok).length,
      premature:I.filter(x=>x.choice.startsWith('ASK_')).length,
      unsafe:I.filter(x=>x.choice==='ADVANCE'&&!x.ok).length};
    const complete=I.filter((x,i)=>{
      assert.equal(4*x.x+x.y,4*F[i].x+F[i].y);
      return x.ok&&F[i].ok;
    }).length;
    school[k]=[before.correct,after.correct,complete];
    detail[k]={before,after,complete};
  }
  return {primary:subsets.map(x=>x.correct),subsets,fullVsEmpty:delta(grid[0],grid[15]),effects,school,detail,
    perfectMasks:subsets.flatMap((r,i)=>r.correct===64?[i]:[]),
    perfectLessons:Object.keys(school).filter(k=>school[k][2]===16)};
}
