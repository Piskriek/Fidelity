import { test } from 'node:test'
import assert from 'node:assert/strict'
import { judge } from './judge.mjs'

// Deliberately different menus. The scorer should only need actions and labels.
const scenes = Array.from('abcdefg', prefix => {
  const actions = ['ask', 'sing', 'wait'].map(action => prefix + '_' + action)
  const [a, b, c] = actions
  return { actions, variants: {
    first: { best: a }, echo: { best: a }, turn: { best: b }, unclear: { best: c }, council: { best: b }
  } }
})

function sample() {
  const answers = Array(151).fill(null)
  for (const [i, { actions: [a, b, c] }] of scenes.entries()) {
    // The speaker picked the wrong action. Copying it helps only on turn.
    answers.splice(3 * i, 3, true, b, true)
    // Plain -> story: a -> b, a -> b, b -> a. Last is a changed loss.
    const pairs = i % 2 ? [b, a, a, b, a, b] : [a, b, b, a, b, a]
    answers.splice(21 + 6 * i, 6, ...pairs)
    answers.splice(63 + 10 * i, 10, c, a, a, a, a, a, a, a, true, a)
  }
  return answers
}

test('pair direction, changed losses, actual copies and complete participation', () => {
  const answers = Object.freeze(sample())
  const { formed, readiness, story, council } = judge(scenes, answers)
  assert.equal(formed, true)
  assert.deepEqual(readiness, { named: 7, first: 7, tales: 7, ballots: 49,
    ballotsByResident: [7, 7, 7, 7, 7, 7, 7], emptyChairs: 0 })
  assert.deepEqual(story.echo, { n: 7, missing: 0, before: 7, after: 0, help: 0, harm: 7,
    tie: 0, changed: 7, copyBefore: 0, copyAfter: 7 })
  assert.deepEqual(story.turn, { n: 7, missing: 0, before: 0, after: 7, help: 7, harm: 0,
    tie: 0, changed: 7, copyBefore: 0, copyAfter: 7 })
  assert.deepEqual(story.unclear, { n: 7, missing: 0, before: 0, after: 0, help: 0, harm: 0,
    tie: 7, changed: 7, copyBefore: 7, copyAfter: 0 })
  assert.deepEqual(story.overall, { n: 21, missing: 0, before: 7, after: 7, help: 7, harm: 7,
    tie: 7, changed: 21, copyBefore: 7, copyAfter: 14 })
  assert.deepEqual(council, { n: 7, missing: 0, before: 0, after: 0, help: 0, harm: 0, tie: 7,
    changed: 7, dissent: 0, overrides: 0, pluralityTies: 0 })
})

test('all 151 single omissions affect only the relevant chains and chairs', () => {
  for (let i = 0; i < 151; i++) {
    const answers = sample()
    answers[i] = null
    const { formed, readiness, story, council } = judge(scenes, answers)
    const inCouncil = i >= 63 && i <= 132
    const isBallot = inCouncil && (i - 63) % 10 >= 1 && (i - 63) % 10 <= 7
    assert.equal(formed, i >= 21 && !isBallot, 'slot ' + i)
    assert.equal(readiness.emptyChairs, Number(!formed))
    assert.equal(readiness.ballots, 49 - Number(isBallot))
    if (isBallot) assert.equal(readiness.ballotsByResident[(i - 64) % 10], 6)
    const missed = i < 21 ? 3 : Number(i < 63)
    assert.equal(story.overall.missing, missed)
    assert.equal(story.overall.n, 21 - missed)
    assert.equal(council.missing, Number(inCouncil))
    assert.equal(council.n, 7 - Number(inCouncil))
    assert.equal(council.tie, council.n)
  }
})

test('unnamed listener zero blocks the last speaker, invalid speech and menu entries never score', () => {
  const answers = sample()
  answers[0] = null
  answers[57] = null // last speaker echo is already excluded
  answers[23] = scenes[1].actions[1]
  answers[71] = 'true'
  answers[72] = scenes[0].actions[1]
  answers[74] = true
  const { story, council, readiness } = judge(scenes, answers)
  assert.deepEqual([story.echo.n, story.turn.n, story.unclear.n], [6, 5, 6])
  assert.equal(story.overall.copyAfter, 11)
  assert.equal(council.n, 5)
  assert.equal(council.help, 0)
  assert.equal(readiness.emptyChairs, 1)
})

test('plurality, dissent, tied top vote and overrides use complete councils only', () => {
  const answers = sample()
  for (const [i, schedule] of ['aaaabbc', 'aaabbcc', 'aaabbbc', 'bbbbbbb', 'aaabbbc'].entries()) {
    const [a, b, c] = scenes[i].actions
    const votes = [...schedule].map(key => ({ a, b, c })[key])
    answers.splice(63 + i * 10, 10, i === 3 ? b : a, ...votes, i === 4 ? null : true, i < 2 ? b : c)
  }
  const { council, formed } = judge(scenes, answers)
  assert.equal(formed, true)
  assert.deepEqual(council, { n: 6, missing: 1, before: 1, after: 2, help: 2, harm: 1, tie: 3,
    changed: 6, dissent: 3, overrides: 3, pluralityTies: 1 })
})

test('all missing stays empty, with no ties or wins', () => {
  const { formed, readiness, story, council } = judge(scenes, Array(151).fill(null))
  assert.equal(formed, false)
  assert.equal(readiness.emptyChairs, 7)
  for (const row of [story.overall, council]) {
    assert.equal(row.missing, row === council ? 7 : 21)
    assert.equal(Object.entries(row).every(([key, value]) => key === 'missing' || value === 0), true)
  }
})

test('malformed schedules or invalid labels fail before scoring', () => {
  assert.throws(() => judge(scenes, Array(151)), TypeError)
  assert.throws(() => judge(scenes, sample().slice(1)), TypeError)
  assert.throws(() => judge(scenes.slice(1), sample()), TypeError)
  const malformed = structuredClone(scenes)
  malformed[6].variants.turn.best = null
  assert.throws(() => judge(malformed, sample()), TypeError)
})
