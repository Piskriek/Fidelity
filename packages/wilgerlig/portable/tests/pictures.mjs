// Made-up picture pairs whose true shifts are known: a square in front of a wall, both with a fixed random pattern.
export const grain = (x, y, k) => { let h = Math.imul(x + 7919 * k, 374761393) + Math.imul(y, 668265263) | 0; h = Math.imul(h ^ h >>> 13, 1274126177); return (h ^ h >>> 16) >>> 0 }
export function pair({ width, height, back, front }) {
  const box = { left: Math.floor(width * .4), right: Math.floor(width * .7), top: Math.floor(height * .2), bottom: Math.floor(height * .8) }
  // Things move to the left while the camera goes from 0 to 1.
  const at = t => {
    const out = new Uint8Array(width * height * 4)
    for (let y = 0, i = 0; y < height; y++) for (let x = 0; x < width; x++, i += 4) {
      const X = x + Math.round(front * t), near = X >= box.left && X < box.right && y >= box.top && y < box.bottom
      const g = grain(near ? X : x + Math.round(back * t) + 5000, y, near ? 2 : 1)
      out[i] = near ? 120 + g % 130 : g % 110; out[i + 1] = (near ? 90 : 20) + (g >> 8) % 120; out[i + 2] = (g >> 16) % 200; out[i + 3] = 255
    }
    return out
  }
  return { left: at(0), right: at(1), at, width, height, front: box }
}
/** Share of pixels that differ, away from the left and right edge. */
export function same(a, b, width, height, edge) {
  let wrong = 0, n = 0
  for (let y = 0; y < height; y++) for (let x = edge; x < width - edge; x++) { const i = (y * width + x) * 4; n++; if (a[i] !== b[i] || a[i + 1] !== b[i + 1] || a[i + 2] !== b[i + 2]) wrong++ }
  return wrong / n
}
