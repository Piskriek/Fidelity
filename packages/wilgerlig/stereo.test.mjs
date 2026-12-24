import test from 'node:test'
import assert from 'node:assert/strict'
import vm from 'node:vm'
import { prepareStereo } from './stereo.mjs'

const row = (...values) => Uint8Array.from(values.flatMap(v => [v, v, v, 255]))

test('a translated detail lands halfway instead of producing two ghosts', () => {
  const l = row(0,0,0,0,240,0,0), r = row(0,0,240,0,0,0,0)
  const kit = prepareStereo(7, 1, l, r, { radius: 0, maxDisparity: 2, tolerance: 0 })
  assert.deepEqual(kit.frame(.5).data, row(0,0,0,240,0,0,0))
  assert.deepEqual(kit.frame(0).data, l)
  assert.deepEqual(kit.frame(1).data, r)
})

test('occluded and unmatched pixels preserve the nearer depth', () => {
  const l = Uint8Array.of(255,255,255,2), r = Uint8Array.of(0,0,0,211)
  const kit = prepareStereo(1, 1, l, r)
  const out = new Uint8ClampedArray(4)
  const result = kit.frame(.38, out)
  assert.equal(result.data, out)
  assert.equal(result.holes, 1)
  assert.deepEqual([...out], [128,128,128,211])
  assert.equal(prepareStereo(1,1,l,r,{threshold:255}).frame(.5).holes, 0)
})

test('snapshots and reusable outputs stay independent across realms', () => {
  const l = vm.runInNewContext('new Uint8Array([9,10,11,1])')
  const kit = prepareStereo(1, 1, l, row(0))
  l.fill(0)
  class Trap extends Uint8Array { set(source) { source.fill(1) } }
  kit.frame(0, new Trap(4))
  kit.frame(0, l)
  assert.deepEqual([...l], [9,10,11,1])
})

test('identity pair is stable at off-grid positions with borders', () => {
  const data = Uint8Array.from({length: 12 * 4}, (_, i) => i * 33)
  const kit = prepareStereo(4,3,data,data)
  for (const t of [.371,.5,.99]) assert.deepEqual(kit.frame(t), {data, holes:0})
})

test('reject invalid input before processing', () => {
  const a = row(1)
  for (const o of [null, 3, {radius:-1}, {maxDisparity:32768}, {threshold:NaN}, {tolerance:.5}])
    assert.throws(() => prepareStereo(1,1,a,a,o))
  for (const w of [0, 1.1, Infinity, NaN, 2]) assert.throws(() => prepareStereo(w,1,a,a))
  const kit = prepareStereo(1,1,a,a)
  for (const t of [NaN, Infinity, -.01, 1.01]) assert.throws(() => kit.frame(t))
  assert.throws(() => kit.frame(.5, new Uint16Array(4)))
})
