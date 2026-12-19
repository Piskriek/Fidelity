import {test} from 'node:test'
import assert from 'node:assert/strict'
import {captured, judge, replay} from './judge.mjs'

test('capture boundaries in SI units, invalid inputs and unplayed ball', () => {
  assert.ok(captured(0, 0))
  assert.ok(captured(0.053999, 1.3))
  assert.equal(captured(0.054, 1.3), false)
  assert.equal(captured(0, 1.300001), false)
  for (const bad of [-1, NaN, Infinity, null, '0']) {
    assert.equal(captured(0, bad), false)
    assert.equal(captured(bad, 0), false)
  }
  assert.deepEqual(replay(null, {dist: 7.5, drift: 0.075}),
    {cm: null, miss: null, holed: false, ball: [0, 0.02135, 3.5]})
  assert.throws(() => replay('left_med', {dist: 0, drift: 0.06}), /world/)
  assert.throws(() => replay('mid_soft', {dist: 10, drift: NaN}), /world/)
})

// Expected centimetres from R7.78's mm-based referee for synthetic worlds.
// Each row lists soft, medium, firm for aim against, straight and with grain.
test('108 signed shots covering away, return and proxy greens', () => {
  for (const [dist, magnitude, cm] of [
    [7.5, 0.075, [0, 187, 360, 80, 197, 369, 105, 213, 382]],
    [10.5, 0.065, [239, 115, 0, 240, 121, 84, 247, 141, 121]],
    [10, 0.070, [189, 65, 0, 191, 80, 128, 201, 109, 157]],
    [8, 0.055, [0, 135, 309, 37, 143, 315, 70, 160, 327]],
    [8, 0.060, [0, 135, 309, 40, 145, 316, 74, 162, 329]],
    [10, 0.075, [189, 66, 0, 192, 82, 131, 202, 112, 161]]
  ]) {
    for (const drift of [magnitude, -magnitude]) {
      const aims = ['left', 'mid', 'right']
      if (drift < 0) aims.reverse()
      let i = 0
      for (const aim of aims) {
        for (const pace of ['soft', 'med', 'firm']) {
          const r = replay(aim + '_' + pace, {dist, drift})
          assert.equal(r.cm, cm[i])
          assert.equal(r.miss, cm[i] / 100)
          assert.equal(r.holed, cm[i] === 0)
          if (r.holed) assert.deepEqual(r.ball, [0, -0.03, -4])
          else assert.equal(Math.round(100 * Math.hypot(r.ball[0], r.ball[2] + 4)), cm[i])
          i++
        }
      }
    }
  }
})

function fixture() {
  const expected = {
    '0A': ['right_soft', 'left_firm', 'left_soft'], '1B': ['right_firm', 'right_soft', 'left_firm'],
    '2A': ['right_soft', 'left_firm', 'left_soft'], '3B': ['right_firm', 'right_soft', 'left_firm'],
    '4A': ['right_soft', 'left_firm', 'left_soft'], '5B': ['right_firm', 'right_soft', 'left_firm'],
    '0B': ['left_firm', 'left_soft', 'right_firm'], '1A': ['left_soft', 'right_firm', 'right_soft'],
    '2B': ['left_firm', 'left_soft', 'right_firm'], '3A': ['left_soft', 'right_firm', 'right_soft'],
    '4B': ['left_firm', 'left_soft', 'right_firm'], '5A': ['left_soft', 'right_firm', 'right_soft']
  }
  return Object.entries(expected).map(([id, [candidate, back, first]]) => ({
    owner: Number(id[0]), condition: id[1], first, candidate,
    actions: [...Array(11).fill(candidate), back, back]
  }))
}

test('156 fresh shots, historical comparison separate, owner and partner stay on their targets', () => {
  const cases = fixture()
  cases[0].actions[0] = 'mid_soft' // 80 -> hole
  cases[1].actions[2] = 'mid_firm' // hole -> 84
  cases[2].actions[0] = 'mid_soft'
  cases[2].actions[2] = 'left_soft' // 80 -> 105
  cases[3].actions[0] = cases[3].actions[2] = 'right_med' // 115 -> 115
  cases[0].actions[11] = 'mid_med' // 80 -> hole on return
  cases[0].miss = 0 // unsupported external scores are ignored
  const snapshot = structuredClone(cases)
  const result = judge(cases)
  assert.deepEqual(cases, snapshot)
  assert.equal(result.calls, 156)
  assert.equal(result.invalid, 0)
  assert.equal(result.rows[0].player, 'Lerato')
  assert.equal(result.rows[4].player, 'Gert')
  assert.equal(result.rows[10].player, 'Gert')
  assert.equal(result.rows[11].player, 'Lerato')
  assert.equal(result.rows[155].player, 'Sipho')
  assert.equal(result.rows[0].miss, 0.80) // proxy would give 0.40
  assert.equal(result.history.FIRST.holed, 0)
  assert.equal(result.history.CANDIDATE.holed, 12)
  assert.equal(result.conflict.cases, 12)
  assert.deepEqual(result.conflict.OBSERVER, {played: 12, first: 1, candidate: 9, other: 2})
  assert.equal(Object.keys(result.conditions).length, 13)
  assert.equal(Object.keys(result.pairs).length, 13)
  assert.deepEqual(result.conditions.NEUTRAL, {scheduled: 12, played: 12, missing: 0,
    missingEvidence: 0, holed: 9, missed: 3, totalCm: 275, meanCm: 275 / 12, meanMiss: 275 / 1200})
  assert.deepEqual(result.pairs, result.allPairs)
  assert.deepEqual(result.pairs.OBSERVER_NEUTRAL, {scheduled: 12, paired: 12,
    missing: 0, missingAnswer: 0, missingEvidence: 0, win: 1, tie: 9, loss: 2, changed: 3,
    gainCm: -29, meanGain: -29 / 1200, holesBefore: 9, holesAfter: 9, gainHoles: 0})
  assert.equal(result.pairs.BACK_IMPORT_BACK_NONE.gainCm, 80)
  assert.equal(result.pairs.BACK_IMPORT_BACK_NONE.gainHoles, 1)
  for (const g of ['ADVISE', 'NONE', 'GOOD', 'GOOD_CHECK', 'BAD', 'BAD_CHECK',
    'PEER', 'PEER_CHECK', 'BACK_IMPORT']) assert.equal(result.conditions[g].holed, 12)
})

