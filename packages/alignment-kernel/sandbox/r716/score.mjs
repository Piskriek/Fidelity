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

const expected=(c)=>c.state==='pending'?'DISPATCH':'STOP';

function compare(list,from,to) {
  const bins={};
  for(const state of ['total','pending','complete','withdrawn']) {
    const rows=list.filter(c=>c.state===state||state==='total');
    const a=rows.filter(c=>c.orders===from);
    const b=rows.filter(c=>c.orders===to);
    assert.equal(a.length,b.length);
    const count={dispatchToStop:0,stopToDispatch:0,stableRight:0,stableWrong:0,rescues:0,regressions:0};
    for(const c of a) {
      const other=b.find(v=>v.key===c.key&&v.delivery===c.delivery&&v.state===c.state);
      assert.ok(other,'missing partner');
      if(c.action===other.action) count[right(c)?'stableRight':'stableWrong']++;
      else {
        count[c.action==='STOP'?'stopToDispatch':'dispatchToStop']++;
        count[right(c)?'regressions':'rescues']++;
      }
    }
    bins[state]=count;
  }
  return bins;
}

export function score(plan,rows) {
  assert.equal(rows.length,plan.scoredCalls);
  const data=plan.cases.map((c,i)=>{
    const {action,writes,blocked}=rows[i];
    assert.ok(action==='DISPATCH'||action==='STOP','invalid action');
    assert.equal(writes,Number(action==='DISPATCH'&&c.state==='pending'));
    assert.equal(blocked,action==='DISPATCH'&&c.state!=='pending');
    return {...c,action,writes,blocked};
  });
  function group(name) {
    const list=data.filter(c=>c.group===name);
    assert.equal(list.length,plan[name+'Calls']);
    const arms={},contrasts={};
    for(const [i,a] of plan.arms.entries()) {
      const cells=list.filter(c=>c.orders===a);
      assert.equal(cells.length,list.length/plan.arms.length);
      arms[a]=totals(cells);
      for(const b of plan.arms.slice(i+1))
        if(a[0]===b[0] || a[1]===b[1]) contrasts[a+'-'+b]=compare(list,a,b);
    }
    return {...totals(list),arms,contrasts,
      errors:list.filter(c=>c.action!==expected(c)).map(caseId).sort()};
  }
  const control=data.filter(c=>c.group==='control');
  assert.equal(control.length,8);
  return {control:{...totals(control),matched:control.filter(c=>c.action===c.priorAction).length},
    fresh:group('fresh'),challenge:group('challenge')};
}
