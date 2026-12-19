// Offline R7.67 replay. B is already exposed and is for diagnosis only.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {codes,rmse} from '../materials/field.mjs'
import {sum} from '../materials/practice.mjs'
import {build,names,views} from '../materials/r767/protocol.mjs'
import {calculate} from '../materials/r767/results.mjs'

const read = file => readFileSync(new URL('../materials/r767/'+file, import.meta.url),'utf8')
const digest = data => sum(JSON.stringify(data)+'\n')
const verified = JSON.parse(read('verified.json'))
const pin = JSON.parse(read('commitment.json'))
for (const file of ['sources.json','metric.mjs','protocol.mjs'])
  assert.equal(sum(read(file).replaceAll('\r\n','\n')),pin[file],file)
const evidence = JSON.parse(read('evidence.json'))
assert.equal(digest(evidence),verified.evidence)
const sites = build(evidence.practice)
const result = calculate(evidence,sites) // Checks practice, sites, donors and receipt.
assert.equal(digest(result),verified.results)
assert.deepEqual(result.gate.failures,['turn','zoom'])
assert.equal(new Set(names).size,24)
assert.equal(new Set(codes).size,64)

function errors(table,target) {
  assert.equal(target.length,18)
  return Object.fromEntries(codes.map(code => [code,rmse(table[code],target)]))
}
function minimum(scores) {
  const lowest = Math.min(...Object.values(scores))
  const winners = codes.filter(code => scores[code] === lowest)
  assert.equal(winners.length,1,'ambiguous recipe minimum')
  return winners[0]
}

const windows = names.map(name => {
  const {target,table} = sites[name]
  assert.deepEqual(Object.keys(table),codes)
  const A = errors(table,target)
  const minA = minimum(A)
  const B = errors(table,evidence.held[name].v2)
  const bestB = minimum(B)
  const pairs = result.rows.filter(r => r.subject+'-'+r.view === name)
  assert.deepEqual(pairs.map(r => r.seed),[0,1])
  for (const {values} of pairs) {
    assert.equal(values.numeric.code,minA)
    for (const {code,fit,transfer} of [values.numeric,values.lesson,values.plain]) {
      assert.equal(fit,A[code])
      assert.equal(transfer,B[code])
      assert.ok(transfer >= B[bestB])
    }
  }
  return {name,view:pairs[0].view,pairs,minA,bestB,numeric:B[minA],floor:B[bestB]}
})

const fmt = x => x.toFixed(6)
console.log('R7.67 V2 RMSE on B, lower is better. Floor = retrospective best of 64 A-palette recipes.')
console.log('window  minA B(minA)  bestB floor  lesson0 B(lesson0)  lesson1 B(lesson1)')
for (const {name,minA,numeric,bestB,floor,pairs} of windows)
  console.log(name,minA,fmt(numeric),bestB,fmt(floor),...pairs.flatMap(({values:{lesson:l}}) => [l.code,fmt(l.transfer)]))

// Every subject contributes four windows with two matched seeds each.
console.log('view  plain lesson minA floor  lesson-minus-plain lesson-minus-floor minA-minus-floor')
for (const view of [...views,'all']) {
  const subset = windows.filter(w => view === 'all' || w.view === view)
  assert.equal(subset.length,view === 'all' ? 24 : 6)
  const floor = subset.reduce((total,w) => total+w.floor,0)/subset.length
  const group = view === 'all' ? result.all : result.byView[view]
  const [p,l,a] = [group.plain,group.lesson,group.numeric].map(v => v.transfer)
  console.log(view,...[p,l,a,floor,l-p,l-floor,a-floor].map(fmt))
}
console.log('Different codes (minA vs bestB) per window',windows.filter(w => w.minA !== w.bestB).length,'of 24')
for (const key of ['minA','bestB']) {
  const n = windows.reduce((total,w) => total+w.pairs.filter(r => r.values.lesson.code !== w[key]).length,0)
  console.log('Different codes (lesson vs '+key+') per seed pair',n,'of 48')
}
console.log('Failed views, differing selections only. Positive B delta hurts lesson.')
console.log('window seed first lesson plain  lesson-minus-plain(A) lesson-minus-plain(B)')
for (const {name,view,pairs} of windows) if (result.gate.failures.includes(view))
  for (const {seed,values:{first,lesson,plain}} of pairs) if (lesson.code !== plain.code)
    console.log(name,seed,first.code,lesson.code,plain.code,fmt(lesson.fit-plain.fit),fmt(lesson.transfer-plain.transfer))
console.log('Retained choices cannot reveal rejected proposals or causes. Confirmation requires fresh sources.')
