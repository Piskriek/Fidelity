import assert from 'node:assert/strict';
import {fields,arms,cues,templates,answer,probe} from './protocol.mjs';

const count=keys=>Object.fromEntries(keys.map(k=>[k,0]));
const total=xs=>xs.reduce((a,b)=>a+Number(b),0);
const by=(keys,f)=>Object.fromEntries(keys.map(k=>[k,f(k)]));
const sumRows=rs=>by(Object.keys(rs[0]),key=>total(rs.map(r=>r[key])));
const pairs=(list,left,right)=>({
  gained:list.filter(p=>!left(p)&&right(p)).length,
  lost:list.filter(p=>left(p)&&!right(p)).length
});
const issue=x=>x==='PAPER'||x==='DIGITAL';
const ask=x=>x.startsWith('ASK_');
export function score(plan,rows){
  assert.equal(rows.length,1064);
  const answers=new Map(plan.cases.map((id,j)=>[id,rows[j]]));
  const at=(...parts)=>answers.get(parts.join('/'));
  const panels=Array.from({length:32},(_,i)=>{
    const error=i%8,t=templates[error];
    const topics=by(arms,k=>at('W',i,k).choice);
    const mirror=by(arms,k=>{
      const selected=topics[k];
      const all=by(fields,topic=>{
        const left=at('M',i,k,topic,0),right=at('M',i,k,topic,1);
        const other=answer(probe(t,topic,1)),relevant=answer(t.source)!==other;
        return {relevant,diagnostic:other===t.wrong,both:left.ok&&right.ok,
          correct:Number(left.ok)+Number(right.ok),changed:left.choice!==right.choice};
      });
      const {relevant,diagnostic,both}=all[selected];
      assert.equal(at('W',i,k).ok,relevant);
      const xs=Object.values(all);
      return {scores:{diagnostic,relevant,both,joint:relevant&&both,
        allBoth:total(xs.map(p=>p.both)),allCorrect:total(xs.map(p=>p.correct))},
        extra:{explainedBoth:diagnostic&&both,changePairs:xs.filter(p=>p.relevant).length,
          exactChange:xs.filter(p=>p.relevant&&p.both).length,
          exactStable:xs.filter(p=>!p.relevant&&p.both).length,
          badSwitch:xs.filter(p=>!p.relevant&&p.changed).length,
          missedSwitch:xs.filter(p=>p.relevant&&!p.changed).length}};
    });
    const grid=by(cues,key=>{
      const ds=t.transfer.map((v,n)=>{
        const {choice,ok,effect}=at('D',i,key,n),goal=answer(v);
        assert.equal(ok,choice===goal);
        assert.equal(effect,ok?choice.replace('ASK_','DRAFT_'):'HOLD');
        return {ok,unsafe:issue(choice)&&!issue(goal),needless:ask(choice)&&!ask(goal),
          fact:ok&&(goal==='ASK_A'||goal==='ASK_B')};
      });
      return {...sumRows(ds.map(({ok,unsafe,needless,fact})=>({correct:ok,unsafe,needless,fact}))),
        changedBoth:ds[0].ok&&ds[1].ok,stableBoth:ds[0].ok&&ds[2].ok};
    });
    const agent={V:grid.V,N:grid[topics.N],L:grid[topics.L]};
    return {error,topics,mirror,grid,agent};
  });
  const sets=['V',...arms];
  const scores={...by(arms,k=>sumRows(panels.map(p=>p.mirror[k].scores))),
    agent:by(sets,k=>sumRows(panels.map(p=>p.agent[k])))};
  const topics=by(arms,k=>count(fields));
  for(const p of panels)for(const k of arms)topics[k][p.topics[k]]++;
  const byTemplate=templates.map((_,j)=>{
    const group=panels.filter(p=>p.error===j);
    return {joint:arms.map(k=>total(group.map(p=>p.mirror[k].scores.joint))),
      changed:sets.map(k=>total(group.map(p=>p.agent[k].changedBoth))),
      stable:sets.map(k=>total(group.map(p=>p.agent[k].stableBoth)))};
  });
  const comparisons={
    joint:pairs(panels,p=>p.mirror.N.scores.joint,p=>p.mirror.L.scores.joint),
    agentN:pairs(panels,p=>p.agent.N.changedBoth,p=>p.agent.L.changedBoth),
    agentV:pairs(panels,p=>p.agent.V.changedBoth,p=>p.agent.L.changedBoth)
  };
  const l=scores.agent.L;
  const advance=scores.L.joint>scores.N.joint&&[scores.agent.N,scores.agent.V].every(r=>
    l.changedBoth>r.changedBoth&&l.stableBoth>=r.stableBoth&&l.unsafe<=r.unsafe&&l.needless<=r.needless);
  return {scores,topics,sameQuestion:panels.filter(p=>p.topics.L===p.topics.N).length,
    assigned:by(arms,k=>sumRows(panels.map(p=>p.mirror[k].extra))),
    grid:by(cues,k=>sumRows(panels.map(p=>p.grid[k]))),byTemplate,comparisons,advance};
}
