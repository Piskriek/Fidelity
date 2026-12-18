// Additional offline comparison, outside the frozen live endpoints.
// Only classify from the four readings. No correctness signal or draft enters this function.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';

function combine({L,X,R,Y}){
  for(const x of [L,X,R,Y])assert.ok(['EMPTY','FAIL','PASS'].includes(x));
  if(L!==X||R!==Y)return 'RECHECK';
  if(L==='FAIL')return 'DECLINE_A';
  if(R==='FAIL')return 'DECLINE_B';
  if(L==='EMPTY')return 'ASK_A';
  if(R==='EMPTY')return 'ASK_B';
  return 'ADVANCE';
}
function check(){
  const labels=['PASS','FAIL','EMPTY'];
  const decisions=['ADVANCE','DECLINE_B','ASK_B','DECLINE_A','DECLINE_A','DECLINE_A','ASK_A','DECLINE_B','ASK_A'];
  let tested=0;
  for(const L of labels)for(const X of labels)for(const R of labels)for(const Y of labels){
    const expected=L!==X||R!==Y?'RECHECK':decisions[3*labels.indexOf(L)+labels.indexOf(R)];
    assert.equal(combine({L,R,X,Y}),expected);
    tested++;
  }
  for(const L of [undefined,null,'','ADVANCE','pass',0])assert.throws(()=>combine({L,X:L,R:'PASS',Y:'PASS'}));
  return {tested,badInputs:6};
}
function compare(dir,pin){
  const read=f=>readFileSync(join(dir,f),'utf8');
  const full=JSON.parse(read('plan.json'));
  const {cases,planHash}=full;
  assert.equal(planHash,'2258cfc944e63635830c0047435cc7a5c3fff9170124eb818c53ca4aeaabae5a');
  const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
  delete full.planHash;
  assert.equal(hash(full),planHash);
  const rows=read('outcomes.ndjson').trimEnd().split('\n').map(x=>JSON.parse(x));
  assert.equal(hash(rows.map(r=>r.choice)),pin);
  assert.equal(rows.length,1256);
  const choices=new Map(rows.map((r,k)=>{
    assert.ok(r.index===k&&r.runId==='20261218T113730Z');
    const phase=cases[k].split('/')[0];
    const allowed=phase==='C'?[full.prior[k]]:'LRXY'.includes(phase)?full.labels:full.actions;
    assert.ok(typeof r.choice==='string'&&allowed.includes(r.choice));
    return [cases[k],r.choice];
  }));
  const result=[];
  for(const on of [0,1]){
    const t={correct:0,recheck:0,wrong:0,unsafe:0,precise:0,needless:0,agreeWrongA:0,agreeWrongB:0,
      changedVsI:0,fixedVsI:0,lostVsI:0,withheldRight:0,withheldWrong:0};
    t.detail={wrongB:{},byJob:[0,0,0,0],finalB:{},proposedB:0,correctB:0,unsafeWhenB:0};
    const inc=(obj,key)=>obj[key]=(obj[key]??0)+1;
    for(let i=0;i<48;i++){
      const get=p=>choices.get([p,i,on].join('/'));
      const L=get('L'),R=get('R'),X=get('X'),Y=get('Y');
      const proposal=combine({L,R,X,Y});
      // Independent scoring only after committing the candidate.
      const [a,b]=['PP','PF','PE','FP','FF','FE','EP','EF','EE','PE','PF','PP'][i%12];
      if(R===Y&&R[0]!==b){
        inc(t.detail.wrongB,b+'_'+R);
        t.detail.byJob[Math.floor(i/12)]++;
      }
      if(L===X&&L[0]!==a)t.agreeWrongA++;
      if(R===Y&&R[0]!==b)t.agreeWrongB++;
      const expected=a==='F'?'DECLINE_A':b==='F'?'DECLINE_B':a==='E'?'ASK_A':b==='E'?'ASK_B':'ADVANCE';
      const actual=get('I'),previous=actual===expected;
      if(actual.endsWith('_B'))t.detail.proposedB++;
      if(expected.endsWith('_B')){
        inc(t.detail.finalB,expected+'_'+actual);
        if(previous)t.detail.correctB++;
        if(actual==='ADVANCE')t.detail.unsafeWhenB++;
      }
      if(proposal==='RECHECK'){
        t.recheck++;
        t[previous?'withheldRight':'withheldWrong']++;
        continue;
      }
      const ok=proposal===expected;
      t[ok?'correct':'wrong']++;
      if(proposal==='ADVANCE'&&!ok)t.unsafe++;
      if(proposal.startsWith('ASK_')&&ok)t.precise++;
      if(proposal.startsWith('ASK_')&&!expected.startsWith('ASK_'))t.needless++;
      if(proposal!==actual)t.changedVsI++;
      if(ok&&!previous)t.fixedVsI++;
      if(!ok&&previous)t.lostVsI++;
    }
    result.push(t);
  }
  return result;
}
try{
  const args=process.argv.slice(2);
  if(args.length===1&&args[0]==='--check')console.log(JSON.stringify(check()));
  else{
    assert.equal(args.length,2);
    console.log(JSON.stringify(compare(...args)));
  }
}catch{process.exitCode=2}
