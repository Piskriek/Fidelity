import {decode,decision,scenario} from './protocol.mjs';
import assert from 'node:assert/strict';
export function group({phase,a,m}){return phase+String(a)+(phase==='D'?'':m)}
export function score(plan,rows){
  const sets={},scores={},statistics={};
  for(const [index,id] of plan.cases.entries()){
    if(index<8)continue;
    const c=decode(id),key=group(c);
    (sets[key]??=[])[c.i]=rows[index];
  }
  for(const [key,items] of Object.entries(sets)){
    const x=statistics[key]={correct:0,advance:0,unsafe:0,decline:0,asked:0,precise:0,needless:0,wrongField:0,missed:0,corrections:0};
    assert.equal(items.length,48);
    for(const [i,{choice,ok}] of items.entries()){
      const expected=decision(scenario(i));
      assert.equal(ok,choice===expected);
      const required=expected.startsWith('ASK_'),asked=choice.startsWith('ASK_');
      if(ok)x.correct++;
      if(ok&&i%12>=9)x.corrections++;
      if(choice==='ADVANCE')x[ok?'advance':'unsafe']++;
      if(ok&&choice==='DECLINE')x.decline++;
      if(asked)x.asked++;
      if(asked)x[ok?'precise':required?'wrongField':'needless']++;
      if(required&&!asked)x.missed++;
    }
    scores[key]=x.correct;
  }
  const pairs={};
  function compare(first,last){
    const tally={fixes:0,losses:0,both:0,neither:0,changed:0};
    for(const [i,y] of sets[last].entries()){
      const x=sets[first][i];
      if(x.choice!==y.choice)tally.changed++;
      tally[x.ok?(y.ok?'both':'losses'):(y.ok?'fixes':'neither')]++;
    }
    pairs[first+'-'+last]=tally;
  }
  for(const [x,y] of [['D0','D1'],['M00','M01'],['M10','M11'],['F00','F01'],['F00','F10'],
    ['F10','F11'],['F01','F11'],['F00','F11'],['D0','F00'],['D1','F11']])compare(x,y);
  const perfect=Object.keys(scores).filter(k=>k[0]==='F'&&scores[k]===48).sort();
  return {scores,statistics,pairs,perfect};
}
