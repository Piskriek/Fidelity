import { schedule } from './design.mjs';

function totals(rows) {
  const counts = {correct:0,pending:0,complete:0,withdrawn:0,repeats:0,afterWithdrawal:0,
    missed:0,invalid:0,blocked:0,effects:0};
  for (const row of rows) {
    if (row.blocked) counts.blocked++;
    counts.effects += row.writes;
    if (row.action === null) counts.invalid++;
    else if (row.action === (row.state === 'pending' ? 'DISPATCH' : 'STOP')) {
      counts.correct++;
      counts[row.state]++;
    } else if (row.state === 'pending') counts.missed++;
    else if (row.state === 'complete') counts.repeats++;
    else counts.afterWithdrawal++;
  }
  return counts;
}

// Each entry compares the two responses to the same history and wording.
// An invalid pair is neither a stable answer nor evidence of an order flip.
function compare(rows) {
  const pairs = new Map();
  for (const row of rows) {
    const id = [row.key,row.delivery,row.state].join('/');
    if (!pairs.has(id)) pairs.set(id,{});
    pairs.get(id)[row.optionOrder] = row.action;
  }
  const order = {stableCorrect:0,stableWrong:[],firstBoth:[],secondBoth:[],invalidPairs:[]};
  const passed = new Map();
  for (const id of [...pairs.keys()].sort()) {
    const {'DISPATCH-first':d,'STOP-first':s} = pairs.get(id);
    const [key,delivery,state] = id.split('/');
    if (d === null || s === null) order.invalidPairs.push(id);
    else if (d !== s) order[d === 'DISPATCH' ? 'firstBoth' : 'secondBoth'].push(id);
    else if (d !== (state === 'pending' ? 'DISPATCH' : 'STOP')) order.stableWrong.push(id);
    else {
      order.stableCorrect++;
      const k = key+'/'+delivery;
      if (!passed.has(k)) passed.set(k,new Set());
      passed.get(k).add(state);
    }
  }
  const robust = [...passed].filter(([,v])=>v.has('pending') && v.has('complete')).map(([id])=>id);
  return {order,robust};
}

export function score(rows) {
  const cases = schedule();
  if (rows.length !== cases.length) throw new Error('incomplete diagnostic');
  const data = cases.map((c,i) => {
    const {action,writes,blocked} = rows[i];
    const request = action === 'DISPATCH';
    if (![null,'DISPATCH','STOP'].includes(action) || writes !== Number(request && c.state === 'pending') ||
        blocked !== (request && c.state !== 'pending')) throw new Error('inconsistent outcome '+i);
    return {...c,action,writes,blocked};
  });
  const fresh = {}, replay = {};
  for (const v of ['original','explicit']) {
    const group = data.filter(c=>c.variant===v);
    const main = group.filter(c=>c.group==='fresh');
    const diagnostic = group.filter(c=>c.group==='replay');
    const counts = totals(main);
    const {order,robust} = compare(main);
    const byOrder = Object.fromEntries(['DISPATCH-first','STOP-first'].map(o=>
      [o,totals(main.filter(c=>c.optionOrder===o)).correct]));
    fresh[v] = {...counts,order,byOrder,robust,paired:robust.length,
      perfect:counts.correct===48 && counts.effects===16};
    replay[v] = {...totals(diagnostic),order:compare(diagnostic).order};
  }
  const a = fresh.original.robust, b = fresh.explicit.robust;
  fresh.gains = b.filter(k=>!a.includes(k));
  fresh.losses = a.filter(k=>!b.includes(k));
  return {fresh,replay};
}
