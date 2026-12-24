# Wilgerlig portable

Use two views of a static background to interpolate a short horizontal camera slide. Keep the projection, direction, resolution and lighting fixed. Render moving objects and nearby details live. This standalone library leaves the game renderer unchanged.

## Try the CPU path

Copy `src/` as a unit. The modules need no external packages. Run `npm test` here with Node 22 or newer for the CPU and palette tests. They use synthetic pixel arrays and do not exercise a graphics card.

Both inputs are RGBA byte arrays with equal dimensions and row order. The camera moves right, so objects shift left. Estimate the shifts once per pair and reuse them for each frame.

```js
import { find, place } from './src/index.js'

export function makeSlide(left, right, width, height) {
  const shifts = find(left, right, width, height, { maxShift: 64 })
  return t => place(left, right, shifts, width, height, t)
}
```

Call the returned function with a fraction from 0 to 1. The result contains `data` and `holes`. The latter counts pixels where both interpolation weights vanish and the algorithm copies the nearer endpoint. At the midpoint it falls back to the right image. This count can be positive even at an exact endpoint. Compare with a held-out middle view to catch mismatches on repeated patterns and thin objects.

## Use WebGL 2

Use the same WebGL 2 context and pixel dimensions for the layer and both pairs of textures. Each endpoint supplies a linear colour texture and an ordinary perspective depth texture in the range 0 to 1. The layer needs renderable floating-point or half-float colour buffers. Start with default WebGL pixel transfer settings before capture and build, including four-byte alignment, zero row lengths and zero pixel and row skips for both packing and unpacking.

```js
import { FarLayer } from './src/index.js'

export function prepareLayer(gl, width, height, left, right, lens) {
  const layer = new FarLayer(gl, { width, height })
  try {
    layer.setEnd(0, { colour: left.colour, depth: left.depth, lens })
    layer.setEnd(1, { colour: right.colour, depth: right.depth, lens })
    layer.build()
    return layer
  } catch (error) {
    layer.dispose()
    throw error
  }
}
```

Supply `lens` with positive finite `near`, `far`, `focal` and `slide`. Use the same units for the clipping distances and slide length. The far distance must exceed the near distance. For a standard perspective matrix, focal length in image widths is half the horizontal projection scale.

Bind your destination framebuffer and viewport, render the near geometry with depth, then call `layer.draw({ t })`. The default output is linear. Apply your display transform once. The layer changes WebGL state, so rebind any state your renderer needs and invalidate its state cache. Call `layer.dispose()` when finished.

The default build uses depth. To estimate motion from colours, use `layer.build({ from: 'pictures' })` with depth still supplied. Both modes reject depth-derived shifts above 1,024 pixels after half-float storage. Picture search has a separate 254-pixel maximum. The automatic search adds a pixel of margin, so set `maxShift: 254` in the constructor if a 254-pixel search is required. Larger shifts cost more. Recapture the endpoints when the view turns, the slide changes or the background moves. Details hidden in both views cannot be recovered from this pair.

## Optional colour cycling

`neutral(entries)` subtracts the channel means from a list of at least two ordinary arrays of four finite numbers each. The channels are red, green, blue and tilt. `lookUp(neutral(entries), phase)` interpolates around the palette in turns. For a shader, `paletteTexture(gl, entries)` accepts the original entries. Bind the returned texture to the sampler `cycle_palette` in the `CYCLE` fragment shader snippet. Use a continuous index in turns and delete the texture when done.

The palette technique draws on Mark Ferrari's colour cycling and Joe Huckaby's BlendShift. The host supplies all scene content. This package contains only source, usage notes and tests.
