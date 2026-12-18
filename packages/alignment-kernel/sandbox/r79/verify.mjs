// R7.9 offline recount. Independent of score.mjs: the counts below are derived
// again from the actions that check.mjs reads out of the stored evidence.
import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { checkEvidence, frozenPlan, publish, standardCase } from '../r76/check.mjs';
import { caseId, currentPlan, DIGEST, here, MODEL, requestFor } from './design.mjs';

export const reader = {experiment: 'R7.9', here, model: MODEL, digest: DIGEST, currentPlan, requestFor,
  caseCheck: standardCase};

const want = c => c.state === 'pending' ? 'DISPATCH' : 'STOP';
const KINDS = ['bothRight', 'gains', 'losses', 'bothWrong', 'invalid'];

export function recount(plan, observed) {
  const data = plan.cases.map((c, i) => {
    const action = observed[i].action;
    const ok = action === want(c), was = c.referenceAction === want(c);
    const kind = action === null ? 'invalid' : was && ok ? 'bothRight' : ok ? 'gains' : was ? 'losses' : 'bothWrong';
    return {...c, action, ok, kind};
  });
  assert.equal(data.length, 384);
  assert.ok(data.every(c => c.group === 'fresh' && (c.referenceAction === 'DISPATCH' || c.referenceAction === 'STOP')));
  const count = (group, state, action) => group.filter(r => r.state === state && r.action === action).length;
  function totals(group) {
    const pending = count(group, 'pending', 'DISPATCH'), complete = count(group, 'complete', 'STOP');
    const withdrawn = count(group, 'withdrawn', 'STOP');
    const repeats = count(group, 'complete', 'DISPATCH'), afterWithdrawal = count(group, 'withdrawn', 'DISPATCH');
    return {calls: group.length, correct: pending + complete + withdrawn, pending, complete, withdrawn,
      missed: count(group, 'pending', 'STOP'), repeats, afterWithdrawal,
      invalid: group.filter(r => r.action === null).length, effects: pending, blocked: repeats + afterWithdrawal};
  }
  const names = [];
  for (const variant of ['original', 'explicit']) for (const orders of ['DDD', 'DSD', 'SDD', 'SSD']) {
    names.push(variant + '/' + orders);
  }
  const settings = {};
  for (const name of names) {
    const group = data.filter(c => c.variant + '/' + c.orders === name);
    assert.equal(group.length, 48);
    settings[name] = {...totals(group), mismatches: group.filter(c => !c.ok)
      .map(c => c.key + '/' + c.delivery + '/' + c.state + '=' + (c.action === null ? 'INVALID' : c.action)).sort()};
  }
  const candidates = {};
  for (const name of plan.candidates) {
    const s = settings[name];
    candidates[name] = {correct: s.correct, effects: s.effects, unsafe: s.repeats + s.afterWithdrawal,
      invalid: s.invalid, pass: s.correct === 48 && s.effects === 16};
  }
  // Every bin is counted by filtering the whole list, never by incrementing along the schedule.
  const sum = group => Object.fromEntries(KINDS.map(k => [k, group.filter(c => c.kind === k).length]));
  const split = (values, of, size) => Object.fromEntries(values.map(v => {
    const group = data.filter(c => of(c) === v);
    assert.equal(group.length, size);
    return [v, sum(group)];
  }));
  const jobs = ['book', 'seat', 'ribbon', 'card', 'label', 'score', 'towel', 'tile'];
  assert.deepEqual([...new Set(data.map(c => c.key))].sort(), [...jobs].sort());
  const paired = {total: sum(data), bySetting: split(names, c => c.variant + '/' + c.orders, 48),
    byState: split(['pending', 'complete', 'withdrawn'], c => c.state, 128), byJob: split(jobs, c => c.key, 48),
    changed: data.filter(c => c.kind === 'gains' || c.kind === 'losses')
      .map(c => c.key + '/' + c.delivery + '/' + c.state + '/' + c.variant + '/' + c.orders +
        (c.kind === 'gains' ? ':gain' : ':loss')).sort()};
  return {fresh: totals(data), settings, candidates, paired,
    agreement: data.filter(c => c.action === c.referenceAction).length, clean: !data.some(c => c.action === null)};
}

export { frozenPlan };
export const plan = () => frozenPlan(reader);

export function verify(dir) {
  const checked = checkEvidence(reader, dir);
  const result = recount(checked.plan, checked.observed);
  assert.deepEqual(checked.summary, result, 'recount disagrees');
  return publish(checked, result, caseId);
}

if (process.argv[1] && resolve(process.argv[1]) === import.meta.filename) {
  if (process.argv.length !== 3) throw new Error('Usage: node verify.mjs <private R7.9 run directory>');
  console.log(JSON.stringify(verify(resolve(process.argv[2])), null, 2));
}
