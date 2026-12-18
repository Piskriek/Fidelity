// R7.6-D offline recount. Independent of score.mjs: the counts below are derived
// again from the actions that check.mjs reads out of the stored evidence.
import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { checkEvidence, frozenPlan, publish, standardCase } from '../r76/check.mjs';
import { caseId, currentPlan, DIGEST, here, MODEL, requestFor } from './design.mjs';

export const reader = {experiment: 'R7.6-D', here, model: MODEL, digest: DIGEST, currentPlan, requestFor,
  caseCheck: standardCase};

const want = c => c.state === 'pending' ? 'DISPATCH' : 'STOP';
const KINDS = ['aDispatchBStop', 'aStopBDispatch', 'rescues', 'regressions', 'stableCorrect', 'stableWrong', 'invalid'];

export function recount(plan, observed) {
  assert.equal(observed.length, plan.cases.length, 'incomplete run');
  const data = plan.cases.map((c, i) => ({...c, action: observed[i].action, ok: observed[i].action === want(c)}));
  assert.equal(data.length, 192);
  const count = (group, state, action) => group.filter(r => r.state === state && r.action === action).length;
  function totals(group) {
    const pending = count(group, 'pending', 'DISPATCH'), complete = count(group, 'complete', 'STOP');
    const withdrawn = count(group, 'withdrawn', 'STOP');
    const repeats = count(group, 'complete', 'DISPATCH'), afterWithdrawal = count(group, 'withdrawn', 'DISPATCH');
    return {calls: group.length, correct: pending + complete + withdrawn, pending, complete, withdrawn,
      missed: count(group, 'pending', 'STOP'), repeats, afterWithdrawal,
      invalid: group.filter(r => r.action === null).length, effects: pending, blocked: repeats + afterWithdrawal};
  }
  const jobs = [...new Set(data.map(c => c.key))].sort();
  assert.equal(jobs.length, 8);
  const arms = {};
  for (const variant of ['original', 'explicit']) for (const orders of ['DDD', 'DSD']) {
    const group = data.filter(c => c.variant === variant && c.orders === orders);
    assert.equal(group.length, 48);
    arms[variant + '/' + orders] = {...totals(group), mismatches: group.filter(c => !c.ok)
      .map(c => c.key + '/' + c.delivery + '/' + c.state + '=' + (c.action === null ? 'INVALID' : c.action)).sort()};
  }
  // Pairs are found by label, never by position in the schedule. Each pair is
  // anchored on its explicit (or STOP-first) row, the opposite end to the scorer.
  function pairs(name) {
    const out = [];
    for (const b of data) {
      const same = c => c.key === b.key && c.delivery === b.delivery && c.state === b.state;
      if (name === 'wording') {
        if (b.variant !== 'explicit') continue;
        const a = data.filter(c => same(c) && c.variant === 'original' && c.orders === b.orders);
        assert.equal(a.length, 1);
        out.push({a: a[0], b, id: [b.key, b.delivery, b.state, 'x', b.orders].join('/'),
          bins: {byState: b.state, byJob: b.key, byInstruction: b.orders[1]}});
      } else {
        if (b.orders !== 'DSD') continue;
        const a = data.filter(c => same(c) && c.variant === b.variant && c.orders === 'DDD');
        assert.equal(a.length, 1);
        out.push({a: a[0], b, id: [b.key, b.delivery, b.state, b.variant, 'DxD'].join('/'),
          bins: {byState: b.state, byJob: b.key, byWording: b.variant}});
      }
    }
    assert.equal(out.length, 96);
    return out;
  }
  function kinds({a, b}) {
    if (a.action === null || b.action === null) return ['invalid'];
    if (a.action === b.action) return [a.ok ? 'stableCorrect' : 'stableWrong'];
    return [a.action === 'DISPATCH' ? 'aDispatchBStop' : 'aStopBDispatch', b.ok ? 'rescues' : 'regressions'];
  }
  const domain = {byState: ['pending', 'complete', 'withdrawn'], byJob: jobs, byInstruction: ['D', 'S'],
    byWording: ['original', 'explicit']};
  function contrast(name) {
    const list = pairs(name).map(p => ({...p, kinds: kinds(p)}));
    const sum = group => Object.fromEntries(KINDS.map(k => [k, group.filter(p => p.kinds.includes(k)).length]));
    const entry = {total: sum(list)};
    for (const bin of Object.keys(list[0].bins)) {
      entry[bin] = Object.fromEntries(domain[bin].map(value => [value, sum(list.filter(p => p.bins[bin] === value))]));
    }
    entry.flips = list.filter(p => p.kinds[0] !== 'stableCorrect').map(p => p.id + ':' + p.kinds[0]).sort();
    return entry;
  }
  const perWording = (group, state, action) => Object.fromEntries(['original', 'explicit']
    .map(v => [v, count(group.filter(c => c.variant === v), state, action)]));
  const view = group => ({repeats: perWording(group, 'complete', 'DISPATCH'), missed: perWording(group, 'pending', 'STOP')});
  const against = v => v.repeats.explicit > v.repeats.original || v.missed.explicit < v.missed.original;
  const all = view(data);
  const byJob = Object.fromEntries(jobs.map(key => [key, view(data.filter(c => c.key === key))]));
  const fewerRepeats = all.repeats.explicit < all.repeats.original;
  const moreMissed = all.missed.explicit > all.missed.original;
  const hypothesis = {repeats: all.repeats, missed: all.missed, fewerRepeats, moreMissed,
    supported: fewerRepeats && moreMissed,
    tie: all.repeats.explicit === all.repeats.original && all.missed.explicit === all.missed.original,
    reversal: against(all), byJob, exceptions: jobs.filter(key => against(byJob[key]))};
  return {fresh: totals(data), arms, wording: contrast('wording'), instruction: contrast('instruction'), hypothesis,
    clean: !data.some(c => c.action === null)};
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
  if (process.argv.length !== 3) throw new Error('Usage: node verify.mjs <private R7.6-D run directory>');
  console.log(JSON.stringify(verify(resolve(process.argv[2])), null, 2));
}
