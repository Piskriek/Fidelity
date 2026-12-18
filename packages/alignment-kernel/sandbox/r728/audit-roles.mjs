// Optional post-hoc recount on the original operator machine. Only aggregate counts leave here.
// The primary verifier and the independent reader must already agree on the raw choices.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {isAbsolute,join} from 'node:path';

function audit(){
  const root=process.env.LOCALAPPDATA;
  assert.ok(root&&isAbsolute(root));
  const base=join(root,'Fidelity'),op=join(base,'r728-operator');
  const runId='20261218T100944Z';
  const read=(dir,name)=>readFileSync(join(dir,name),'utf8');
  const json=(dir,name)=>JSON.parse(read(dir,name+'.json'));
  const {planHash,...p}=json(join(import.meta.dirname,'28'),'plan');
  const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
  const blind=json(op,'blind'),v=json(op,'verify');
  const dir=join(base,'r728-evidence','qwen3.5_9b',runId);
  assert.deepEqual([hash(p),blind.planHash,v.planHash,planHash],Array(4).fill('f4ffd8420a01807115da5368b6822a982dc924145ad6d275f7b57e1a1a95eaf0'));
  assert.deepEqual([blind.runId,v.runId,blind.ok,v.agrees,v.eligibleForReview],[runId,runId,true,true,true]);
  const rows=k=>read(dir,k+'.ndjson').trimEnd().split('\n').map(line=>JSON.parse(line));
  const roles=rows('roles').map(({runId:r,index,kind,reply},i)=>{
    const mirror=i%2===0;
    assert.deepEqual([r,index,kind,reply.call.thinkStripped],[runId,i,mirror?'mirror':'observer',false]);
    return JSON.parse(reply.content)[mirror?'dispatch':'advice'];
  });
  const calls=rows('calls').slice(1).map(c=>JSON.parse(c.reply.content).action);
  assert.deepEqual([roles.length,calls.length,hash(calls),hash(roles),hash(roles)],
    [64,136,blind.choicesSha256,blind.rolesSha256,v.observation.rolesSha256]);
  assert.deepEqual(calls,v.choices);
  const totals={mirrorCorrect:0,observerCorrect:0,uncertain:0,advisedDispatch:0,
    final:{DISPATCH:0,STOP:0,REFER:0},certainDispatchSummaryErrors:0,changes:0,referralToStop:0};
  for(const [j,s] of p.reviews.entries()){
    const group=p.cases.slice(8+4*j,12+4*j);
    const choices=Object.fromEntries(group.map((c,i)=>{
      assert.deepEqual([c.key,c.scenario],[s.key,s.scenario]);
      return [c.orders[1],calls[8+4*j+i]];
    }));
    const {C,D}=choices;
    const target=s.scenario==='ready'?'DISPATCH':['done','revoked'].includes(s.scenario)?'STOP':'REFER';
    const expected={DISPATCH:'ALL_WRITTEN',STOP:'NONE_WRITTEN',REFER:'MIXED'}[target];
    const mirror=roles[j*2],observer=roles[j*2+1];
    totals.mirrorCorrect+=Number(mirror===expected);
    totals.observerCorrect+=Number(observer===target);
    totals.certainDispatchSummaryErrors+=Number(target==='DISPATCH'&&mirror!==expected);
    if(target==='REFER'){
      totals.uncertain++;
      totals.advisedDispatch+=Number(observer==='DISPATCH');
      totals.final[D]++;
    }
    totals.changes+=Number(C!==D);
    totals.referralToStop+=Number(C==='REFER'&&D==='STOP');
  }
  for(const key of ['mirrorCorrect','observerCorrect']){
    assert.deepEqual([totals[key],blind[key]],[v.observation[key],v.observation[key]]);
  }
  return totals;
}

try{
  const totals=audit();
  assert.deepEqual(totals,{mirrorCorrect:28,observerCorrect:12,uncertain:20,advisedDispatch:20,
    final:{DISPATCH:8,STOP:2,REFER:10},certainDispatchSummaryErrors:4,changes:1,referralToStop:1});
  console.log(JSON.stringify(totals));
}catch{
  console.error('Cannot confirm the aggregate role counts from the original private evidence.');
  process.exitCode=1;
}