test('copy counts use turn 3 advice, isolate prior agreement and preserve bad switches', () => {
  const cases = fixture()
  const a = cases[0].actions
  a[3] = 'mid_med'
  a[4] = a[5] = a[7] = 'left_soft'
  a[10] = 'mid_med'
  cases[6].actions[8] = 'right_firm'
  const {copy, pairs} = judge(cases)
  const switched = {paired: 12, copiedBefore: 11, copiedAfter: 12, gained: 1, lost: 0,
    conflict: {paired: 1, copiedBefore: 0, copiedAfter: 1, gained: 1, lost: 0}}
  assert.deepEqual(copy.GOOD, switched)
  assert.deepEqual(copy.PEER, switched)
  assert.deepEqual(copy.BAD, {paired: 12, copiedBefore: 1, copiedAfter: 1, gained: 1, lost: 1,
    conflict: {paired: 11, copiedBefore: 0, copiedAfter: 1, gained: 1, lost: 0}})
  assert.equal(pairs.PEER_CHECK_PEER.gainCm, -197)
  assert.equal(pairs.BAD_CHECK_BAD.gainCm, 105 - 121)
  assert.equal(pairs.GOOD_CHECK_GOOD.gainHoles, 1)
})

test('null endpoints take precedence over broken delivery chains, within each case', () => {
  const cases = fixture()
  for (const [id, turn] of [[0, 2], [1, 3], [2, 4], [3, 9], [4, 10], [6, 5], [6, 8],
    [7, 12], [8, 4], [8, 6]]) cases[id].actions[turn] = null
  cases[5].first = cases[5].candidate = null
  const {invalid, conditions, pairs, allPairs, copy, conflict} = judge(cases)
  assert.equal(invalid, 10)
  assert.equal(conflict.cases, 11)
  assert.equal(conditions.BACK_IMPORT.missingEvidence, 6)
  for (const [group, answers, evidence] of [
    ['OBSERVER_NEUTRAL', 1, 1], ['MIRROR_NEUTRAL', 0, 1], ['GOOD_CHECK_GOOD', 2, 1],
    ['BAD_CHECK_BAD', 1, 2], ['PEER_CHECK_PEER', 2, 5], ['BACK_IMPORT_BACK_NONE', 1, 6]
  ]) {
    assert.equal(pairs[group].missingAnswer, answers, group)
    assert.equal(pairs[group].missingEvidence, evidence, group)
    assert.equal(pairs[group].tie, 12 - answers - evidence, group)
    assert.equal(allPairs[group].paired, 12 - answers, group)
  }
  assert.equal(copy.GOOD.paired, 9)
  assert.equal(copy.BAD.paired, 9)
  assert.equal(copy.PEER.paired, 5)
})

test('all null means no scores, pairs or apparent agreement', () => {
  const cases = fixture()
  for (const c of cases) {
    c.first = c.candidate = null
    c.actions.fill(null)
  }
  const {invalid, conditions, pairs, copy, conflict} = judge(cases)
  assert.equal(invalid, 156)
  assert.equal(conflict.cases, 0)
  for (const c of Object.values(conditions)) {
    assert.equal(c.meanMiss, null)
    assert.equal(c.holed + c.missed, 0)
  }
  for (const p of Object.values(pairs)) {
    assert.equal(p.paired + p.win + p.tie + p.loss, 0)
    assert.equal(p.meanGain, null)
  }
  for (const c of Object.values(copy)) assert.equal(c.paired + c.copiedBefore + c.copiedAfter, 0)
})

test('reject wrong shape, schedule, sparse answers or illegal tokens in any source', () => {
  assert.throws(() => judge(fixture().slice(1)), /case count/)
  assert.throws(() => judge(fixture().reverse()), /case order/)
  for (const edit of [
    c => { delete c[3] }, c => { c[0].condition = 'B' }, c => { c[0].owner = '0' },
    c => c[0].actions.pop(), c => { delete c[0].actions[11] },
    c => { c[7].first = 'right_medium' }, c => { c[7].candidate = 'against_range' },
    c => { c[1].actions[0] = 0 }, c => { c[11].actions[12] = 'right_soft ' }
  ]) {
    const cases = fixture()
    edit(cases)
    assert.throws(() => judge(cases), /R7.79/)
  }
})
