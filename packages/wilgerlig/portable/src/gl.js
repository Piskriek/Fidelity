// A few WebGL2 helpers. No library.

/** Everything here is drawn into 8-bit, whole-number or half-float pictures. Cards allow half floats under either of two names. */
export function needFloatPictures(gl) {
  if (!gl.getExtension('EXT_color_buffer_float') && !gl.getExtension('EXT_color_buffer_half_float')) throw new Error('This card cannot draw into float pictures (EXT_color_buffer_float or EXT_color_buffer_half_float)')
}

/**
 * Hand a program to the card to translate, and do not wait: the card does that by itself while the page goes on. `use`
 * waits for it the first time. If the translation failed, its message holds the card's own words.
 */
export function program(gl, vertex, fragment, name = 'shader') {
  const p = gl.createProgram(), places = new Map()
  let fault = '', parts = [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]].map(([kind, text]) => {
    const s = gl.createShader(kind)
    gl.shaderSource(s, text.replace('\n', `\n#define SHADER_NAME ${name}\n`)); gl.compileShader(s); gl.attachShader(p, s)
    return s
  })
  gl.linkProgram(p)
  return {
    p, at: n => { if (!places.has(n)) places.set(n, gl.getUniformLocation(p, n)); return places.get(n) },
    use() {
      if (parts) {
        if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) fault = `${name}: ${parts.map(s => gl.getShaderInfoLog(s)).filter(Boolean).join('\n') || gl.getProgramInfoLog(p)}`
        parts.forEach(s => gl.deleteShader(s)); parts = null
      }
      if (fault) throw new Error(fault)
      gl.useProgram(p)
    },
    /** Let go of it, whether it was ever used or not. */
    drop() { parts?.forEach(s => gl.deleteShader(s)); parts = null; gl.deleteProgram(p) }
  }
}

/** A texture with one level, nearest unless `smooth`. */
export function texture(gl, format, width, height, smooth = false) {
  const t = gl.createTexture()
  gl.bindTexture(gl.TEXTURE_2D, t)
  gl.texStorage2D(gl.TEXTURE_2D, 1, format, width, height)
  const f = smooth ? gl.LINEAR : gl.NEAREST
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, f], [gl.TEXTURE_MAG_FILTER, f], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]])
    gl.texParameteri(gl.TEXTURE_2D, k, v)
  return t
}

/**
 * How to read a texture somebody else made: pixel by pixel, whatever filter it carries. Without this a texture that was
 * never told its filter counts as unfinished, and the card silently reads zeros from it.
 */
export function plainSampler(gl) {
  const s = gl.createSampler()
  for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.samplerParameteri(s, k, gl.NEAREST)
  return s
}

/** A framebuffer for one colour texture and, if given, one depth texture. */
export function framebuffer(gl, colour, depth = null) {
  const f = gl.createFramebuffer()
  gl.bindFramebuffer(gl.FRAMEBUFFER, f)
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, colour, 0)
  if (depth) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0)
  const state = gl.checkFramebufferStatus(gl.FRAMEBUFFER)
  if (state !== gl.FRAMEBUFFER_COMPLETE && !gl.isContextLost()) throw new Error('This graphics card cannot draw into that kind of picture: ' + state)
  return f
}

/** One triangle that covers the picture. No buffers needed. */
export const COVER = `#version 300 es
uniform float quadDepth;
void main(){
  vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
  gl_Position=vec4(p,quadDepth*2.-1.,1.);
}`

/** Bring the state this library touches back to what WebGL starts with. */
export function restState(gl) {
  for (let i = 0; i < 6; i++) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, null); gl.bindSampler(i, null) }
  gl.activeTexture(gl.TEXTURE0)
  gl.useProgram(null); gl.bindVertexArray(null)
  gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, null)
  gl.bindFramebuffer(gl.FRAMEBUFFER, null)
  gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.disable(gl.SCISSOR_TEST); gl.disable(gl.STENCIL_TEST); gl.disable(gl.POLYGON_OFFSET_FILL)
  gl.disable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(true); gl.colorMask(true, true, true, true)
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.pixelStorei(gl.PACK_ALIGNMENT, 4)
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false)
}
