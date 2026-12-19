// R7.78 bounded serialized lesson (Mirror rule + Observer checks) and return packet (peer attempt). Pinned to owner, case and route;
// any defect fails closed (null). No target action is ever part of a lesson. Pure; imports only the flat world module.
// V-code M1: the checksum is unkeyed, so decoding also recomputes every check and outcome from the expected worlds and physics.
import { applyRule, rollW } from './world.mjs';
export const MAX_BYTES = 1024;
const fnv = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h.toString(16).padStart(8, '0'); };
const seal = (body) => `${body}|${fnv(body)}`;
const open = (str) => { if (typeof str !== 'string' || str.length > MAX_BYTES) return null; const k = str.lastIndexOf('|'); if (k < 0) return null; const body = str.slice(0, k); return fnv(body) === str.slice(k + 1) ? body.split('|') : null; };
const ACT = /^(left|mid|right)_(soft|med|firm)$/, RULE = /^(against|with|straight)_(range|steady|inverse)$/, SGN = /^[+-]$/;
const NUM = { test: (x) => /^(0|[1-9]\d?)(\.\d{1,3})?$/.test(x) && String(Number(x)) === x };   // V-code L3: canonical numbers only
const same = (c, w, action) => { const o = rollW(action, w); return c.dist === w.dist && c.sign === Math.sign(w.drift) && c.action === action && c.holed === o.holed && c.cm === o.cm; };

/** lesson: { kase, owner, rule, checks: [{ dist, sign, action, holed, cm }] } (origin mirror+observer, route home>away) */
export function encodeLesson(l) {
  return seal(['L1', l.kase, l.owner, 'home>away', 'mirror+observer', l.rule, l.checks.map(c => `${c.dist};${c.sign > 0 ? '+' : '-'};${c.action};${c.holed ? 1 : 0};${c.cm}`).join('/'), l.checks.filter(c => !c.holed).length].join('|'));
}
export function decodeLesson(str, expect) {
  if (!expect || !Array.isArray(expect.practice) || expect.practice.length !== 3) return null;   // V-code L4
  const f = open(str); if (!f || f.length !== 8) return null;
  const [tag, kase, owner, route, origin, rule, checks, fails] = f;
  if (tag !== 'L1' || kase !== expect.kase || owner !== expect.owner || route !== 'home>away' || origin !== 'mirror+observer' || !RULE.test(rule)) return null;
  const cs = checks.split('/').map(c => c.split(';'));
  if (cs.length !== 3 || cs.some(c => c.length !== 5 || !NUM.test(c[0]) || !SGN.test(c[1]) || !ACT.test(c[2]) || !['0', '1'].includes(c[3]) || !/^\d{1,4}$/.test(c[4]) || (c[3] === '1') !== (c[4] === '0'))) return null;
  const out = cs.map(c => ({ dist: Number(c[0]), sign: c[1] === '+' ? 1 : -1, action: c[2], holed: c[3] === '1', cm: Number(c[4]) }));
  if (String(out.filter(c => !c.holed).length) !== fails) return null;
  if (!out.every((c, i) => same(c, expect.practice[i], applyRule(rule, expect.practice[i])))) return null;   // V-code M1
  return { kase, owner, rule, checks: out, fails: Number(fails) };
}

/** return packet: the partner's real attempt on the away world, carried back home: { kase, from, to, dist, sign, action, holed, cm, side, long }.
 *  Owner review: the finish side and length travel in the packet and are recomputed on decode (they were missing before the fix) */
const FIN = (p) => (p.holed ? '0;cup' : `${p.side > 0 ? 'R' : 'L'};${p.long ? 'past' : 'short'}`);
export function encodePacket(p) { return seal(['P1', p.kase, p.from, p.to, 'away>home', `${p.dist};${p.sign > 0 ? '+' : '-'}`, p.action, p.holed ? 1 : 0, p.cm, FIN(p)].join('|')); }
export function decodePacket(str, expect) {
  if (!expect || !expect.away) return null;   // V-code L4
  const f = open(str); if (!f || f.length !== 10) return null;
  const [tag, kase, from, to, route, world, action, holed, cm, fin] = f, ws = world.split(';'), [d, s] = ws; if (ws.length !== 2) return null;   // V-code L2
  if (tag !== 'P1' || kase !== expect.kase || from !== expect.from || to !== expect.to || route !== 'away>home' || !NUM.test(d || '') || !SGN.test(s || '') || !ACT.test(action)
    || !['0', '1'].includes(holed) || !/^\d{1,4}$/.test(cm) || (holed === '1') !== (cm === '0')) return null;
  if (!['0;cup', 'L;short', 'L;past', 'R;short', 'R;past'].includes(fin) || (fin === '0;cup') !== (holed === '1')) return null;
  const p = { kase, from, to, dist: Number(d), sign: s === '+' ? 1 : -1, action, holed: holed === '1', cm: Number(cm), side: fin[0] === 'R' ? 1 : fin[0] === 'L' ? -1 : 0, long: fin.endsWith('past') };
  const o = rollW(action, expect.away);
  return same(p, expect.away, action) && p.side === o.side && p.long === o.long ? p : null;   // side and length must be the real roll's   // V-code M1: the attempt must be the real roll on the real away green
}
