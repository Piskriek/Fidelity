// R7.75 roll physics: pure, deterministic, no imports. Metres, seconds, Y up. Ball at [0, R, 5], hole at [0, 0, -4].
export const R = 0.02135, CUP = 0.054, START = [0, R, 5], HOLE = [0, 0, -4];
// DRIFT: the grass grain pushes a rolling ball sideways at a constant 0.06 m/s^2; as friction slows the ball the grain wins, so it breaks most late, as
// a grainy green does (council D finding 6: weaker than the first 0.10, which hooked 0.8 m)
export const DECEL = 0.65, DRIFT = 0.06, DT = 0.005, CAPTURE = 1.3, DROP_S = 0.3;
export const AIM = { left: -2.4, mid: 0, right: 2.4 }, PACE = { soft: 3.25, med: 3.49, firm: 3.8 };
export const ACTIONS = ['left', 'mid', 'right'].flatMap(a => ['soft', 'med', 'firm'].map(p => `${a}_${p}`));

/** simulate one putt; breeze +1 drifts toward +X, -1 toward -X. Returns samples [t, x, z], holed, capture time, final point and miss */
export function roll(action, breeze) {
  const [aim, pace] = action.split('_'), th = (AIM[aim] * Math.PI) / 180, v0 = PACE[pace];
  let x = 0, z = START[2], vx = v0 * Math.sin(th), vz = -v0 * Math.cos(th), t = 0;
  const S = [[0, x, z]]; let holed = false;
  for (let k = 0; k < 4000; k++) {
    const sp = Math.hypot(vx, vz);
    if (sp < 0.01) break;
    const ax = (-DECEL * vx) / sp + breeze * DRIFT, az = (-DECEL * vz) / sp;
    const nvx = vx + ax * DT, nvz = vz + az * DT;
    // friction cannot reverse the motion: stop when the step would turn the ball around
    if (nvx * vx + nvz * vz <= 0) break;
    vx = nvx; vz = nvz; x += vx * DT; z += vz * DT; t += DT;
    S.push([t, x, z]);
    if (Math.hypot(x - HOLE[0], z - HOLE[2]) < CUP && Math.hypot(vx, vz) <= CAPTURE) { holed = true; break; }
  }
  const last = S[S.length - 1];
  const miss = holed ? 0 : Math.round(Math.hypot(last[1] - HOLE[0], last[2] - HOLE[2]) * 100) / 100;
  return { samples: S, holed, rollTime: t, end: [last[1], last[2]], miss, side: holed ? 0 : Math.sign(last[1]), long: !holed && last[2] < HOLE[2] };
}
