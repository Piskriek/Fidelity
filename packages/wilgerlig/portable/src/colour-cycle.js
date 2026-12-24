// Palette cycling, the way old pixel games made water run without drawing it again: every spot keeps a number,
// and only the short table those numbers point into turns round. The idea is Mark Ferrari's; blending between
// neighbouring entries, so that slow turning does not step, is Joe Huckaby's (BlendShift). Written for this
// project from those two ideas, without their code.
//
// Three things are different here, because this palette lives in a 3D world with a moving camera:
//   * the number belongs to a place in the world, not to a pixel, so the pattern stays put when the camera moves;
//   * an entry holds a tilt beside its colour, so it can bend a reflection instead of painting over it;
//   * the average of all entries is taken out, so the palette never tints the picture, and where the pattern
//     becomes finer than the pixels it fades to that average instead of shimmering.

/** entries: [[red, green, blue, tilt], ...], any number from 2. Returns them with the average taken out. */
export function neutral(entries) {
  if (!Array.isArray(entries) || entries.length < 2 || entries.some(e => e.length !== 4 || !e.every(Number.isFinite))) throw new TypeError('A palette is a list of at least two entries of four numbers')
  const mean = [0, 1, 2, 3].map(k => entries.reduce((s, e) => s + e[k], 0) / entries.length)
  return entries.map(e => e.map((v, k) => v - mean[k]))
}

/** What the card does, in JavaScript: the entry at `index` turns, neighbours blended, round and round. Give it entries that went through `neutral`, as the card gets them. */
export function lookUp(entries, index) {
  const n = entries.length, at = (index - Math.floor(index)) * n, i = Math.floor(at) % n, part = at - Math.floor(at)
  return entries[i].map((v, k) => v * (1 - part) + entries[(i + 1) % n][k] * part)
}

/** One row of colours that repeats; the card blends the neighbours. Values from about -2 to 2. */
export function paletteTexture(gl, entries) {
  const list = neutral(entries), t = gl.createTexture()
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t)
  gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, null); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4)
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, list.length, 1, 0, gl.RGBA, gl.FLOAT, new Float32Array(list.flat()))
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.REPEAT], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v)
  return t
}

/**
 * GLSL. index: in turns; it must run on smoothly over the surface (never wrap it yourself, or a seam appears).
 * turn: how far the palette has turned, in turns.
 */
export const CYCLE = `
uniform highp sampler2D cycle_palette;
vec4 cycle(highp float index,highp float turn){
  highp float n=float(textureSize(cycle_palette,0).x);
  return textureLod(cycle_palette,vec2(fract(index-turn)+.5/n,.5),0.)*(1.-smoothstep(.2,.45,fwidth(index)));
}`
