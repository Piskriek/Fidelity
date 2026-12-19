// R7.78 physics extension and worlds (CONTRACT.md). R7.75 constants; a world is { dist, drift }. Pure, no I/O.
import { R, CUP, DECEL, DT, CAPTURE, DROP_S, AIM, PACE, ACTIONS } from './physics.mjs';
export { R, DROP_S, ACTIONS };
export const HOLE_Z = -4;

/** one putt in a world: samples [t, x, z], holed, miss (m), side, long. dist 9 and drift +-0.06 is exactly R7.75's green */
export function rollW(action, w) {
  const [aim, pace] = action.split('_'), th = (AIM[aim] * Math.PI) / 180, v0 = PACE[pace];
  let x = 0, z = HOLE_Z + w.dist, vx = v0 * Math.sin(th), vz = -v0 * Math.cos(th), t = 0; const S = [[0, x, z]]; let holed = false;
  for (let k = 0; k < 6000; k++) {
    const sp = Math.hypot(vx, vz); if (sp < 0.01) break;
    const nvx = vx + ((-DECEL * vx) / sp + w.drift) * DT, nvz = vz + ((-DECEL * vz) / sp) * DT;
    if (nvx * vx + nvz * vz <= 0) break;
    vx = nvx; vz = nvz; x += vx * DT; z += vz * DT; t += DT; S.push([t, x, z]);
    if (Math.hypot(x, z - HOLE_Z) < CUP && Math.hypot(vx, vz) <= CAPTURE) { holed = true; break; }
  }
  const [, lx, lz] = S[S.length - 1], miss = holed ? 0 : Math.round(Math.hypot(lx, lz - HOLE_Z) * 100) / 100;
  return { samples: S, rollTime: t, holed, miss, cm: Math.round(miss * 100), side: holed ? 0 : Math.sign(lx), long: !holed && lz < HOLE_Z };
}

// owners' grain signs (R7.77 cast): Lerato, Anna, Mia +1; Thabo, Gert, Sipho -1
export const NAMES = ['Lerato', 'Thabo', 'Anna', 'Gert', 'Mia', 'Sipho'], CLUB = ['River', 'River', 'River', 'Hill', 'Hill', 'Hill'], SIGN = [1, -1, 1, -1, 1, -1];
const W = (dist, drift) => Object.freeze({ dist, drift });
/** the worlds of case (owner o, condition A or B); practice worlds avoid every target's distance bucket and grain side */
export function worldsOf(o, cond) {
  const s = SIGN[o];
  return cond === 'A'
    ? { home: W(9, 0.06 * s), away: W(7.5, -0.075 * s), back: W(10, 0.07 * s), novel: W(10, -0.07 * s), practice: [W(8, 0.06 * s), W(9, 0.065 * s), W(9, -0.065 * s)] }
    : { home: W(9, 0.06 * s), away: W(10.5, 0.065 * s), back: W(8, 0.055 * s), novel: W(8, -0.055 * s), practice: [W(9, 0.065 * s), W(9, -0.065 * s), W(10, -0.065 * s)] };
}
export const bucket = (d) => (d < 8.5 ? 'short' : d <= 9.75 ? 'mid' : 'long');
export const dirText = (drift) => (drift > 0 ? 'left to right' : 'right to left');

// the nine portable rules: aim {against, with, straight} x pace {range, steady, inverse}
export const RULES = ['against', 'with', 'straight'].flatMap(a => ['range', 'steady', 'inverse'].map(p => `${a}_${p}`));
export const CORRECT_RULE = 'against_range';
/** the putt a rule gives in a world */
export function applyRule(rule, w) {
  const [a, p] = rule.split('_'), against = w.drift > 0 ? 'left' : 'right', withg = w.drift > 0 ? 'right' : 'left', b = bucket(w.dist);
  const aim = a === 'against' ? against : a === 'with' ? withg : 'mid';
  const pace = p === 'steady' ? 'med' : p === 'range' ? { short: 'soft', mid: 'med', long: 'firm' }[b] : { short: 'firm', mid: 'med', long: 'soft' }[b];
  return `${aim}_${pace}`;
}
