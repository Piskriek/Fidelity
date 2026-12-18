# R7.52 · A view from game coordinates

This adapter is an isolated sandbox module for an OpenWorldGolf developer. It makes no model calls and sends no data. It has no write path into the game or any player's memory. The local game copy uses `Pt = { x, y }` in tiles and exports `TILE_M` from the golf types module. The replay fixtures use two metres per tile. Supply the live game's actual constant and coordinate conventions.

```js
import {golfBallView, sideQuestion} from './perspective.mjs';

const view = golfBallView({
  tick: 12, ballTick: 12, visible: true,
  player: {x: 8, y: 4}, ball: {x: 7.8, y: 6},
  tileM: 2, northSign: 1, eyeM: 1.5, ballM: 0,
  yaw: 0, pitch: 0
});
// view has rightCm, forwardCm, upCm, side. No rendering.
const question = sideQuestion(view);
```

The host must authorise the viewer, supply only currently observable targets and determine occlusion. A field-of-view check cannot see through walls or resolve terrain. Tick numbers must refer to the same world snapshot. Set `northSign` to +1 when map Y increases north and −1 when it increases south. Heights are absolute metres in the same vertical reference. Supply the camera's yaw clockwise from north and pitch up, both in degrees. Defaults for the ball wrapper are a level camera, 90° × 60° viewing angles and 100 m range. For other authorised point targets, call `project` directly using metres, X east, Y north, Z up. Its normalised coordinates have positive up. This is a pinhole view of points, without roll.

If the target is excluded, details are missing, or its depth is invalid, expect null. The two-choice prompt also returns null for a centred target, including one that rounds to zero centimetres sideways. Keep that state out of a left/right question. The host remains responsible for game decisions.

Run `node --test perspective.test.mjs`. On Sol, `python -I -B compare.py` compares reconstructed request hashes with the private R7.49 log without invoking a model. This covers the 16 original constructed poses. It does not attest to new camera angles in live gameplay.
