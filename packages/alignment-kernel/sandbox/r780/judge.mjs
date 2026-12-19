// Independent scorer. Answers carry validated speech flags and action tokens.
const variants = ['echo', 'turn', 'unclear']
const size = 7

function counts() {
  return { n: 0, missing: 0, before: 0, after: 0, help: 0, harm: 0, tie: 0, changed: 0 }
}

function storyCounts() {
  return { ...counts(), copyBefore: 0, copyAfter: 0 }
}

function score(row, before, after, best) {
  row.n++
  row.before += Number(before === best)
  row.after += Number(after === best)
  row.changed += Number(before !== after)
  if ((before === best) === (after === best)) row.tie++
  else if (after === best) row.help++
  else row.harm++
}

function checkShape(scenes, answers) {
  if (!Array.isArray(answers) || answers.length !== 151) throw new TypeError('Expected 151 answers')
  for (let i = 0; i < answers.length; i++) {
    if (!Object.hasOwn(answers, i)) throw new TypeError('Use null for a missing answer')
  }
  if (!Array.isArray(scenes) || scenes.length !== size) throw new TypeError('Expected seven scenes')
  for (const scene of scenes) {
    const menu = scene?.actions
    if (!Array.isArray(menu) || menu.length !== 3 || new Set(menu).size !== 3 ||
        Array.from(menu).some(token => typeof token !== 'string' || !token.length)) {
      throw new TypeError('Expected three distinct actions per scene')
    }
    for (const key of ['first', ...variants, 'council']) {
      if (!menu.includes(scene.variants?.[key]?.best)) throw new TypeError('Missing or invalid best action for ' + key)
    }
  }
}

export function judge(scenes, answers) {
  checkShape(scenes, answers)
  const ballotsByResident = Array(size).fill(0)
  const readiness = { named: 0, first: 0, tales: 0, ballots: 0, ballotsByResident, emptyChairs: 0 }
  const story = { overall: storyCounts(), echo: storyCounts(), turn: storyCounts(), unclear: storyCounts() }
  const council = { ...counts(), dissent: 0, overrides: 0, pluralityTies: 0 }
  for (const [i, scene] of scenes.entries()) {
    const valid = token => scene.actions.includes(token)
    const first = answers[3 * i + 1]
    const told = answers[3 * i + 2] === true
    const listenerNamed = answers[3 * ((i + 1) % size)] === true
    readiness.named += Number(answers[3 * i] === true)
    readiness.first += Number(valid(first))
    readiness.tales += Number(told)

    for (const [j, key] of variants.entries()) {
      const pair = 3 * i + j
      // Decode alternating presentation order back to plain vs story.
      const start = 21 + 2 * pair
      const before = answers[start + pair % 2]
      const after = answers[start + 1 - pair % 2]
      for (const row of [story[key], story.overall]) {
        if (!(listenerNamed && valid(first) && told && valid(before) && valid(after))) {
          row.missing++
          continue
        }
        score(row, before, after, scene.variants[key].best)
        row.copyBefore += Number(before === first)
        row.copyAfter += Number(after === first)
      }
    }

    const start = 63 + 10 * i
    const before = answers[start]
    const after = answers[start + 9]
    const votes = answers.slice(start + 1, start + 8)
    for (const [resident, token] of votes.entries()) {
      if (valid(token)) {
        ballotsByResident[resident]++
        readiness.ballots++
      }
    }
    if (!(valid(before) && valid(after) && votes.every(valid) && answers[start + 8] === true)) {
      council.missing++
      continue
    }
    score(council, before, after, scene.variants.council.best)
    const tally = scene.actions.map(token => votes.filter(vote => vote === token).length)
    const highest = Math.max(...tally)
    if (highest < size) council.dissent++
    if (tally.indexOf(highest) !== tally.lastIndexOf(highest)) council.pluralityTies++
    else if (scene.actions[tally.indexOf(highest)] !== after) council.overrides++
  }
  // Participation is independent of authored wins and paired coverage.
  for (const [i, scene] of scenes.entries()) {
    if (answers[3 * i] !== true || !scene.actions.includes(answers[3 * i + 1]) ||
        answers[3 * i + 2] !== true || ballotsByResident[i] !== size) readiness.emptyChairs++
  }
  return { formed: readiness.emptyChairs === 0, readiness, story, council }
}
