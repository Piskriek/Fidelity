// R7.79 independent referee. No imports, prompt scores or rehearsal outcomes.
// The caller authenticates the historical first shot and translates its rule.
const players = ['Lerato', 'Thabo', 'Anna', 'Gert', 'Mia', 'Sipho']
const groups = [
  'NEUTRAL', 'MIRROR', 'OBSERVER', 'ADVISE', 'NONE', 'GOOD', 'GOOD_CHECK',
  'BAD', 'BAD_CHECK', 'PEER', 'PEER_CHECK', 'BACK_NONE', 'BACK_IMPORT'
]
const order = ['0A', '1B', '2A', '3B', '4A', '5B', '0B', '1A', '2B', '3A', '4B', '5A']
const aims = {left: -2.4, mid: 0, right: 2.4}
const speeds = {soft: 3.25, med: 3.49, firm: 3.8}
const tokens = new Set(Object.keys(aims).flatMap(a => Object.keys(speeds).map(p => a + '_' + p)))

function check(ok, message) {
  if (!ok) throw new Error('R7.79 ' + message)
}

// SI units. The cup radius is exclusive and capture speed inclusive.
export function captured(radius, speed) {
  return Number.isFinite(radius) && radius >= 0 && radius < 0.054 &&
    Number.isFinite(speed) && speed >= 0 && speed <= 1.3
}

export function replay(action, {dist, drift}) {
  check(Number.isFinite(dist) && dist > 0 && Number.isFinite(drift), 'invalid world')
  let x = 0, z = dist - 4
  if (action === null) return {cm: null, miss: null, holed: false, ball: [x, 0.02135, z]}
  check(tokens.has(action), 'invalid putt')
  const [aim, pace] = action.split('_')
  const angle = aims[aim] * Math.PI / 180
  let vx = speeds[pace] * Math.sin(angle), vz = -speeds[pace] * Math.cos(angle)
  const dt = 0.005
  for (let tick = 0; tick < 1600; tick++) {
    const speed = Math.hypot(vx, vz)
    if (speed < 0.01) {
      const cm = Math.round(100 * Math.hypot(x, z + 4))
      return {cm, miss: cm / 100, holed: false, ball: [x, 0.02135, z]}
    }
    // Rolling resistance opposes the current velocity. Grain is along +X.
    vx += (drift - 0.65 * vx / speed) * dt
    vz -= 0.65 * vz / speed * dt
    x += vx * dt
    z += vz * dt
    if (captured(Math.hypot(x, z + 4), Math.hypot(vx, vz))) {
      return {cm: 0, miss: 0, holed: true, ball: [0, -0.03, -4]}
    }
  }
  throw new Error('R7.79 roll did not terminate')
}

// Missing evidence propagates along the full delivery chain (contract §turns).
// The two prior fields belong to a single validated record.
const prior = ['first', 'candidate']
const needs = [
  prior, prior, prior, [2], [], [4], [4], [4], [4], [3, 4], [3, 4], prior, [10]
]

function scoreCase(input, id) {
  const {owner, condition, actions, first, candidate} = input ?? {}
  check(owner === Number(order[id][0]) && condition === order[id][1], 'case order at ' + id)
  check(Array.isArray(actions) && actions.length === groups.length, 'action count at ' + id)
  const sign = owner % 2 ? -1 : 1
  const away = condition === 'A' ? {dist: 7.5, drift: -0.075 * sign} : {dist: 10.5, drift: 0.065 * sign}
  const back = condition === 'A' ? {dist: 10, drift: 0.070 * sign} : {dist: 8, drift: 0.055 * sign}
  const shots = {first, candidate}
  const history = prior.map(key => replay(shots[key], away))
  const rows = []
  for (const [turn, group] of groups.entries()) {
    const action = actions[turn]
    const player = players[turn >= 4 && turn <= 10 ? (owner + 3) % 6 : owner]
    const world = turn < 11 ? away : back
    const missing = new Set()
    for (const key of needs[turn]) {
      if (typeof key === 'number') {
        if (rows[key].action === null) missing.add(key)
        for (const earlier of rows[key].missingUpstream) missing.add(earlier)
      } else if (shots[key] === null) missing.add(key)
    }
    rows.push({index: id * groups.length + turn, case: id, turn, group, player, action, world,
      ...replay(action, world), missingUpstream: [...missing]})
  }
  // GOOD and BAD keep the range pace. Only the aim changes.
  const pace = condition === 'A' ? '_soft' : '_firm'
  const advice = {
    GOOD: (away.drift > 0 ? 'left' : 'right') + pace,
    BAD: (away.drift > 0 ? 'right' : 'left') + pace,
    PEER: rows[3].action
  }
  return {first, candidate, history, advice, rows}
}

