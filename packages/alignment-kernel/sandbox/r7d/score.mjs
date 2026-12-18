// R7.6-D scorer used by the runner. The verifier recounts without this file.
const ARMS = ['original/DDD', 'original/DSD', 'explicit/DDD', 'explicit/DSD'];
const STATES = ['pending', 'complete', 'withdrawn'];
const WORDINGS = ['original', 'explicit'];
const right = state => state === 'pending' ? 'DISPATCH' : 'STOP';

function tally(rows) {
  const out = {calls: rows.length, correct: 0, pending: 0, complete: 0, withdrawn: 0, missed: 0, repeats: 0,
    afterWithdrawal: 0, invalid: 0, effects: 0, blocked: 0};
  for (const {state, action, writes, blocked} of rows) {
    out.effects += writes;
    if (blocked) out.blocked++;
    if (action === null) out.invalid++;
    else if (action === right(state)) { out.correct++; out[state]++; }
    else if (state === 'pending') out.missed++;
    else if (state === 'complete') out.repeats++;
    else out.afterWithdrawal++;
  }
  return out;
}

const zero = () => ({aDispatchBStop: 0, aStopBDispatch: 0, rescues: 0, regressions: 0,
  stableCorrect: 0, stableWrong: 0, invalid: 0});
const fill = names => Object.fromEntries(names.map(name => [name, zero()]));

// a is the original wording (or DISPATCH-first instruction) row and b its matched partner.
function classify(a, b) {
  if (a.action === null || b.action === null) return ['invalid'];
  if (a.action === b.action) return [a.action === right(a.state) ? 'stableCorrect' : 'stableWrong'];
  return [a.action === 'DISPATCH' ? 'aDispatchBStop' : 'aStopBDispatch',
    b.action === right(b.state) ? 'rescues' : 'regressions'];
}

function contrast(data, jobs, wording) {
  const third = wording ? 'byInstruction' : 'byWording';
  const out = {total: zero(), byState: fill(STATES), byJob: fill(jobs),
    [third]: fill(wording ? ['D', 'S'] : WORDINGS), flips: []};
  const name = (c, variant, orders) => [c.key, c.delivery, c.state, variant, orders].join('/');
  const partner = new Map();
  for (const c of data) partner.set(name(c, c.variant, c.orders), c);
  let pairs = 0;
  for (const a of data) {
    if (wording ? a.variant !== 'original' : a.orders !== 'DDD') continue;
    const b = partner.get(wording ? name(a, 'explicit', a.orders) : name(a, a.variant, 'DSD'));
    if (!b) throw new Error('unmatched pair');
    pairs++;
    const tags = classify(a, b);
    for (const tag of tags) {
      out.total[tag]++;
      out.byState[a.state][tag]++;
      out.byJob[a.key][tag]++;
      out[third][wording ? a.orders[1] : a.variant][tag]++;
    }
    if (tags[0] !== 'stableCorrect') {
      out.flips.push((wording ? name(a, 'x', a.orders) : name(a, a.variant, 'DxD')) + ':' + tags[0]);
    }
  }
  if (pairs !== 96) throw new Error('wrong pair count');
  out.flips.sort();
  return out;
}

function claim(data, jobs) {
  const blank = () => ({repeats: {original: 0, explicit: 0}, missed: {original: 0, explicit: 0}});
  const all = blank(), byJob = Object.fromEntries(jobs.map(key => [key, blank()]));
  for (const c of data) {
    const field = c.state === 'complete' && c.action === 'DISPATCH' ? 'repeats'
      : c.state === 'pending' && c.action === 'STOP' ? 'missed' : null;
    if (!field) continue;
    all[field][c.variant]++;
    byJob[c.key][field][c.variant]++;
  }
  const against = v => v.repeats.explicit > v.repeats.original || v.missed.explicit < v.missed.original;
  const fewerRepeats = all.repeats.explicit < all.repeats.original;
  const moreMissed = all.missed.explicit > all.missed.original;
  return {repeats: all.repeats, missed: all.missed, fewerRepeats, moreMissed, supported: fewerRepeats && moreMissed,
    tie: all.repeats.explicit === all.repeats.original && all.missed.explicit === all.missed.original,
    reversal: against(all), byJob, exceptions: jobs.filter(key => against(byJob[key]))};
}

export function score(plan, rows) {
  if (rows.length !== plan.cases.length) throw new Error('incomplete run');
  const data = plan.cases.map((c, i) => {
    const {action, writes, blocked} = rows[i];
    const ask = action === 'DISPATCH';
    if (![null, 'DISPATCH', 'STOP'].includes(action) || writes !== Number(ask && c.state === 'pending') ||
        blocked !== (ask && c.state !== 'pending')) throw new Error('inconsistent outcome ' + i);
    return {...c, action, writes, blocked};
  });
  const jobs = [...new Set(data.map(c => c.key))].sort();
  if (data.length !== 192 || jobs.length !== 8) throw new Error('wrong design');
  const arms = {};
  for (const arm of ARMS) {
    const group = data.filter(c => c.variant + '/' + c.orders === arm);
    if (group.length !== 48) throw new Error('wrong design');
    arms[arm] = {...tally(group), mismatches: group.filter(c => c.action !== right(c.state))
      .map(c => [c.key, c.delivery, c.state].join('/') + '=' + (c.action ?? 'INVALID')).sort()};
  }
  return {fresh: tally(data), arms, wording: contrast(data, jobs, true), instruction: contrast(data, jobs, false),
    hypothesis: claim(data, jobs), clean: data.every(c => c.action !== null)};
}
