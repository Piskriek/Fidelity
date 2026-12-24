// FIND on the graphics card (WebGL2, no library). Same whole numbers as find.js, so the same answer.
//
// For each shift: one pass adds up the differences along the row, one pass adds up the rows and keeps the best.
// "Keeps the best" is the depth test: the cost goes in as depth, 24 bits, which a 32-bit float holds exactly.
import { program, texture, framebuffer, needFloatPictures, plainSampler, restState, COVER } from './gl.js'
import { LUMA, borrow, checkOptions } from './find.js'

const HEAD = `#version 300 es
precision highp float; precision highp int; precision highp usampler2D; precision highp sampler2D;
`
// The brightness of a picture, from the same 8-bit code the first Wilgerlig searched in.
const BRIGHT = HEAD + `uniform sampler2D colour; uniform bool coded; out highp uvec4 o;
void main(){
  vec3 c=max(texelFetch(colour,ivec2(gl_FragCoord.xy),0).rgb,vec3(0.));
  if(!coded)c=sqrt(c/(.63+c));
  uvec3 b=uvec3(floor(clamp(c,0.,1.)*255.+.5));
  o=uvec4(b.r*${LUMA[0]}u+b.g*${LUMA[1]}u+b.b*${LUMA[2]}u,0u,0u,0u);
}`
const ROWS = HEAD + `uniform usampler2D a,b; uniform int shift,sign_,width,radius; out highp uvec4 o;
void main(){
  ivec2 p=ivec2(gl_FragCoord.xy); uint s=0u;
  for(int k=-radius;k<=radius;k++){
    int x=clamp(p.x+k,0,width-1),other=x+sign_*shift;
    if(other<0||other>=width){s+=255000u;continue;}
    uint u=texelFetch(a,ivec2(x,p.y),0).r,v=texelFetch(b,ivec2(other,p.y),0).r;
    s+=u>v?u-v:v-u;
  }
  o=uvec4(s,0u,0u,0u);
}`
const BEST = HEAD + `uniform usampler2D rows; uniform int shift,height,radius; out highp uvec4 o;
void main(){
  ivec2 p=ivec2(gl_FragCoord.xy); uint s=0u;
  for(int k=-radius;k<=radius;k++)s+=texelFetch(rows,ivec2(p.x,clamp(p.y+k,0,height-1)),0).r;
  gl_FragDepth=float(s)/16777216.;
  o=uvec4(s,uint(shift),0u,0u);
}`
const JUDGE = HEAD + `uniform usampler2D a,b; uniform int sign_,width,tolerance; uniform uint limit; out vec4 o;
void main(){
  ivec2 p=ivec2(gl_FragCoord.xy); uvec2 u=texelFetch(a,p,0).rg; int d=int(u.g),x=p.x+sign_*d; float state=0.;
  if(u.r<=limit){
    state=2.;
    if(x>=0&&x<width){uvec2 v=texelFetch(b,ivec2(x,p.y),0).rg; if(v.r<=limit&&abs(int(v.g)-d)<=tolerance)state=1.;}
  }
  o=vec4(float(d),state,0.,255.)/255.;
}`

/**
 * left, right: textures of width × height. coded: true when they hold 8-bit colours as shown on a screen,
 * false for linear light. Returns the shifts per pixel, -1 where neither direction knows.
 */
export function findOnCard(gl, { left, right, width, height, coded = false, options }) {
  needFloatPictures(gl)
  const o = checkOptions(width, options), started = performance.now(), view = gl.getParameter(gl.VIEWPORT)
  const made = [], keep = (kind, thing) => { made.push([kind, thing]); return thing }
  const tex = f => keep('Texture', texture(gl, f, width, height))
  const run = (text, name, values) => {
    const s = programs[name] ??= program(gl, COVER, text, name)
    s.use(); gl.uniform1f(s.at('quadDepth'), 0)
    let unit = 0
    for (const [k, v] of Object.entries(values)) {
      const at = s.at(k)
      if (at === null) continue
      if (v instanceof WebGLTexture) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, v); gl.bindSampler(unit, plain); gl.uniform1i(at, unit++) }
      else if (k === 'limit') gl.uniform1ui(at, v)
      else gl.uniform1i(at, v)
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
  const programs = {}
  const empty = keep('VertexArray', gl.createVertexArray()), plain = keep('Sampler', plainSampler(gl))
  try {
    gl.bindVertexArray(empty)
    gl.viewport(0, 0, width, height)
    for (const s of [gl.BLEND, gl.CULL_FACE, gl.SCISSOR_TEST, gl.STENCIL_TEST, gl.DEPTH_TEST]) gl.disable(s)
    gl.colorMask(true, true, true, true)
    const bright = [left, right].map(colour => {
      const t = tex(gl.R32UI); keep('Framebuffer', framebuffer(gl, t))
      run(BRIGHT, 'brightness', { colour, coded: coded ? 1 : 0 })
      return t
    })
    const rows = tex(gl.R32UI), rowsInto = keep('Framebuffer', framebuffer(gl, rows)), depth = tex(gl.DEPTH_COMPONENT32F)
    const best = [0, 1].map(side => {
      const t = tex(gl.RG32UI), into = keep('Framebuffer', framebuffer(gl, t, depth)), sign_ = side ? 1 : -1
      gl.depthMask(true); gl.clearBufferfv(gl.DEPTH, 0, [1]); gl.clearBufferuiv(gl.COLOR, 0, [0xffffffff, 0, 0, 0])
      for (let shift = 0; shift <= o.maxShift; shift++) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, rowsInto); gl.disable(gl.DEPTH_TEST)
        run(ROWS, 'rows', { a: bright[side], b: bright[1 - side], shift, sign_, width, radius: o.radius })
        gl.bindFramebuffer(gl.FRAMEBUFFER, into); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS)
        run(BEST, 'best', { rows, shift, height, radius: o.radius })
      }
      gl.disable(gl.DEPTH_TEST)
      return t
    })
    const answer = tex(gl.RGBA8), into = keep('Framebuffer', framebuffer(gl, answer))
    const bytes = new Uint8Array(width * height * 4)
    const [l, r] = [0, 1].map(side => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, into)
      run(JUDGE, 'judge', { a: best[side], b: best[1 - side], sign_: side ? 1 : -1, width, tolerance: o.tolerance, limit: o.limit })
      gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, bytes)
      const shift = new Uint8Array(width * height), state = new Uint8Array(width * height)
      for (let i = 0, p = 0; i < shift.length; i++, p += 4) { shift[i] = bytes[p]; state[i] = bytes[p + 1] }
      return borrow(shift, state, width)
    })
    return { left: l, right: r, options: o, ms: performance.now() - started }
  } finally {
    for (const s of Object.values(programs)) s.drop()
    for (const [kind, thing] of made.reverse()) gl['delete' + kind](thing)
    restState(gl); gl.viewport(...view)
  }
}
