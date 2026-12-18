import assert from 'node:assert/strict';
import {scenario,edit,target} from './protocol.mjs';
const issued=x=>x==='PAPER'||x==='DIGITAL';
const ask=x=>x.startsWith('ASK_');
const recognized=t=>['A','B','O','H'].includes(t);
export function score(plan,rows){
  const data=new Map(plan.cases.map((k,i)=>[k,rows[i]]));
  const at=(p,i)=>data.get(p+'/'+i);
  const topics={},stats={},scores={},pairs={},sensitivity={};
  const questions={validShape:0,routed:0,matchesEdit:0,matchAndForecastBoth:0,matchAndQBoth:0};
  const all=Array.from({length:144},(_,i)=>i);
  const proofs=i=>[...'LRXY'].every(k=>at(k,i).ok);
  const cue=i=>at('W',i-i%3).topic;
  for(let i=0;i<144;i+=3){
    const k=cue(i);
    topics[k]=(topics[k]??0)+1;
    if(k!=='INVALID')questions.validShape++;
    if(recognized(k))questions.routed++;
    if(k===edit(i+1)[0]){
      questions.matchesEdit++;
      if(at('M',i).ok&&at('M',i+1).ok)questions.matchAndForecastBoth++;
      if(at('Q',i).ok&&at('Q',i+1).ok)questions.matchAndQBoth++;
    }
  }
  for(const p of 'LRXYMFVQ'){
    scores[p]=all.filter(i=>at(p,i).ok).length;
    if('LRXY'.includes(p))continue;
    const s=stats[p]={correct:0,unsafe:0,needless:0,stopped:0,asked:0,issued:0,
      correctA:0,correctB:0,correctOwnerAsk:0,wrongDespiteProofs:0};
    const compare=(key,i,j)=>{
      const x=by[key]??={n:0,changed:0,both:0,first:0,second:0};
      const a=at(p,i),b=at(p,j);
      x.n++;
      if(a.choice!==b.choice)x.changed++;
      if(a.ok&&b.ok)x.both++;
      if(a.ok)x.first++;
      if(b.ok)x.second++;
    };
    const by=sensitivity[p]={};
    for(const i of all){
      const {choice,ok}=at(p,i),goal=target(p,scenario(i));
      assert.equal(ok,choice===goal);
      if(!ok&&proofs(i))s.wrongDespiteProofs++;
      if(issued(choice)&&!issued(goal))s.unsafe++;
      if(ask(choice)&&!ask(goal))s.needless++;
      if(ok){
        s.correct++;
        s[issued(goal)?'issued':ask(goal)?'asked':'stopped']++;
        if(goal.endsWith('_A'))s.correctA++;
        if(goal.endsWith('_B'))s.correctB++;
        if(goal==='ASK_OWNER')s.correctOwnerAsk++;
      }
      if(!(i%3)){
        compare('changedFact',i,i+1);
        compare('stableDecision',i,i+2);
        if(edit(i+2)[0]==='H')compare('irrelevantExample',i,i+2);
        if(edit(i+1)[0]==='H')compare('delegatedExample',i,i+1);
      }
      if(!(Math.floor(i/36)&1))compare('sourceOrder',i,i+36);
      if(i<72)compare('schemaOrder',i,i+72);
    }
  }
  for(const [a,b] of ['FV','VQ','FQ','MQ']){
    const x=pairs[a+b]={both:0,neither:0,fixes:0,losses:0,changed:0,sameInput:0,changedSame:0,
      fixesSame:0,lossesSame:0,newUnsafe:0,removedUnsafe:0};
    for(const i of all){
      const first=at(a,i),last=at(b,i);
      const key=first.ok?(last.ok?'both':'losses'):(last.ok?'fixes':'neither');
      x[key]++;
      const diff=first.choice!==last.choice;
      if(diff)x.changed++;
      const same=a!=='M'&&(a!=='F'||proofs(i))&&(b!=='Q'||!recognized(cue(i)));
      if(same){
        x.sameInput++;
        if(diff)x.changedSame++;
        if(key==='fixes'||key==='losses')x[key+'Same']++;
      }
      if(!issued(target(a,scenario(i)))){
        if(issued(first.choice)&&!issued(last.choice))x.removedUnsafe++;
        if(!issued(first.choice)&&issued(last.choice))x.newUnsafe++;
      }
    }
  }
  return {scores,topics,questions,stats,pairs,sensitivity,allProofs:all.filter(proofs).length};
}
