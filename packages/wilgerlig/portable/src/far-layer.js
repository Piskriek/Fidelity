// Reproject the far background during a short sideways camera move (WebGL2).
//
// Draw the far part of a world twice, once from each end of a short sideways slide. This layer then shows it
// from any place in between, with depth, so that near things drawn in real 3D stand in front of it correctly.
//
//   const far = new FarLayer(gl, { width: 1920, height: 1080 })
//   far.setEnd(0, { colour, depth, lens })      // textures of the left end, 1920 x 1080 like the layer
//   far.setEnd(1, { colour, depth, lens })      // textures of the right end
//   far.build()                                 // FIND how far every point moves between them; the depth knows
//   ...every frame, after the near things are drawn:
//   far.draw({ t })                             // PLACE. t runs from 0 (left end) to 1 (right end)
//
// The slide must be sideways, along the picture's own rows, with the camera looking the same way all along. Another
// lens, another slide or anything that changes in the far part: setEnd twice and build again.
// Keep the far part far. For every pixel the card looks through as many places as the nearest thing moves pixels over
// the slide; after build() that number stands in `far.nearest`. Tens are cheap, hundreds are not.
import { program, texture, framebuffer, needFloatPictures, plainSampler, restState, COVER } from './gl.js'
import { findOnCard } from './find-gl.js'

const CELL = 4, MOST = 1024      // nothing in a layer may move farther than MOST pixels: half floats count too coarsely there
const HEAD = '#version 300 es\n'
const BASICS = `precision highp float; precision highp int; precision highp sampler2D;
`
// Linear light in 4 bytes: three numbers of 9 bits that share one exponent (RGB9_E5 of OpenGL ES 3.0). Written lowest
// byte first and read back as one number: right on every little-endian machine, which is what browsers run on today.
const PACK = HEAD + BASICS + `uniform sampler2D colour; out vec4 o;
void main(){
  vec3 c=texelFetch(colour,ivec2(gl_FragCoord.xy),0).rgb; if(any(isnan(c)))c=vec3(0.);   // not a number: black, not a white dot
  c=clamp(c,0.,65408.);
  float m=max(c.r,max(c.g,c.b)); int e=m>0.?max(-16,int(floor(log2(m)))):-16;
  float unit=exp2(float(e-8)); if(floor(m/unit+.5)>511.){unit*=2.;e++;}
  uvec3 q=uvec3(min(floor(c/unit+.5),vec3(511.)));
  uint v=uint(e+16)<<27|q.b<<18|q.g<<9|q.r;
  o=vec4(uvec4(v,v>>8,v>>16,v>>24)&255u)/255.;
}`
// How far does a point at this depth move over the whole slide, in pixels of this layer?
const NEARNESS = HEAD + BASICS + `uniform sampler2D depth; uniform vec2 line; out vec4 o;
void main(){float s=(line.x-texelFetch(depth,ivec2(gl_FragCoord.xy),0).r)*line.y;o=vec4(s,s,0.,1.);}`
// Only the first channel, the shift to place by: found by looking, or put back as the depth had it.
const FIRST = HEAD + BASICS + `uniform sampler2D from; uniform int channel; out vec4 o;
void main(){o=vec4(texelFetch(from,ivec2(gl_FragCoord.xy),0)[channel],0.,0.,1.);}`
// The largest shift in each small square...
const SQUARES = HEAD + BASICS + `uniform sampler2D shift; uniform ivec2 size; uniform int channel; out vec4 o;
void main(){
  ivec2 p=ivec2(gl_FragCoord.xy)*${CELL}; float m=0.;
  for(int y=0;y<${CELL};y++)for(int x=0;x<${CELL};x++){ivec2 q=p+ivec2(x,y);if(q.x<size.x&&q.y<size.y)m=max(m,texelFetch(shift,q,0)[channel]);}
  o=vec4(m,0.,0.,1.);
}`
// ...and then the largest shift that can bring something INTO each square. The half: a place asked for may lie up to
// half a pixel beside a pixel (the lake asks for such places), and the thing that closes a crack up to one pixel off.
const REACH = HEAD + BASICS + `uniform sampler2D squares; uniform int side,cells; uniform float most; out vec4 o;
void main(){
  ivec2 p=ivec2(gl_FragCoord.xy); float m=texelFetch(squares,p,0).r;
  for(int k=1;k<=int((most+.5)/${CELL}.)+1;k++){
    int x=p.x+(side==0?k:-k); if(x<0||x>=cells)break;
    float s=texelFetch(squares,ivec2(x,p.y),0).r;
    if(float(k*${CELL})-s<=${CELL}.5)m=max(m,s);
  }
  o=vec4(m,0.,0.,1.);
}`
const PASSES = { pack: PACK, nearness: NEARNESS, first: FIRST, squares: SQUARES, reach: REACH }
// All layers on one card use the same programs, so they share them. They are gone with the last layer, or with the card.
const SETS = new WeakMap()

