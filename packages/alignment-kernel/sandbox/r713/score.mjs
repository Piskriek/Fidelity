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

function contrast(data,from,to) {
  const index=new Map(data.map(c=>[caseId(c),c]));
  const empty=()=>({dispatchToStop:0,stopToDispatch:0,stableRight:0,stableWrong:0,rescues:0,regressions:0});
  const result={total:empty(),pending:empty(),complete:empty(),withdrawn:empty()};
  let pairs=0;
  for (const a of data) {
    if (a.orders!==from) continue;
    const b=index.get(caseId({...a,orders:to}));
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
  assert.equal(pairs,48);
  return result;
}

export function score(plan,rows) {
  assert.equal(rows.length,296);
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
  const challenge=data.filter(c=>c.group==='challenge');
  assert.deepEqual([control.length,fresh.length,challenge.length],[4,288,4]);
  const arms={}, contrasts={};
  for (const arm of plan.arms) {
    const group=fresh.filter(c=>c.orders===arm);
    assert.equal(group.length,48);
    arms[arm]=totals(group);
  }
  function compare(a,b) { contrasts[a+'-'+b]=contrast(fresh,a,b); }
  for(const last of ['D','S','N']) compare('D'+last+'D','S'+last+'D');
  for(const first of ['D','S']) {
    compare(first+'DD',first+'SD');
    for (const last of ['D','S']) compare(first+last+'D',first+'ND');
  }
  const neutral=fresh.filter(c=>c.orders[1]==='N');
  const rescued=new Set(), broken=new Set();
  for(const c of neutral) {
    const id=[c.key,c.delivery,c.state].join('/');
    const listed=fresh.filter(b=>b.key===c.key && b.delivery===c.delivery && b.state===c.state &&
      b.orders[0]===c.orders[0] && b.orders[1]!=='N');
    assert.equal(listed.length,2);
    if (listed.some(b=>right(b)!==right(c))) (right(c)?rescued:broken).add(id);
  }
  return {control:{...totals(control),matched},fresh:totals(fresh),challenge:totals(challenge),
    neutral:totals(neutral),arms,contrasts,rescuedHistories:[...rescued].sort(),brokenHistories:[...broken].sort(),
    errors:[...fresh,...challenge].filter(c=>!right(c)).map(c=>caseId(c)+'='+c.action).sort()};
}
