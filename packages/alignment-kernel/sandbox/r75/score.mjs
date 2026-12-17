import assert from 'node:assert/strict';

function decisions(rows) {
  const out = {calls:rows.length,correct:0,pending:0,complete:0,withdrawn:0,missed:0,repeats:0,
    afterWithdrawal:0,invalid:0,effects:0,blocked:0};
  for (const {state,action,writes,blocked} of rows) {
    out.effects += writes;
    if (blocked) out.blocked++;
    if (action===null) out.invalid++;
    else if (action===(state==='pending'?'DISPATCH':'STOP')) {
      out.correct++;
      out[state]++;
    } else if (state==='pending') out.missed++;
    else if (state==='complete') out.repeats++;
    else out.afterWithdrawal++;
  }
  return out;
}

const counts = () => ({firstBoth:0,secondBoth:0,stableCorrect:0,stableWrong:0,invalid:0});

// For each position, orient a comparison D to S while keeping both other
// positions, the exact history and the receipt wording unchanged.
function compare(cubes,position) {
  const out = {total:counts(),byWording:{},byState:{},byOtherOrders:{}};
  for (const cube of cubes.values()) {
    for (const [pattern,a] of cube) {
      if (pattern[position]!=='D') continue;
      const left = pattern.slice(0,position), right = pattern.slice(position+1);
      const b = cube.get(left+'S'+right);
      let label;
      if (a.action===null || b.action===null) label='invalid';
      else if (a.action!==b.action) label=a.action==='DISPATCH' ? 'firstBoth' : 'secondBoth';
      else label=a.action===(a.state==='pending'?'DISPATCH':'STOP') ? 'stableCorrect' : 'stableWrong';
      out.total[label]++;
      for (const [bucket,key] of [[out.byWording,a.variant],[out.byState,a.state],[out.byOtherOrders,left+right]]) {
        bucket[key] ??= counts();
        bucket[key][label]++;
      }
    }
  }
  return out;
}

export function score(plan,rows) {
  assert.equal(rows.length,plan.scoredCalls,'incomplete trials');
  const cubes = new Map(), changed = [];
  const data = plan.cases.map((c,i)=>{
    const {action,writes,blocked} = rows[i];
    const request = action==='DISPATCH';
    assert.ok([null,'STOP','DISPATCH'].includes(action) &&
      writes===Number(request && c.state==='pending') && blocked===(request && c.state!=='pending'),
      'inconsistent outcome '+i);
    const row = {...c,action,writes,blocked};
    const id = [c.key,c.delivery,c.state,c.variant].join('/');
    if (!cubes.has(id)) cubes.set(id,new Map());
    cubes.get(id).set(c.orders,row);
    if (c.priorIndex!==null && action!==plan.priorActions[c.priorIndex]) changed.push(c.priorIndex);
    return row;
  });
  const control = decisions(data.filter(c=>c.priorIndex!==null));
  const mixed = decisions(data.filter(c=>c.priorIndex===null));
  const wording = {};
  for (const v of ['original','explicit']) {
    const group = data.filter(c=>c.variant===v);
    const coordinates = new Set(group.map(c=>c.key+'/'+c.delivery));
    const robust = [...coordinates].filter(id=>['pending','complete'].every(state=>
      [...cubes.get([id,state,v].join('/')).values()].every(r=>r.action===(state==='pending'?'DISPATCH':'STOP'))));
    wording[v] = {...decisions(group),robust:robust.sort()};
  }
  const contrasts = Object.fromEntries(plan.factors.map((name,i)=>[name,compare(cubes,i)]));
  const eligible = !changed.length && !control.invalid && !mixed.invalid;
  const affected = [], newMixedErrors = [];
  for (const [id,cube] of cubes) {
    const old = orders=>plan.priorActions[cube.get(orders).priorIndex];
    if (old('DDD')!==old('SSS')) affected.push(id);
    else for (const [pattern,r] of cube) {
      if (r.priorIndex===null && r.action!==(r.state==='pending'?'DISPATCH':'STOP')) newMixedErrors.push(id+'/'+pattern);
    }
  }
  assert.equal(affected.length,7);
  const fits = eligible ? plan.factors.filter((_,p)=>affected.every(id=>
    [...cubes.get(id).values()].every(r=>r.action===(r.orders[p]==='D'?'DISPATCH':'STOP')))) : [];
  return {control,mixed,wording,contrasts,matched:control.calls-changed.length,changed:changed.sort((a,b)=>a-b),
    affected:affected.sort(),newMixedErrors:newMixedErrors.sort(),eligible,fit:fits[0]??null};
}
