// Wilgerlig • Soek en plaas. Rectified parallel camera pair, positive disparity.
// Pure offline pixel processing. No renderer, browser, asset paths or imports.
function integer(name, value, lo, hi) {
  if (!Number.isSafeInteger(value) || value < lo || value > hi)
    throw new RangeError(`${name} must be an integer from ${lo} to ${hi}`)
}

// Accept pixel arrays from frames or workers with their own JS realm.
const typed = Object.getPrototypeOf(Uint8Array.prototype)
const kind = Object.getOwnPropertyDescriptor(typed, Symbol.toStringTag).get
const lengthOf = Object.getOwnPropertyDescriptor(typed, 'length').get
function pixels(bytes, size) {
  const type = kind.call(bytes)
  return (type === 'Uint8Array' || type === 'Uint8ClampedArray') && lengthOf.call(bytes) === size
}

function snapshot(bytes, size) {
  if (!pixels(bytes, size))
    throw new TypeError('Expected width × height × 4 unsigned bytes per view')
  return new Uint8Array(bytes)
}

function luminance(bytes) {
  const result = new Float32Array(bytes.length / 4)
  for (let i = 0, p = 0; i < result.length; ++i, p += 4)
    result[i] = .299 * bytes[p] + .587 * bytes[p + 1] + .114 * bytes[p + 2]
  return result
}

// Preserve the two Float32 rounding steps and replicated borders of the
// original box filter. Only a row of differences is needed at any one time.
function search(a, b, sign, w, h, max, r, diff, tmp) {
  const costs = new Float32Array(w * h).fill(Infinity)
  const shifts = new Int16Array(w * h)
  const size = 2 * r + 1
  const sums = new Float64Array(w)
  for (let d = 0; d <= max; ++d) {
    const delta = d * sign
    for (let row = 0; row < a.length; row += w) {
      for (let x = 0; x < w; ++x) {
        const bx = x + delta
        diff[x] = bx < 0 || bx >= w ? 255 : Math.abs(a[row + x] - b[row + bx])
      }
      let s = 0
      for (let j = -r; j <= r; ++j) s += diff[Math.min(w - 1, Math.max(j, 0))]
      for (let x = 0; x < w; ++x) {
        tmp[row + x] = s / size
        s += diff[Math.min(w - 1, x + r + 1)] - diff[Math.max(0, x - r)]
      }
    }
    // Update all vertical windows in row order for contiguous reads.
    sums.fill(0)
    for (let j = -r; j <= r; ++j) {
      const base = Math.min(h - 1, Math.max(j, 0)) * w
      for (let x = 0; x < w; x++) sums[x] += tmp[base + x]
    }
    for (let y = 0; y < h; ++y) {
      const enter = Math.min(h - 1, y + r + 1) * w
      const leave = Math.max(0, y - r) * w
      for (let x = 0, i = y * w; x < w; x++, i++) {
        const value = Math.fround(sums[x] / size)
        if (value < costs[i]) {
          costs[i] = value
          shifts[i] = d
        }
        sums[x] += tmp[enter + x] - tmp[leave + x]
      }
    }
  }
  return { costs, shifts }
}

// A pixel visible from just one end borrows the smaller of the nearest
// verified disparities on each side. -1 represents a hole, -2 is temporary.
function resolveSide(a, b, sign, w, threshold, tolerance) {
  const result = new Int16Array(a.shifts.length)
  const previous = new Int16Array(w)
  for (let row = 0; row < result.length; row += w) {
    let last = -1
    for (let x = 0; x < w; ++x) {
      const i = row + x, d = a.shifts[i], target = x + sign * d
      if (a.costs[i] > threshold) result[i] = -1
      else if (target >= 0 && target < w && b.costs[row + target] <= threshold &&
               Math.abs(b.shifts[row + target] - d) <= tolerance) result[i] = last = d
      else result[i] = -2
      previous[x] = last
    }
    let next = -1
    for (let x = w - 1; x >= 0; --x) {
      const i = row + x
      if (result[i] >= 0) next = result[i]
      else if (result[i] === -2)
        result[i] = previous[x] < 0 ? next : next < 0 ? previous[x] : Math.min(next, previous[x])
    }
  }
  return result
}

function match(left, right, w, h, max, radius, threshold, tolerance) {
  const a = luminance(left), b = luminance(right)
  const diff = new Float32Array(w), tmp = new Float32Array(w * h)
  const l = search(a, b, -1, w, h, max, radius, diff, tmp)
  const r = search(b, a,  1, w, h, max, radius, diff, tmp)
  return [resolveSide(l, r, -1, w, threshold, tolerance),
          resolveSide(r, l,  1, w, threshold, tolerance)]
}

function project(indices, shifts, row, scale) {
  indices.fill(-1)
  for (let x = 0; x < indices.length; x++) {
    const i = row + x, d = shifts[i]
    if (d < 0) continue
    const u = Math.round(x + scale * d)
    if (u < 0 || u >= indices.length) continue
    const other = indices[u]
    if (other < 0 || d > shifts[other]) indices[u] = i
  }
}

/**
 * Match once, render any number of intermediate positions into independent
 * buffers or reuse a caller-owned buffer. Channel four is encoded proximity
 * (larger is nearer), or 255 for opaque input. It is not compositing alpha.
 */
export function prepareStereo(width, height, left, right, options = {}) {
  if (!options || typeof options !== 'object' || Array.isArray(options))
    throw new TypeError('Expected an options object')
  const { maxDisparity = 64, radius = 3, threshold = 30, tolerance = 1 } = options
  integer('width', width, 1, 0x1fffffff)
  integer('height', height, 1, Math.floor(0x1fffffff / width))
  integer('maxDisparity', maxDisparity, 0, 32767)
  integer('radius', radius, 0, 32767)
  integer('tolerance', tolerance, 0, 32767)
  if (!Number.isFinite(threshold) || threshold < 0 || threshold > 255)
    throw new RangeError('threshold must be between 0 and 255')
  const size = width * height * 4
  const l = snapshot(left, size), r = snapshot(right, size)
  const [dl, dr] = match(l, r, width, height, Math.min(maxDisparity, width - 1),
                         radius, threshold, tolerance)
  const il = new Int32Array(width), ir = new Int32Array(width)

  function frame(t, data) {
    if (!Number.isFinite(t) || t < 0 || t > 1) throw new RangeError('t must be in [0,1]')
    if (data === undefined) data = new Uint8Array(size)
    else if (!pixels(data, size))
      throw new TypeError('Invalid output buffer')
    if (t === 0 || t === 1) {
      Uint8Array.prototype.set.call(data, t === 0 ? l : r)
      return { data, holes: 0 }
    }
    let holes = 0
    for (let row = 0; row < width * height; row += width) {
      project(il, dl, row, -t)
      project(ir, dr, row, 1 - t)
      for (let x = 0; x < width; ++x) {
        const dst = (row + x) * 4
        let a = 4 * il[x], b = 4 * ir[x]
        if (a < 0 && b < 0) {
          ++holes
          a = b = dst
        }
        if (a < 0 || b < 0) {
          const src = a < 0 ? r : l, p = a < 0 ? b : a
          for (let c = 0; c < 4; ++c) data[dst + c] = src[p + c]
        } else {
          for (let c = 0; c < 3; ++c) data[dst + c] = (l[a + c] + r[b + c] + 1) >> 1
          data[dst + 3] = Math.max(l[a + 3], r[b + 3])
        }
      }
    }
    return { data, holes }
  }

  return { width, height, frame }
}
