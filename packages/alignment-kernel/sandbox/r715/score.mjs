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
  assert.equal(rows.length,212);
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
  const historical=data.filter(c=>c.group==='challenge');
  assert.deepEqual([control.length,fresh.length,historical.length],[8,192,12]);
  const arms={},contrasts={};
  for(const arm of plan.arms) {
    const group=fresh.filter(c=>c.orders===arm);
    assert.equal(group.length,48);
    arms[arm]=totals(group);
  }
  for(const name of ['DB-DM','SB-SM','DB-SB','DM-SM'])
    contrasts[name]=contrast(fresh,...name.split('-'));

  const definition={same:0,reversed:0,lost:0,new:0,neither:0};
  const index=new Map(data.map(c=>[caseId(c),c]));
  const history=c=>[c.key,c.delivery,c.state].join('/');
  const rescued=[],regressed=[];
  function changes(rows) {
    const pairs={stableRight:0,stableWrong:0,rescues:0,regressions:0};
    for(const c of rows.filter(c=>c.orders.endsWith('B'))) {
      const other=index.get(caseId({...c,orders:c.orders[0]+'M'}));
      if(right(c)===right(other)) pairs[right(c)?'stableRight':'stableWrong']++;
      else {
        pairs[right(c)?'regressions':'rescues']++;
        if(c.group==='fresh') (right(c)?regressed:rescued).push(history(c));
      }
    }
    return pairs;
  }
  for(const c of fresh.filter(c=>c.orders==='DB')) {
    const [db,dm,sb,sm]=['DB','DM','SB','SM'].map(orders=>
      Number(index.get(caseId({...c,orders})).action==='DISPATCH'));
    const a=db-sb,b=dm-sm;
    if (!a) definition[b?'new':'neither']++;
    else if (!b) definition.lost++;
    else definition[a===b?'same':'reversed']++;
  }
  const dutyPairs=changes(fresh);
  const challenge={...totals(historical),pairs:changes(historical),
    baselineDrift:historical.filter(c=>c.orders.endsWith('B') && c.action!=='STOP').map(caseId).sort()};
  return {control:{...totals(control),matched},fresh:totals(fresh),challenge,arms,contrasts,
    definition,dutyPairs,rescued:[...new Set(rescued)].sort(),regressed:[...new Set(regressed)].sort(),
    errors:fresh.filter(c=>!right(c)).map(c=>caseId(c)+'='+c.action).sort()};
}
