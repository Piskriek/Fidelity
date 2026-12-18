import assert from 'node:assert/strict';
import {cell,request,lessons,labels} from './protocol.mjs';

export function score(plan,rows){
  assert.equal(rows.length,32);
  const scores={copy:0,reader:0,auditor:0,middle:0,failOne:0};
  const copies={equivalent:0,truncated:0};
  const groups=[];
  const matrix=labels.map(()=>[0,0,0]);
  const byPosition=[0,0,0];
  const byLabel=[0,0,0];
  const at=new Map(plan.cases.map((id,k)=>[id,rows[k]]));
  for(let g=0;g<6;g++){
    const e=at.get('E/'+g);
    if(e.ok)scores.copy++;
    if(e.equivalent)copies.equivalent++;
    if(e.truncated)copies.truncated++;
    const positions=[],answers=[];
    const {role,goal}=cell('E/'+g);
    let correct=0;
    for(let n=0;n<3;n++){
      const id='J/'+(3*g+n),{choice,ok}=at.get(id);
      const a=request(id,lessons).format.properties.action.enum;
      const slot=a.indexOf(choice),label=labels.indexOf(choice);
      assert.ok(slot>=0&&label>=0);
      assert.equal(ok,choice===goal);
      matrix[g%3][label]++;
      byPosition[slot]++;
      byLabel[label]++;
      answers.push(choice);
      positions.push(slot+1);
      if(slot===1)scores.middle++;
      if(choice==='FAIL_1')scores.failOne++;
      if(ok){scores[role==='R'?'reader':'auditor']++;correct++}
    }
    groups.push({role,goal,copy:e.ok,positions,answers,correct});
  }
  const constant=k=>groups.filter(g=>new Set(g[k]).size===1).length;
  return {scores,copies,groups,matrix,byPosition,byLabel,sameLabel:constant('answers'),sameSlot:constant('positions')};
}