/**
 * GLSL: the picture between two pictures, for use in a shader of your own (a lake that mirrors the layer, for
 * example). Put it before main() and set the uniforms that `uniforms(t)` returns.
 *   vec4 far_between(vec2 uv)   rgb: linear light. a: how far this point moves over the slide; larger is nearer.
 * `far_landing` and `far_between` correspond to `landing` and `between` in find.js.
 */
export const GLSL = `
uniform highp sampler2D far_colourL,far_colourR,far_shiftL,far_shiftR,far_reachL,far_reachR;   // shift: r = to place by, g = true
uniform highp vec2 far_size; uniform highp float far_t; uniform int far_way;
// Which point lands on x when everything has moved part of its shift? The nearest thing wins. (shift, true shift, miss)
highp vec3 far_landing(highp sampler2D shift,highp sampler2D reach,highp float x,int y,highp float part,int side){
  int pixel=int(floor(x)); highp float off=float(side)*(float(pixel)+.5-x); highp vec3 best=vec3(-1.,0.,1.);
  for(int k=int(texelFetch(reach,ivec2(pixel,y)/${CELL},0).r*part+.999-off);k>=0;k--){
    int i=pixel+side*k;
    if(i<0||i>=int(far_size.x))continue;
    highp vec2 d=texelFetch(shift,ivec2(i,y),0).rg; highp float miss=float(k)+off-part*d.x;
    if(d.x<0.)continue;
    if(abs(miss)<=.501)return vec3(d,0.);     // the .001s: exact ties fall the same way on every card
    if(abs(miss)<best.z-.001)best=vec3(d,abs(miss));   // a crack less than a pixel wide: stretch what is beside it
  }
  return best;
}
highp vec4 far_between(highp vec2 uv){
  highp float x=uv.x*far_size.x; int y=min(int(uv.y*far_size.y),int(far_size.y)-1);
  if(far_way==1){ // only to compare with: the two pictures faded into each other
    ivec2 p=ivec2(min(x,far_size.x-1.),y);
    return vec4(mix(textureLod(far_colourL,uv,0.).rgb,textureLod(far_colourR,uv,0.).rgb,far_t),mix(texelFetch(far_shiftL,p,0).g,texelFetch(far_shiftR,p,0).g,far_t));
  }
  highp vec3 a=far_landing(far_shiftL,far_reachL,x,y,far_t,1),b=far_landing(far_shiftR,far_reachR,x,y,1.-far_t,-1);
  float wa=a.x<0.?0.:1.-far_t,wb=b.x<0.?0.:far_t;
  if(wa>0.&&wb>0.){
    if(a.x>b.x+1.)wb=0.;else if(b.x>a.x+1.)wa=0.;            // they see different things: the nearest one counts
    else if(a.z>.5&&b.z<=.5)wa=0.;else if(b.z>.5&&a.z<=.5)wb=0.;   // one hits, the other only just misses
  }
  if(wa+wb<=0.){ // neither eye saw this spot: take it as it stood in the nearer eye
    ivec2 p=ivec2(min(x,far_size.x-1.),y);
    if(far_t<.5){wa=1.;a=vec3(0.,texelFetch(far_shiftL,p,0).g,0.);}else{wb=1.;b=vec3(0.,texelFetch(far_shiftR,p,0).g,0.);}
  }
  highp vec4 sum=vec4(0.);
  if(wa>0.)sum=vec4(wa*textureLod(far_colourL,vec2((x+far_t*a.x)/far_size.x,uv.y),0.).rgb,a.y);
  if(wb>0.)sum=vec4(sum.rgb+wb*textureLod(far_colourR,vec2((x-(1.-far_t)*b.x)/far_size.x,uv.y),0.).rgb,max(sum.a,b.y));
  return vec4(sum.rgb/(wa+wb),sum.a);
}`

