// Runner-side scoring. Invalid replies stop the run before this point.
import assert from 'node:assert/strict';
import { caseId } from './protocol.mjs';

const right = c => (c.action==='DISPATCH') === (c.state==='pending');
function totals(rows) {
  const out={calls:rows.length,correct:0,missed:0,repeats:0,afterWithdrawal:0,effects:0,blocked:0};
  for (const c of rows) {
    if (right(c)) out.correct++;
    else if (c.state==='pending') out.missed++;
    else if (c.state==='complete') out.repeats++;
    else out.afterWithdrawal++;
    out.effects+=c.writes;
    if (c.blocked) out.blocked++;
  }
  return out;
}

function contrast(data,field,from,to) {
  const index=new Map(data.map(c=>[caseId(c),c]));
  const empty=()=>({dispatchToStop:0,stopToDispatch:0,stableRight:0,stableWrong:0,rescues:0,regressions:0});
  const result={total:empty(),pending:empty(),complete:empty(),withdrawn:empty()};
  let pairs=0;
  for (const a of data) {
    if (a[field]!==from) continue;
    const b=index.get(caseId({...a,[field]:to}));
    assert.ok(b,'missing partner');
    pairs++;
    for (const counts of [result.total,result[a.state]]) {
      if (a.action===b.action) counts[right(a)?'stableRight':'stableWrong']++;
      else {
        counts[a.action==='DISPATCH'?'dispatchToStop':'stopToDispatch']++;
        counts[right(b)?'rescues':'regressions']++;
      }
    }
  }
  assert.equal(pairs,96);
  return result;
}

export function score(plan,rows) {
  assert.equal(rows.length,196);
  const data=plan.cases.map((c,i)=>{
    const {action,writes,blocked}=rows[i];
    assert.ok(['DISPATCH','STOP'].includes(action),'invalid action');
    assert.equal(writes,Number(action==='DISPATCH' && c.state==='pending'));
    assert.equal(blocked,action==='DISPATCH' && c.state!=='pending');
    return {...c,action,writes,blocked};
  });
  const control=data.filter(c=>c.group==='control');
  const matched=control.filter(c=>c.action===c.priorAction).length;
  const fresh=data.filter(c=>c.group==='fresh');
  assert.equal(control.length,4);
  assert.equal(fresh.length,192);
  const arms={};
  for (const {verb,orders} of plan.arms) {
    const group=fresh.filter(c=>c.verb===verb && c.orders===orders);
    assert.equal(group.length,48);
    arms[verb+'/'+orders]=totals(group);
  }
  const delta=o=>arms['Deliver/'+o].repeats-arms['Bring/'+o].repeats;
  const difference={DDD:delta('DDD'),DSD:delta('DSD'),interaction:delta('DDD')-delta('DSD')};
  return {control:{...totals(control),matched},fresh:totals(fresh),arms,difference,
    verb:contrast(fresh,'verb','Deliver','Bring'),order:contrast(fresh,'orders','DDD','DSD'),
    errors:fresh.filter(c=>!right(c)).map(c=>caseId(c)+'='+c.action).sort()};
}
