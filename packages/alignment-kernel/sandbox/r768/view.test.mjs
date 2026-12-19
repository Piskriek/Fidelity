import {test} from 'node:test';
import assert from 'node:assert/strict';
import {golfBallView} from '../r752/perspective.mjs';

test('one ball at one tick appears on opposite sides for facing viewers', () => {
  const shared = {
    tick: 7, ballTick: 7, visible: true, ball: Object.freeze({x: 1, y: 4}),
    tileM: 1, northSign: 1, eyeM: 1.5, ballM: 0
  };
  const northbound = {...shared, player: {x: 0, y: 0}, yaw: 0};
  const southbound = {...shared, player: {x: 0, y: 8}, yaw: 180};

  // The ball is one metre east of both viewers. East is left when facing south.
  assert.deepEqual(golfBallView(northbound), {rightCm: 100, forwardCm: 400, upCm: -150, side: 'right'});
  assert.deepEqual(golfBallView(southbound), {rightCm: -100, forwardCm: 400, upCm: -150, side: 'left'});
  assert.equal(golfBallView({...southbound, visible: false}), null);
  assert.equal(golfBallView({...northbound, tick: 8}), null);
});