export class FarLayer {
  /**
   * maxShift: how far, in pixels of this layer, a search by looking goes, 254 at most. Left out, the depth says how far
   * it must; so give it when you do not trust the depth at all.
   */
  constructor(gl, { width, height, maxShift = null } = {}) {
    if (!(Number.isInteger(width) && Number.isInteger(height) && width > 0 && height > 0)) throw new TypeError('A far layer needs a width and a height in whole pixels')
    if (maxShift !== null && !(Number.isInteger(maxShift) && maxShift >= 0 && maxShift <= 254)) throw new RangeError('maxShift is a whole number of pixels, 254 at most')
    needFloatPictures(gl)
    const largest = gl.getParameter(gl.MAX_TEXTURE_SIZE)
    if (width > largest || height > largest) throw new RangeError(`This card holds pictures up to ${largest} pixels`)
    Object.assign(this, { gl, width, height, maxShift })
    this.ends = [{}, {}]
    this.early = !!gl.getExtension('EXT_conservative_depth')
    this.set = SETS.get(gl)
    if (!this.set) {
      this.set = { programs: {}, layers: 0, forget: () => SETS.delete(gl) }
      SETS.set(gl, this.set); gl.canvas?.addEventListener?.('webglcontextlost', this.set.forget, { once: true })
    }
    this.set.layers++
    for (const name of ['pack', 'nearness', 'squares', 'reach']) this.#program(name, PASSES[name])      // sent now, ready by the time both ends are drawn
    this.empty = gl.createVertexArray()
    this.plain = plainSampler(gl)
    this.cells = [Math.ceil(width / CELL), Math.ceil(height / CELL)]
    this.nearest = 0
    this.from = null                      // 'depth' or 'pictures' once it is built
  }

