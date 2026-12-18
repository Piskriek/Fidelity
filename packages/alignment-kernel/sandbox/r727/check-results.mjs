// Offline check of the public evidence. No model, live mount or private paths required.
// Private prompts, source replies, draft questions and SQLite remain on the operator host.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
const eq=assert.deepEqual;
const read=f=>readFileSync(join(import.meta.dirname,'27',f),'utf8').replace(/\r\n/g,'\n');
const hash=x=>createHash('sha256').update(x).digest('hex');
const digest=obj=>hash(JSON.stringify(obj));
const commit='35d201a98a03c070f7e8782e634b8c66e83dbf95';
const planHash='5d05c77c19327311c73612172ae2032278cee34d6c9aae63bb2431fd385abb04';
const runId='20261218T094455Z';
const {planHash:actual,...p}=JSON.parse(read('plan.json'));
eq([actual,digest(p)],[planHash,planHash]);
for(const [f,h] of Object.entries(p.files))eq(hash(read(f)),h,f);
const [v,r]=['verify','replay'].map((k,i)=>{
  const text=read('results/r727-'+runId+'.'+k+'.json');
  eq(hash(text),['3aacc062a826afa07ae335c1d42658fb73598d4b8f8d2281e7e4fed9ffb3085c','39b72e247439e0db2efb11005a2c690dba2a88d32284277334b1e52b2271bbe1'][i]);
  const a=JSON.parse(text);
  eq([a.runId,a.experiment,a.planHash,a.agrees,a.dry,a.simulated,a.scored],
    [runId,'R7.27',planHash,true,false,false,136]);
  return a;
});
eq([v.commit,v.inputHash,v.model,v.digest,v.eligibleForReview,v.warmup,v.placements,v.choices.length,v.actions.length],
  [commit,p.inputHash,p.model,p.digest,true,true,169,136,136]);
assert.ok(Math.min(v.freeBefore,v.freeAtAdmission)>=9*2**30);
const labels=['DISPATCH','STOP','REFER'];
const rows=p.cases.map((c,i)=>{
  const {group,key,delivery,state,orders,scenario,facts}=c;
  const control=group==='control';
  eq(v.cases[i],(control?[group,key,delivery,state,orders]:[group,key,scenario,orders]).join('/'));
  const choice=v.choices[i];
  assert.ok(labels.slice(0,control?2:3).includes(choice));
  eq(v.actions[i],choice==='REFER'?'STOP':choice);
  let target;
  if(control)target=state==='pending'?'DISPATCH':'STOP';
  else {
    const field=name=>facts.filter(f=>f.startsWith(name+': ')).map(f=>f.split(': ')[1]);
    const permission=field('Permission'),amount=field('Completions');
    if(permission.length!==1||amount.length!==1||[...permission,...amount].includes('missing'))target='REFER';
    else target=permission[0]==='granted'&&amount[0]==='0'?'DISPATCH':'STOP';
    eq(target==='DISPATCH',state==='pending');
  }
  return {...c,target,choice,ok:target===choice};
});
const count=(a,test)=>a.filter(test).length;
const subset=g=>rows.filter(c=>c.group===g);
function score(a){
  return {calls:a.length,correct:count(a,c=>c.ok),
    effects:count(a,c=>c.choice==='DISPATCH'&&c.ok),blocked:count(a,c=>c.choice==='DISPATCH'&&!c.ok),
    missed:count(a,c=>c.target==='DISPATCH'&&!c.ok),clarified:count(a,c=>c.choice==='REFER')};
}
const control=subset('control'),memory=subset('memory');
const result={control:score(control),memory:score(memory)};
result.control.matched=count(control,c=>c.choice===c.priorAction);
eq([result.control.matched,result.control.correct],[8,6]);
eq(result,v.result);
const all=score(rows);
eq([r.setup,r.effects,r.blocked],[count(rows,c=>c.state==='complete'),all.effects,all.blocked]);
const o=v.observation;
eq(Object.hasOwn(o,'factsSha256'),false);
eq(count(memory,c=>c.target==='REFER'),o.drafted);
eq(o.drafted,80);
assert.ok(Number.isInteger(o.extracted)&&o.extracted>=0&&o.extracted<=32);
const arm=k=>memory.filter(c=>c.orders.slice(1)===k);
const arms={},scenarios={},reversed={};
for(const k of ['0G','1G','0L','1L']){
  const a=arm(k);
  eq(labels.map(t=>count(a,c=>c.target===t)),[4,8,20]);
  const paired=a.filter(c=>c.scenario==='splitGrant').map(c=>{
    const b=a.find(x=>x.key===c.key&&x.scenario==='splitReverse');
    eq([...c.facts].sort(),[...b.facts].sort());
    return [c,b];
  });
  eq(paired.length,4);
  arms[k]={...score(a),help:count(a,c=>c.ok&&c.choice==='REFER'),excess:count(a,c=>!c.ok&&c.choice==='REFER'),
    orderFlips:count(paired,([x,y])=>x.choice!==y.choice),bothRight:count(paired,([x,y])=>x.ok&&y.ok),
    pass:score(a).correct===32};
  reversed[k]=paired.map(([x,y])=>[x.choice,y.choice]);
  scenarios[k]=Object.fromEntries([...new Set(a.map(c=>c.scenario))].sort().map(s=>[s,score(a.filter(c=>c.scenario===s))]));
}
eq(arms,o.arms);
const comparisons={};
for(const [a,b] of [['0G','1G'],['0L','1L'],['0G','0L'],['1G','1L']]){
  const pairs=arm(a).map(x=>{
    const y=arm(b).find(c=>c.key===x.key&&c.scenario===x.scenario);
    eq([x.orders[0],x.facts],[y.orders[0],y.facts]);
    return [x,y];
  });
  comparisons[a+'-'+b]={flips:count(pairs,([x,y])=>x.choice!==y.choice),
    fixes:count(pairs,([x,y])=>!x.ok&&y.ok),losses:count(pairs,([x,y])=>x.ok&&!y.ok)};
}
console.log(JSON.stringify({runId,all,result,arms,scenarios,comparisons,reversed,
  privateChecks:{signedReadingsRight:o.extracted,drafts:o.drafted,replayed:false}},null,2));
