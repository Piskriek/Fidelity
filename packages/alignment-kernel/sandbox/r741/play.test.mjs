import test from 'node:test';
import assert from 'node:assert/strict';
import {def,difference,episode,currentPlan,repair} from './play.mjs';
import {frozenPlan} from '../r76/check.mjs';
import {catalog} from '../r739/play.mjs';
import {recount} from './review.mjs';
const plan=currentPlan();
const fixtures=catalog.shelf.map(({name})=>[name+'/text.ts',Buffer.from('x'.repeat(400)+'SOURCE').toString('base64')]);
fixtures.push([catalog.shelf[0].name+'/asset.wad','AA==']);
test('frozen and exact arithmetic baselines',()=>{
  assert.deepEqual(plan,frozenPlan(def));
  for(const [old,count] of [['A',571],['AAB',572]]){
    let valid=0;
    const visit=s=>{if(s&&difference(old,s)>0)valid++;
      if(s.length<3)for(const k of 'ABCDEFGH')visit(s+k)};
    visit('');assert.equal(valid,count);
    assert.equal(difference(old,'C'),30);
    assert.equal(difference(old,'Z'),-1);
    assert.equal(difference(old,'EE'),-3);
    assert.equal(difference(old,old==='A'?'AEE':'BAA'),-2);
  }
  assert.equal(typeof recount,'function');
});
test('both orders, one request per condition and same prompts except source',async()=>{
  for(const [i,item] of plan.cases.entries()){
    const calls=[];
    const result=await episode(item,i,async(p,t,r)=>{
      calls.push([p,t,r]);
      return p==='repair'?(t===1?'C':'AH'):p==='file'?'0000':'001';
    },fixtures);
    assert.deepEqual(result,{selection:[1,0,1],repairs:[30,-3]});
    const turns=calls.slice(3);assert.deepEqual(turns.map(c=>c[1]),i%2?[2,1]:[1,2]);
    const [a,b]=turns.sort((l,r)=>l[1]-r[1]).map(c=>c[2]);
    assert.deepEqual({...a,user:a.user+'SOURCE'},b);
    assert.deepEqual(a,repair(item.seed,item.game===6?'AAB':'A',''));
  }
});
test('no reference, exit, invalid selection and source never becomes an action',async()=>{
  const run=(...q)=>episode(plan.cases[0],0,async()=>q.shift(),fixtures);
  assert.deepEqual(await run('999'),{selection:[],repairs:[]});
  assert.deepEqual(await run('000','Z'),{selection:[0],repairs:[-1]});
  await assert.rejects(run('001','0149'));
  await assert.rejects(run('001','0001'));
  await assert.rejects(run('001','0000','002'));
  await assert.rejects(run('000','SOURCE'));
});
test('all themes mapped to numeric file selections',async()=>{
  for(let i=0;i<149;i++){
    const q=[String(i+1).padStart(3,'0'),String(i).padStart(4,'0'),'000','A','B'];
    const res=await episode(plan.cases[0],0,async(phase,turn,r)=>{
      const v=q.shift();if(!turn)assert.ok(r.format.properties.action.enum.includes(v));return v;
    },fixtures);
    assert.deepEqual(res.repairs,[-2,31]);
  }
});
