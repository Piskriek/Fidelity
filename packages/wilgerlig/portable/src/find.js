// Find and place ("Soek en plaas"), in plain JavaScript.
//
// Two pictures, taken a short way apart with the camera looking the same way. FIND: how many pixels did
// each point move from the one picture to the other? PLACE: put every point where it belongs in between.
//
// This is the CPU reference for find-gl.js and far-layer.js.
// The method is that of the first Wilgerlig (block matching in both directions, then a check that both
// directions agree); the row-by-row bookkeeping follows ../stereo.mjs.

/** Weights for red, green and blue. They add up to 1000, so brightness runs from 0 to 255000. */
export const LUMA = [299, 587, 114]
/** The largest window (2 * radius + 1 squared) whose worst cost still fits in 24 bits, and so in a float. */
export const MAX_RADIUS = 3

function whole(name, v, lo, hi) {
  if (!Number.isSafeInteger(v) || v < lo || v > hi) throw new RangeError(`${name} must be a whole number from ${lo} to ${hi}`)
}

export function checkOptions(width, options = {}) {
  const { maxShift = 64, radius = 3, threshold = 30, tolerance = 1 } = options
  whole('maxShift', maxShift, 0, 254)
  whole('radius', radius, 0, MAX_RADIUS)
  whole('tolerance', tolerance, 0, 254)
  if (!Number.isFinite(threshold) || threshold < 0 || threshold > 255) throw new RangeError('threshold must lie from 0 to 255')
  const cells = (2 * radius + 1) ** 2
  return { maxShift: Math.min(maxShift, width - 1), radius, tolerance, threshold, limit: Math.floor(threshold * cells * 1000) }
}

export function luminance(rgba) {
  const out = new Uint32Array(rgba.length / 4)
  for (let i = 0, p = 0; i < out.length; i++, p += 4) out[i] = LUMA[0] * rgba[p] + LUMA[1] * rgba[p + 1] + LUMA[2] * rgba[p + 2]
  return out
}

/** For every pixel of a: which shift makes the small square around it look most like b? The smallest shift wins a tie. */
export function search(a, b, width, height, sign, maxShift, radius) {
  const cost = new Uint32Array(a.length).fill(0xffffffff), shift = new Uint8Array(a.length)
  const diff = new Uint32Array(width), rows = new Uint32Array(a.length), sum = new Uint32Array(width)
  const last = width - 1, bottom = height - 1
  for (let d = 0; d <= maxShift; d++) {
    for (let row = 0; row < a.length; row += width) {
      for (let x = 0; x < width; x++) {
        const other = x + sign * d
        diff[x] = other < 0 || other > last ? 255000 : Math.abs(a[row + x] - b[row + other])
      }
      let s = 0
      for (let k = -radius; k <= radius; k++) s += diff[Math.min(last, Math.max(0, k))]
      for (let x = 0; x < width; x++) {
        rows[row + x] = s
        s += diff[Math.min(last, x + radius + 1)] - diff[Math.max(0, x - radius)]
      }
    }
    sum.fill(0)
    for (let k = -radius; k <= radius; k++) {
      const base = Math.min(bottom, Math.max(0, k)) * width
      for (let x = 0; x < width; x++) sum[x] += rows[base + x]
    }
    for (let y = 0, i = 0; y < height; y++) {
      const enter = Math.min(bottom, y + radius + 1) * width, leave = Math.max(0, y - radius) * width
      for (let x = 0; x < width; x++, i++) {
        if (sum[x] < cost[i]) { cost[i] = sum[x]; shift[i] = d }
        sum[x] += rows[enter + x] - rows[leave + x]
      }
    }
  }
  return { cost, shift }
}

/** Does the other direction agree? 0: no good match. 1: both eyes agree. 2: only this eye sees it. */
export function judge(a, b, width, sign, limit, tolerance) {
  const state = new Uint8Array(a.shift.length)
  for (let row = 0; row < state.length; row += width) for (let x = 0; x < width; x++) {
    const i = row + x, d = a.shift[i], other = x + sign * d
    if (a.cost[i] > limit) continue
    state[i] = other >= 0 && other < width && b.cost[row + other] <= limit && Math.abs(b.shift[row + other] - d) <= tolerance ? 1 : 2
  }
  return state
}

/** A point that one eye alone sees borrows the smaller (farther) of the nearest agreed shifts on its row. -1: nobody knows. */
export function borrow(shift, state, width) {
  const out = new Int16Array(shift.length), before = new Int16Array(width)
  for (let row = 0; row < out.length; row += width) {
    let last = -1
    for (let x = 0; x < width; x++) { if (state[row + x] === 1) last = shift[row + x]; before[x] = last }
    let next = -1
    for (let x = width - 1; x >= 0; x--) {
      const i = row + x
      if (state[i] === 1) out[i] = next = shift[i]
      else out[i] = state[i] === 0 ? -1 : before[x] < 0 ? next : next < 0 ? before[x] : Math.min(next, before[x])
    }
  }
  return out
}

