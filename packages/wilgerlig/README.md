# Wilgerlig · Soek en plaas

For WebGL 2, palette cycling and the corresponding JavaScript reference, see [Wilgerlig portable](portable/README.md). It has its own API and hole-counting rules.

A standalone CPU precomputation step for short, **parallel horizontal camera moves** through a static scene. Drop `stereo.mjs` into a browser module or Node project. No packages, network or GPU required. Run `node --test stereo.test.mjs` from this directory.

```js
import { prepareStereo } from './stereo.mjs'

// left and right are packed RGBA byte arrays, with identical row order.
const pair = prepareStereo(width, height, left, right)
const scratch = new Uint8Array(width * height * 4)
for (let i = 0; i <= 8; i++) {
  const { data, holes } = pair.frame(i / 8, scratch)
  // Upload or copy data here before scratch is reused.
  console.log(i, data.length, holes)
}
```

Capture two rectified views of the same scene with the same lighting, lens and orientation. Features move left as the camera moves right. Use separate pairs for direct and reflected views. Rebuild if their inputs change. Keep dynamic objects live. This package does not change the host game's geometry, world simulation or rendering pipeline.

- Supply Uint8Array or Uint8ClampedArray. RGB uses the input encoding. Byte four is proximity (higher is nearer). Set it to 255 for opaque RGB. Convert ordinary depth first. Transparency is unsupported.
- Matching compares luminance along each row in both directions. Options default to `{ maxDisparity: 64, radius: 3, threshold: 30, tolerance: 1 }` in pixels except threshold (mean absolute luminance difference out of 255). The window is 7 × 7 with replicated edges. The search is limited to the image width.
- Each view projects its best matches into the requested position in [0,1]. Larger disparities win collisions. Where both miss, RGB falls back to the rounded average at the same pixel and proximity to the larger byte. The hole count reports such fallbacks. Endpoints are exact copies with zero holes.
- Inputs are copied at setup. Each frame gets a new array unless an output buffer is supplied. Use a worker or bake offline. Matching cost grows with area and disparity range. Placement uses row scratch space. Large motion, disocclusions and changing reflections can leave artifacts.

## Verification scope

The local Wilgerlig comparison used nine positions per pair for the 1536 × 864 distant forest and 768 × 432 reflection. All 18 RGBA layers matched the saved reference byte for byte. Another 720 small frames matched the previous implementation. These are regression checks on the offline algorithm. They establish neither fidelity to a new real camera view nor a frame rate gain in the game. The scene assets and original laptop measurements stay outside this dependency-free module.