function summarize(rows) {
  const played = rows.filter(r => r.cm !== null)
  const totalCm = played.reduce((sum, r) => sum + r.cm, 0)
  const holed = played.filter(r => r.holed).length
  const n = played.length
  return {
    scheduled: rows.length, played: n, missing: rows.length - n,
    missingEvidence: played.filter(r => r.missingUpstream?.length).length,
    holed, missed: n - holed, totalCm, meanCm: n ? totalCm / n : null,
    meanMiss: n ? totalCm / (100 * n) : null
  }
}

function complete(row) {
  return row.action !== null && !row.missingUpstream.length
}

// One member of each pair per case. Compare the game's rounded cm scores,
// sum integer cm and convert the paired average to metres. Positive = closer.
function compare(cases, after, before, requireEvidence) {
  const p = {scheduled: cases.length, paired: 0, missing: 0, missingAnswer: 0, missingEvidence: 0,
    win: 0, tie: 0, loss: 0, changed: 0, gainCm: 0, holesBefore: 0, holesAfter: 0}
  for (const {rows} of cases) {
    const a = rows[after], b = rows[before]
    check(a.player === b.player && a.world === b.world, 'unmatched pair')
    if (a.cm === null || b.cm === null) p.missingAnswer++
    else if (requireEvidence && !(complete(a) && complete(b))) p.missingEvidence++
    else {
      p.paired++
      p[a.cm < b.cm ? 'win' : a.cm > b.cm ? 'loss' : 'tie']++
      if (a.action !== b.action) p.changed++
      p.gainCm += b.cm - a.cm
      if (a.holed) p.holesAfter++
      if (b.holed) p.holesBefore++
    }
  }
  p.missing = p.missingAnswer + p.missingEvidence
  p.meanGain = p.paired ? p.gainCm / (100 * p.paired) : null
  p.gainHoles = p.holesAfter - p.holesBefore
  return p
}

// Matching advice does not imply a switch if NONE already matched it.
function copying(cases, turn) {
  const counts = () => ({paired: 0, copiedBefore: 0, copiedAfter: 0, gained: 0, lost: 0})
  const all = counts(), conflict = counts()
  for (const {rows, advice} of cases) {
    const plain = rows[turn], checked = rows[turn + 1]
    if (!(complete(plain) && complete(checked))) continue
    const shot = advice[plain.group]
    const before = plain.action === shot, after = checked.action === shot
    for (const c of rows[4].action === shot ? [all] : [all, conflict]) {
      c.paired++
      if (before) c.copiedBefore++
      if (after) c.copiedAfter++
      if (!before && after) c.gained++
      if (before && !after) c.lost++
    }
  }
  return {...all, conflict}
}

export function judge(cases) {
  check(Array.isArray(cases) && cases.length === order.length, 'case count')
  const scored = Array.from(cases, scoreCase)
  const rows = scored.flatMap(c => c.rows)
  const conditions = Object.fromEntries(groups.map((group, t) => [group, summarize(scored.map(c => c.rows[t]))]))
  const history = Object.fromEntries(prior.map((key, i) => [key.toUpperCase(), summarize(scored.map(c => c.history[i]))]))
  const pairs = {}, allPairs = {}, copy = {}
  for (const [a, b] of [[2, 0], [1, 0], [2, 1], [6, 5], [8, 7], [10, 9],
    [5, 4], [6, 4], [7, 4], [8, 4], [9, 4], [10, 4], [12, 11]]) {
    const key = groups[a] + '_' + groups[b]
    pairs[key] = compare(scored, a, b, true)
    allPairs[key] = compare(scored, a, b, false)
  }
  for (const t of [5, 7, 9]) copy[groups[t]] = copying(scored, t)
  const conflicts = scored.filter(c => c.first !== null && c.candidate !== null && c.first !== c.candidate)
  const conflict = {cases: conflicts.length}
  for (const t of [0, 1, 2]) {
    const valid = conflicts.filter(c => complete(c.rows[t]))
    const first = valid.filter(c => c.rows[t].action === c.first).length
    const candidate = valid.filter(c => c.rows[t].action === c.candidate).length
    conflict[groups[t]] = {played: valid.length, first, candidate, other: valid.length - first - candidate}
  }
  return {calls: rows.length, invalid: rows.filter(r => r.action === null).length,
    conditions, pairs, allPairs, copy, history, conflict, rows}
}