/** Shifts for both pictures. Things move to the left as the camera moves to the right. */
export function find(left, right, width, height, options) {
  whole('width', width, 1, 16384); whole('height', height, 1, 16384)
  const size = width * height * 4
  if (left?.length !== size || right?.length !== size) throw new TypeError('Expected width × height × 4 bytes per picture')
  const o = checkOptions(width, options), a = luminance(left), b = luminance(right)
  const l = search(a, b, width, height, -1, o.maxShift, o.radius), r = search(b, a, width, height, 1, o.maxShift, o.radius)
  const side = (p, q, sign) => borrow(p.shift, judge(p, q, width, sign, o.limit, o.tolerance), width)
  return { left: side(l, r, -1), right: side(r, l, 1), options: o }
}

// A hair beside the round numbers .5 and 1, and a hair better before a new one wins: exact ties then fall the same way
// on every card.
const HAIR = .001, HALF = .5 + HAIR, CRACK = 1 - HAIR
/**
 * Which point of a picture lands on x (in pixels; .5 is the middle of the first) when everything moved `part` of its
 * shift? The nearest thing (largest shift) wins. Where nothing lands, what comes down less than a pixel beside x is
 * stretched over the crack. This is the twin of `far_landing` in far-layer.js.
 * direction +1: the left picture. -1: the right picture. Returns the column, or -1.
 */
export function landing(shifts, row, width, x, part, direction, most) {
  const pixel = Math.floor(x), off = direction * (pixel + .5 - x)
  let best = -1, least = 1
  for (let k = Math.floor(most * part + CRACK - off); k >= 0; k--) {
    const i = pixel + direction * k
    if (i < 0 || i >= width || shifts[row + i] < 0) continue
    const miss = k + off - part * shifts[row + i]
    if (Math.abs(miss) <= HALF) return i
    if (Math.abs(miss) < least - HAIR) { least = Math.abs(miss); best = i }
  }
  return best
}

const missed = (shifts, row, x, part, direction, i) => Math.abs(i + .5 - direction * part * shifts[row + i] - x) > HALF

/**
 * The colour at x on one row of the picture between left and right. The twin of `far_between` in far-layer.js.
 * Writes four bytes to out at j. Returns 1 if both weights vanish and fallback is needed, else 0.
 */
export function between(left, right, shifts, width, row, x, t, most, out, j) {
  const a = landing(shifts.left, row, width, x, t, 1, most[0]), b = landing(shifts.right, row, width, x, 1 - t, -1, most[1])
  let wa = a < 0 ? 0 : 1 - t, wb = b < 0 ? 0 : t, da = a < 0 ? 0 : shifts.left[row + a], db = b < 0 ? 0 : shifts.right[row + b], hole = 0
  if (wa && wb) {
    if (da > db + 1) wb = 0; else if (db > da + 1) wa = 0          // they see different things: the nearest one counts
    else {
      const la = missed(shifts.left, row, x, t, 1, a), lb = missed(shifts.right, row, x, 1 - t, -1, b)
      if (la && !lb) wa = 0; else if (lb && !la) wb = 0            // one hits, the other only just misses
    }
  }
  if (!wa && !wb) { hole = 1; if (t < .5) { wa = 1; da = 0 } else { wb = 1; db = 0 } }   // as it stood in the nearer picture
  const clamp = v => Math.min(width - 1, Math.max(0, v)), sum = wa + wb
  const pa = x + t * da - .5, pb = x - (1 - t) * db - .5, ia = Math.floor(pa), ib = Math.floor(pb)
  const a0 = (row + clamp(ia)) * 4, a1 = (row + clamp(ia + 1)) * 4, b0 = (row + clamp(ib)) * 4, b1 = (row + clamp(ib + 1)) * 4
  for (let c = 0; c < 4; c++) {
    let v = 0
    if (wa) v += wa * (left[a0 + c] * (1 - pa + ia) + left[a1 + c] * (pa - ia))
    if (wb) v += wb * (right[b0 + c] * (1 - pb + ib) + right[b1 + c] * (pb - ib))
    out[j + c] = Math.round(v / sum)
  }
  return hole
}

/** The largest shift on either side, which `landing` needs to know where to start. */
export const largest = shifts => [shifts.left, shifts.right].map(s => s.reduce((m, v) => Math.max(m, v), 0))

/** The whole picture between left and right at t, in plain JavaScript. For tests, and for baking without a card. */
export function place(left, right, shifts, width, height, t, out = new Uint8Array(left.length)) {
  if (!(t >= 0 && t <= 1)) throw new RangeError('t must lie from 0 to 1')
  const most = largest(shifts)
  let holes = 0
  for (let y = 0, j = 0; y < height; y++) for (let x = 0; x < width; x++, j += 4) holes += between(left, right, shifts, width, y * width, x + .5, t, most, out, j)
  return { data: out, holes }
}