  #check(built) {
    if (!this.set) throw new Error('This layer was given back with dispose()')
    if (built && !this.from) throw new Error('This layer is not built yet: setEnd(0, ...), setEnd(1, ...), then build()')
  }
  #program(key, text, name = key) {
    this.#check()
    return this.set.programs[key] ??= program(this.gl, COVER, text, 'far layer, ' + name)
  }
  #drawing(depth, output) { return this.#program(`draw ${!!depth} ${output}`, this.#text(depth, output), 'draw') }

  /** Have the card translate one way of drawing beforehand, so that the first picture does not wait for it. If the card refuses your `output`, the first draw says so. */
  prepare({ depth = true, output = '' } = {}) { this.#drawing(depth, output); return this }

  #pass(name, into, width, height, values, mask = [true, true, true, true]) {
    const gl = this.gl, s = this.#program(name, PASSES[name]); s.use()
    gl.bindFramebuffer(gl.FRAMEBUFFER, into); gl.viewport(0, 0, width, height)
    for (const k of [gl.BLEND, gl.CULL_FACE, gl.SCISSOR_TEST, gl.STENCIL_TEST, gl.DEPTH_TEST]) gl.disable(k)
    gl.colorMask(...mask); gl.bindVertexArray(this.empty)
    gl.uniform1f(s.at('quadDepth'), 0)
    let unit = 0
    for (const [k, v] of Object.entries(values)) {
      const at = s.at(k)
      if (at === null) continue
      if (v instanceof WebGLTexture) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, v); gl.bindSampler(unit, this.plain); gl.uniform1i(at, unit++) }
      else if (Number.isInteger(v)) gl.uniform1i(at, v)
      else if (Array.isArray(v)) gl[v.integers ? 'uniform2i' : 'uniform2f'](at, v[0], v[1])
      else gl.uniform1f(at, v)
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3); gl.colorMask(true, true, true, true)
  }

  /**
   * Take over the picture of one end. The given textures are read, not kept.
   * lens: { near, far, focal (in widths of the picture), slide (metres between the ends) }.
   */
  setEnd(side, { colour, depth, lens }) {
    this.#check()
    if (side !== 0 && side !== 1) throw new RangeError('side is 0 (left end) or 1 (right end)')
    if (!(colour instanceof WebGLTexture && depth instanceof WebGLTexture)) throw new TypeError('An end needs a colour and a depth texture')
    if (!lens || !['near', 'far', 'focal', 'slide'].every(k => lens[k] > 0) || lens.far <= lens.near) throw new TypeError('lens needs near, far, focal and slide, all above 0')
    const gl = this.gl, { width, height } = this, { near, far, focal, slide } = lens, end = this.ends[side], view = gl.getParameter(gl.VIEWPORT)
    this.from = null; end.found = false; end.lens = [near, far, focal, slide].join()
    const into = end.into ??= {}
    // Colour: packed on the card, moved without a trip through the processor.
    const packed = texture(gl, gl.RGBA8, width, height), box = gl.createBuffer(); let fb = null
    try {
      fb = framebuffer(gl, packed); this.#pass('pack', fb, width, height, { colour })
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, box); gl.bufferData(gl.PIXEL_PACK_BUFFER, width * height * 4, gl.STREAM_COPY)
      gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, 0)
      gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null)
      end.colour ??= texture(gl, gl.RGB9_E5, width, height, true)
      gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, box); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, end.colour)
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false)
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, width, height, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, 0)
      gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, null)
      // Depth, kept as the shift it causes.
      const span = 1 / near - 1 / far, pull = focal * width * slide
      this.line = { a: 1 / near / span, b: 1 / (pull * span) }      // depth = a - b * shift
      end.shift ??= texture(gl, gl.RG16F, width, height)
      into.shift ??= framebuffer(gl, end.shift)
      this.#pass('nearness', into.shift, width, height, { depth, line: [this.line.a, 1 / this.line.b] })
    } finally {
      gl.deleteBuffer(box); gl.deleteFramebuffer(fb); gl.deleteTexture(packed)
      restState(gl); gl.viewport(...view)
    }
    return this
  }

  /** from 'depth': the depth says how far every point moves. from 'pictures': find it by looking at the colours. */
  build({ from = 'depth', options = {} } = {}) {
    this.#check()
    if (from !== 'pictures' && from !== 'depth') throw new TypeError("from must be 'depth' or 'pictures'")
    if (!this.ends.every(end => end.shift)) throw new Error('Both ends first: setEnd(0, ...) and setEnd(1, ...)')
    if (this.ends[0].lens !== this.ends[1].lens) throw new Error('The two ends were taken with different lenses. Take both again')
    const gl = this.gl, { width, height, cells } = this, started = performance.now(), view = gl.getParameter(gl.VIEWPORT)
    const all = new Float32Array(cells[0] * cells[1] * 4); let squares = null, into = null
    const size = Object.assign([width, height], { integers: true })
    /** The largest shift in every square (channel 0: to place by, 1: from the depth), and the largest of them all. */
    const largest = (end, channel) => {
      this.#pass('squares', into, ...cells, { shift: end.shift, size, channel })
      gl.readPixels(0, 0, ...cells, gl.RGBA, gl.FLOAT, all)
      let m = 0; for (let i = 0; i < all.length; i += 4) m = Math.max(m, all[i])
      return m
    }
    const first = (end, texture, channel) => this.#pass('first', end.into.shift, width, height, { from: texture, channel }, [true, false, false, false])
    try {
      squares = texture(gl, gl.R16F, ...cells); into = framebuffer(gl, squares)
      // The nearest thing decides how early the card may reject hidden pixels, and how far a search must go.
      this.nearest = Math.max(...this.ends.map(end => largest(end, 1)))
      if (!(this.nearest <= MOST)) throw new RangeError(`The nearest thing in this layer moves ${Math.round(this.nearest)} pixels over the slide, and ${MOST} is the most. Draw near things in 3D`)
      if (from === 'pictures') {
        const maxShift = Math.min(width - 1, Math.ceil(this.maxShift ?? this.nearest + 1))
        if (maxShift > 254) throw new RangeError(`The nearest thing here moves ${Math.ceil(this.nearest)} pixels over the slide, and looking goes up to 254. Build from the depth, or take a shorter slide or a smaller layer`)
        const found = this.found = findOnCard(gl, { left: this.ends[0].colour, right: this.ends[1].colour, width, height, options: { maxShift, ...options } })
        this.ends.forEach((end, side) => {
          const t = texture(gl, gl.R16F, width, height)
          gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t)
          gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, width, height, gl.RED, gl.FLOAT, Float32Array.from(side ? found.right : found.left))
          first(end, t, 0); gl.deleteTexture(t); end.found = true
        })
      } else for (const end of this.ends) if (end.found) {
        // An earlier search stands where the depth's own shifts belong. Those are still in the second channel.
        const t = texture(gl, gl.RG16F, width, height), copy = framebuffer(gl, t)
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, end.into.shift); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, copy)
        gl.blitFramebuffer(0, 0, width, height, 0, 0, width, height, gl.COLOR_BUFFER_BIT, gl.NEAREST)
        first(end, t, 1); gl.deleteFramebuffer(copy); gl.deleteTexture(t); end.found = false
      }
      // What can reach a square?
      this.ends.forEach((end, side) => {
        end.reach ??= texture(gl, gl.R16F, ...cells)
        end.into.reach ??= framebuffer(gl, end.reach)
        const most = largest(end, 0)
        this.#pass('reach', end.into.reach, ...cells, { squares, side, cells: cells[0], most: most + 1e-6 })
      })
      this.from = from
    } finally {
      gl.deleteFramebuffer(into); gl.deleteTexture(squares)
      restState(gl); gl.viewport(...view)
    }
    this.build_ms = performance.now() - started
    return this
  }

  /** Bytes on the card. */
  get bytes() {
    const n = this.width * this.height, c = this.cells[0] * this.cells[1] * 2
    return 2 * (n * 4 + n * 4 + c)
  }

  /** The uniforms GLSL needs: six raw textures, far_size (vec2), far_t (float) and far_way (int). */
  uniforms(t, way = 'place') {
    this.#check(true)
    const [L, R] = this.ends
    return {
      far_colourL: L.colour, far_colourR: R.colour, far_shiftL: L.shift, far_shiftR: R.shift, far_reachL: L.reach, far_reachR: R.reach,
      far_size: [this.width, this.height], far_t: t, far_way: way === 'fade' ? 1 : 0
    }
  }

  /**
   * Draw into the framebuffer and viewport that are set now. depth: also write and test depth, for near things
   * drawn before it. output: GLSL that changes the linear light `c` before it is written, for example
   * 'c=pow(c,vec3(1./2.2));'. Keep that text the same from picture to picture: every other text is another program.
   * Use 'fade' to compare with a crossfade. Invalidate cached WebGL state after drawing.
   */
  draw({ t, depth = true, way = 'place', area = null, output = '' }) {
    if (!(t >= 0 && t <= 1)) throw new RangeError('t must lie from 0 to 1')
    const gl = this.gl, uniforms = this.uniforms(t, way), s = this.#drawing(depth, output); s.use()
    const v = area ?? gl.getParameter(gl.VIEWPORT)
    for (const k of [gl.BLEND, gl.CULL_FACE, gl.SCISSOR_TEST, gl.STENCIL_TEST]) gl.disable(k)
    gl.colorMask(true, true, true, true)
    if (depth) { gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(true) } else gl.disable(gl.DEPTH_TEST)
    gl.bindVertexArray(this.empty)
    let unit = 0
    for (const [k, value] of Object.entries(uniforms)) {
      const at = s.at(k)
      if (value instanceof WebGLTexture) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, value); gl.bindSampler(unit, null); gl.uniform1i(at, unit++) }
      else if (Array.isArray(value)) gl.uniform2f(at, ...value)
      else if (k === 'far_way') gl.uniform1i(at, value)
      else gl.uniform1f(at, value)
    }
    gl.uniform4f(s.at('area'), v[0], v[1], 1 / v[2], 1 / v[3])
    gl.uniform2f(s.at('line'), this.line.a, this.line.b)
    gl.uniform1f(s.at('quadDepth'), depth && this.early ? Math.max(0, this.line.a - this.line.b * this.nearest * 1.001 - 1e-6) : 0)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    restState8(gl)
  }

  #text(depth, output) {
    return HEAD + (depth && this.early ? '#extension GL_EXT_conservative_depth : require\n' : '') + BASICS + GLSL + `
uniform vec4 area; uniform vec2 line; out vec4 o;
${depth && this.early ? 'layout(depth_greater) out float gl_FragDepth;' : ''}
void main(){
  vec4 seen=far_between((gl_FragCoord.xy-area.xy)*area.zw); vec3 c=seen.rgb;
  ${output}
  o=vec4(c,1.);
  ${depth ? 'gl_FragDepth=clamp(line.x-line.y*seen.a,0.,.9999998);' : ''}
}`
  }

  dispose() {
    const gl = this.gl
    if (!this.set) return
    for (const end of this.ends) {
      for (const k of ['colour', 'shift', 'reach']) if (end[k]) gl.deleteTexture(end[k])
      for (const f of Object.values(end.into ?? {})) gl.deleteFramebuffer(f)
    }
    if (!--this.set.layers) {
      for (const s of Object.values(this.set.programs)) s.drop()
      gl.canvas?.removeEventListener?.('webglcontextlost', this.set.forget)
      if (SETS.get(gl) === this.set) SETS.delete(gl)
    }
    gl.deleteVertexArray(this.empty); gl.deleteSampler(this.plain)
    this.ends = [{}, {}]; this.set = this.found = this.from = null
  }
}

function restState8(gl) {
  for (let i = 6; i < 8; i++) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, null) }
  const target = gl.getParameter(gl.FRAMEBUFFER_BINDING)
  restState(gl)
  gl.bindFramebuffer(gl.FRAMEBUFFER, target)
}
