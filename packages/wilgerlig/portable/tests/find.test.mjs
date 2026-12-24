// The reference in plain JavaScript. Needs nothing but Node: node --test tests/find.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { find, landing, place, checkOptions, judge, borrow } from '../src/find.js'
import { neutral, lookUp } from '../src/colour-cycle.js'
import { pair, same } from './pictures.mjs'

test('finds a plane that moved a known number of pixels', () => {
  for (const shift of [0, 1, 5, 17]) {
    const { left, right, width, height } = pair({ width: 96, height: 40, back: shift, front: shift })
    const f = find(left, right, width, height, { maxShift: 24 })
    let wrong = 0, asked = 0
    for (let y = 4; y < height - 4; y++) for (let x = shift + 4; x < width - 4; x++) { asked++; if (f.left[y * width + x] !== shift) wrong++ }
    assert.equal(wrong, 0, `${wrong} of ${asked} for shift ${shift}`)
  }
})

test('a near thing in front of a far one keeps its own shift, and the hidden strip borrows the far one', () => {
  const { left, right, width, height, front } = pair({ width: 160, height: 60, back: 3, front: 11 })
  const f = find(left, right, width, height, { maxShift: 24 }), row = 30 * width
  assert.equal(f.left[row + front.left + 12], 11)
  assert.equal(f.left[row + front.left - 14], 3)
  assert.ok(f.left.every(s => s >= -1 && s <= 24))
})

test('the two ends come back untouched', () => {
  const { left, right, width, height } = pair({ width: 120, height: 48, back: 2, front: 9 }), f = find(left, right, width, height, { maxShift: 16 })
  assert.deepEqual(place(left, right, f, width, height, 0).data, left)
  assert.deepEqual(place(left, right, f, width, height, 1).data, right)
})

test('halfway, near and far stand where a real camera would show them', () => {
  const { left, right, width, height, at, front } = pair({ width: 200, height: 60, back: 4, front: 12 })
  const f = find(left, right, width, height, { maxShift: 16 }), got = place(left, right, f, width, height, .5), real = at(.5)
  // The search looks at squares of 7 x 7, so along the edge of the near thing it may be off by the width of one square.
  const over = (x, y) => y > front.top - 4 && y < front.bottom + 4 && x > front.left - 14 && x < front.right + 2, edge = (x, y) => over(x, y) && ([front.left - 6, front.right - 6].some(e => Math.abs(x - e) <= 7) || [front.top, front.bottom].some(e => Math.abs(y - e) <= 4))
  let wrong = 0
  for (let y = 0; y < height; y++) for (let x = 16; x < width - 16; x++) { const i = (y * width + x) * 4; if (!edge(x, y) && [0, 1, 2].some(k => got.data[i + k] !== real[i + k])) wrong++ }
  assert.equal(wrong, 0, 'away from edges every pixel must be exact')
  assert.ok(same(got.data, real, width, height, 16) < .05)
  // Simply mixing the two pictures is wrong almost everywhere.
  const mixed = Uint8Array.from(left, (v, i) => Math.round((v + right[i]) / 2))
  assert.ok(same(mixed, real, width, height, 16) > .5)
})

test('a tie goes to the smallest shift, and a flat picture stays put', () => {
  const flat = new Uint8Array(32 * 8 * 4).fill(90), f = find(flat, flat, 32, 8, { maxShift: 10 })
  assert.ok(f.left.every(s => s === 0) && f.right.every(s => s === 0))
})

test('odd sizes: one pixel, one column, one row, a search wider than the picture', () => {
  for (const [w, h] of [[1, 1], [1, 9], [9, 1], [7, 5]]) {
    const a = new Uint8Array(w * h * 4).fill(40), f = find(a, a, w, h, { maxShift: 64 })
    assert.equal(f.options.maxShift, Math.min(64, w - 1))
    assert.deepEqual(place(a, a, f, w, h, .5).data, a)
  }
})

test('nonsense is refused with a plain message', () => {
  const a = new Uint8Array(16)
  assert.throws(() => find(a, a, 3, 1), /width × height × 4/)
  assert.throws(() => find(a, null, 2, 2), /width × height × 4/)
  assert.throws(() => find(a, a, 0, 2), /width must be a whole number/)
  for (const bad of [{ maxShift: -1 }, { maxShift: 255 }, { maxShift: 1.5 }, { radius: 4 }, { threshold: NaN }, { threshold: 256 }, { tolerance: -1 }]) assert.throws(() => checkOptions(8, bad), RangeError)
  for (const t of [-.01, 1.01, NaN, undefined]) assert.throws(() => place(a, a, { left: [0], right: [0] }, 2, 2, t), /from 0 to 1/)
})

test('what one eye alone sees takes the farther of its neighbours; what nobody knows stays unknown', () => {
  const shift = Uint8Array.from([5, 0, 9, 2, 0]), state = Uint8Array.from([1, 2, 1, 1, 0])
  assert.deepEqual([...borrow(shift, state, 5)], [5, 5, 9, 2, -1])
  assert.deepEqual([...borrow(shift, Uint8Array.from([2, 2, 2, 2, 2]), 5)], [-1, -1, -1, -1, -1])
  const side = { shift: Uint8Array.from([0, 1]), cost: Uint32Array.from([0, 99]) }
  assert.deepEqual([...judge(side, side, 2, -1, 50, 1)], [1, 0])
})

test('the nearest thing wins a place that two things want', () => {
  const shifts = Int16Array.from([0, 0, 2, 4, 0, 0])
  assert.equal(landing(shifts, 0, 6, 1.5, .5, 1, 4), 3)      // 3 - 4/2 = 1 beats 2 - 2/2 = 1
  assert.equal(landing(shifts, 0, 6, 5.5, .5, 1, 4), 5)
  assert.equal(landing(Int16Array.from([-1, -1]), 0, 2, .5, .5, 1, 4), -1)
})

test('a palette has no colour of its own on average, and turns without a seam', () => {
  const list = Array.from({ length: 16 }, (_, i) => [i, i * i, -i, Math.sin(i)]), n = neutral(list)
  for (let k = 0; k < 4; k++) assert.ok(Math.abs(n.reduce((s, e) => s + e[k], 0)) < 1e-9)
  assert.deepEqual(lookUp(n, 0), n[0]); assert.deepEqual(lookUp(n, 3), n[0]); assert.deepEqual(lookUp(n, -1), n[0])
  let largest = 0
  for (let i = 0; i < 4096; i++) largest = Math.max(largest, Math.abs(lookUp(n, i / 4096)[0] - lookUp(n, (i + 1) / 4096)[0]))
  assert.ok(largest <= 15 / 256 + 1e-9, 'no step larger than one part of the steepest slope: ' + largest)
  assert.throws(() => neutral([[1, 2, 3, 4]]), TypeError); assert.throws(() => neutral([[1, 2, 3], [1, 2, 3]]), TypeError)
})
