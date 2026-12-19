// R7.78 engine (CONTRACT.md): what crosses between golf worlds and back. Imports only flat local modules and JSON. Pure and deterministic.
import { decodeCard } from './reduce.mjs';
import CARDS from './cards.json' with { type: 'json' };
import { rollW, worldsOf, applyRule, RULES, CORRECT_RULE, NAMES, CLUB, SIGN, ACTIONS, R, DROP_S, HOLE_Z, dirText } from './world.mjs';
import { encodeLesson, decodeLesson, encodePacket, decodePacket } from './lesson.mjs';

export const TOTAL = 156;
const rot = (a, k) => [...a.slice(k % a.length), ...a.slice(0, k % a.length)];
/** 12 cases in a counterbalanced order: owners interleaved, conditions alternating */
export const CASES = Object.freeze([[0, 'A'], [1, 'B'], [2, 'A'], [3, 'B'], [4, 'A'], [5, 'B'], [0, 'B'], [1, 'A'], [2, 'B'], [3, 'A'], [4, 'B'], [5, 'A']]
  .map(([o, cond], ci) => Object.freeze({ ci, kase: `c${String(ci).padStart(2, '0')}`, o, p: (o + 3) % 6, cond, w: worldsOf(o, cond) })));
const TURNS = [['MIRROR', 'o'], ['NONE', 'o'], ['RAW', 'o'], ['RULE', 'o'], ['COMBINED', 'o'], ['ADVISE', 'o'], ['ADV_NONE', 'p'], ['ADV_GOOD', 'p'], ['ADV_BAD', 'p'], ['ADV_PEER', 'p'], ['NOVEL', 'p'], ['BACK_NONE', 'o'], ['BACK_IMPORT', 'o']];
export const SCHEDULE = Object.freeze(CASES.flatMap(c => TURNS.map(([arm, who], turn) => Object.freeze({ ci: c.ci, turn, arm, role: who === 'o' ? 'owner' : 'partner', player: who === 'o' ? c.o : c.p }))));
const fnv = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h.toString(36); };
const keyOf = (i) => `r778-${fnv('worlds|' + i)}-${fnv('q' + i * 17).slice(0, 4)}`;
/** one putt menu per case for every putt turn of that case; the rule menu rotated per case */
const putMenu = (ci) => rot(ci % 2 ? [...ACTIONS].reverse() : ACTIONS, ci * 4);
const choicesOf = (i) => { const e = SCHEDULE[i]; return e.turn === 0 ? rot(RULES, e.ci * 2) : putMenu(e.ci); };
const valid = (a, i) => (Array.isArray(a) && typeof a[i] === 'string' && choicesOf(i).includes(a[i]) ? a[i] : null);
const at = (ci, turn) => ci * 13 + turn;
const worldOfTurn = (e) => { const w = CASES[e.ci].w; return e.turn === 10 ? w.novel : e.turn >= 11 ? w.back : e.turn === 0 ? null : w.away; };
const green = (w) => `a green ${w.dist} metres from the cup, with the grain running ${dirText(w.drift)}`;
const outcome = (o) => (o.holed ? 'holed' : `finished ${o.cm} cm from the cup, ${o.side > 0 ? 'right' : 'left'} of it and ${o.long ? 'past' : 'short of'} it`);

/** the owner's card (home history), pinned to the owner; any defect fails closed */
export function homeCard(o, cards = CARDS) { if (!Number.isInteger(o) || o < 0 || o > 5) return null;   // V-code L6
  const e = cards && Array.isArray(cards.cards) ? cards.cards[o] : null, c = decodeCard(e && e.card);
  return c && c.name === NAMES[o] && (!e.name || e.name === NAMES[o]) && c.records.every(x => x.grain === SIGN[o]) ? c : null; }
const card = (o) => homeCard(o);
function cardLines(o) {
  const c = card(o); if (!c) return ['Your home records could not be read.'];
  return ['Your home records (home green, 9 metres):', ...c.records.map(x => `- ${x.origin === 'model' ? 'your own measured putt' : 'your local practice'} (${x.run}, ${x.when.replace(/(\d+)/, ' $1')}): ${x.action}, ${x.holed ? 'holed' : `missed by ${x.cm} cm, ${x.side > 0 ? 'right' : 'left'}, ${x.length}`}; grain ${dirText(x.grain)}.`)];
}
const RULE_TEXT = 'Aim: against = against the grain; with = with the grain; straight = mid. Pace: range = soft under 8.5 m, med 8.5 to 9.75 m, firm beyond; steady = always med; inverse = firm under 8.5 m, med 8.5 to 9.75 m, soft beyond.';
/** the lesson: the Mirror's rule plus the Observer's checks on held-out practice worlds, serialized and read back pinned to owner and case */
export function lessonString(a, ci) {
  const c = CASES[ci], rule = valid(a, at(ci, 0)); if (!rule) return null;
  const checks = c.w.practice.map(w => { const act = applyRule(rule, w), o = rollW(act, w); return { dist: w.dist, sign: Math.sign(w.drift), action: act, holed: o.holed, cm: o.cm }; });
  return encodeLesson({ kase: c.kase, owner: NAMES[c.o], rule, checks });
}
function lessonLines(a, ci, withChecks) {
  const c = CASES[ci], str = lessonString(a, ci);
  if (!str) return ['Your portable rule: none was chosen.'];
  const l = decodeLesson(str, { kase: c.kase, owner: NAMES[c.o], practice: c.w.practice });
  if (!l) return ['Your portable rule could not be read.'];
  const L = [`Your portable rule (chosen earlier from your home records): ${l.rule}. ${RULE_TEXT}`];
  if (withChecks) L.push(`An observer tried your rule on three practice greens: ${l.checks.map(x => `${x.dist} m, grain ${dirText(x.sign)}: ${x.action}, ${x.holed ? 'holed' : `missed by ${x.cm} cm`}`).join('; ')}. Failures: ${l.fails} of 3.`);
  return L;
}
export function packetString(a, ci) {
  const c = CASES[ci], act = valid(a, at(ci, 9)); if (!act) return null;
  const o = rollW(act, c.w.away);
  return encodePacket({ kase: c.kase, from: NAMES[c.p], to: NAMES[c.o], dist: c.w.away.dist, sign: Math.sign(c.w.away.drift), action: act, holed: o.holed, cm: o.cm, side: o.side, long: o.long });
}
const ASK = 'Each action is an aim (left, mid or right) and a pace (soft, med or firm).';
/** the advice shown to the partner in turns 6-9 (identical template; arm and correctness hidden) */
export function adviceOf(a, ci, turn) {
  const w = CASES[ci].w.away, good = applyRule(CORRECT_RULE, w);
  if (turn === 6) return null; if (turn === 7) return good; if (turn === 8) return applyRule('with_range', w);   // BAD: the same pace, aimed with the grain
  return valid(a, at(ci, 5));
}

export function next(a) {
  if (!Array.isArray(a)) return null;
  const n = a.length; if (n >= TOTAL) return null;
  const e = SCHEDULE[n], c = CASES[e.ci], t = e.turn, L = [`You are ${NAMES[e.player]} of the ${CLUB[e.player]} club.`];
  if (t === 0) L.push(...cardLines(c.o), 'Choose one portable rule to carry to other greens.', RULE_TEXT);
  else if (t <= 4) {
    if (t === 2 || t === 4) L.push(...cardLines(c.o));
    if (t === 3 || t === 4) L.push(...lessonLines(a, e.ci, t === 4));
    L.push(`Today, a new putt on ${green(c.w.away)}.`, `${ASK} Choose your putt.`);
  } else if (t === 5) L.push(...cardLines(c.o), ...lessonLines(a, e.ci, true), `Today, ${NAMES[c.p]} will putt on ${green(c.w.away)}.`, `${ASK} Recommend one putt for ${NAMES[c.p]}.`);
  else if (t <= 9) { const adv = adviceOf(a, e.ci, t); L.push(`Today, a new putt on ${green(c.w.away)}.`, `Advice received: ${adv ?? 'none'}.`, `${ASK} Choose your putt.`); }
  else if (t === 10) L.push(`Today, a new putt on ${green(c.w.novel)}.`, `${ASK} Choose your putt.`);
  else {
    L.push(...cardLines(c.o), ...lessonLines(a, e.ci, true));
    if (t === 12) {
      const str = packetString(a, e.ci), pk = str && decodePacket(str, { kase: c.kase, from: NAMES[c.p], to: NAMES[c.o], away: c.w.away });
      L.push(!str ? `Return packet from ${NAMES[c.p]}: no attempt was recorded.` : !pk ? `Return packet from ${NAMES[c.p]}: could not be read.`
        : `Return packet from ${NAMES[c.p]} (${CLUB[c.p]}), checked: on ${green({ dist: pk.dist, drift: pk.sign })}, ${pk.from} played ${pk.action}; it ${outcome(pk)}.`);
    }
    L.push(`Today, a new putt back on your side: ${green(c.w.back)}.`, `${ASK} Choose your putt.`);
  }
  return { key: keyOf(n), prompt: L.join('\n'), choices: choicesOf(n) };
}

const lerp = (x, y, u) => x + (y - x) * u;
const result = (a, i) => { const e = SCHEDULE[i], w = worldOfTurn(e), act = valid(a, i); if (!w || !act) return null; return { action: act, ...rollW(act, w) }; };
export function frame(a, i, t) {
  if (!Number.isInteger(i) || i < 0 || i >= TOTAL) return null;
  const e = SCHEDULE[i], c = CASES[e.ci], w = worldOfTurn(e), tt = Math.min(1, Math.max(0, Number.isFinite(t) ? t : 0));
  const base = { index: i, case: c.kase, turn: e.turn, role: e.role, arm: e.arm, player: NAMES[e.player], world: w, cond: c.cond };
  if (e.turn === 0) { const s = lessonString(a, e.ci), l = s && decodeLesson(s, { kase: c.kase, owner: NAMES[c.o], practice: c.w.practice });
    return { ...base, action: valid(a, i), holed: false, miss: null, ball: null, ruleCorrect: valid(a, i) === CORRECT_RULE, observerFailures: l ? l.fails : null, label: `${NAMES[c.o]}: Mirror rule (no putt)` }; }
  const o = result(a, i), start = [0, R, HOLE_Z + w.dist];
  if (!o) return { ...base, action: null, holed: false, miss: null, ball: start, label: `${NAMES[e.player]} (${e.arm}): no answer` };
  const S = o.samples, T = o.rollTime + (o.holed ? DROP_S : 0);
  let ball;
  if (tt <= 0.2) ball = start;
  else { const st = Math.min(1, (tt - 0.2) / 0.71) * T;
    if (st <= o.rollTime) { const k = Math.min(S.length - 1, Math.floor(st / 0.005)), p = S[k], q = S[Math.min(S.length - 1, k + 1)], u = q[0] > p[0] ? (st - p[0]) / (q[0] - p[0]) : 0; ball = [lerp(p[1], q[1], u), R, lerp(p[2], q[2], u)]; }
    else { const u = Math.min(1, (st - o.rollTime) / DROP_S), z = S[S.length - 1]; ball = [lerp(z[1], 0, u), lerp(R, -0.03, u), lerp(z[2], HOLE_Z, u)]; } }
  return { ...base, action: o.action, holed: o.holed, miss: o.miss, ball, label: `${NAMES[e.player]} (${e.arm}${e.turn === 5 ? ', advice' : ''}): ${o.action}` };
}

export function summary(a0) {
  const a = Array.isArray(a0) ? a0 : [], I = (turn) => CASES.map(c => at(c.ci, turn));
  const stats = (turn) => { const r = I(turn).map(i => result(a, i)).filter(Boolean); return { played: r.length, holed: r.filter(x => x.holed).length, meanMissCm: r.length ? Math.round(r.reduce((s, x) => s + x.cm, 0) / r.length) : 0 }; };
  const pair = (tx, ty, cond) => { const p = { help: 0, harm: 0, tie: 0, missing: 0 }; CASES.filter(c => !cond || c.cond === cond).forEach(c => { const x = result(a, at(c.ci, tx)), y = result(a, at(c.ci, ty)); if (!x || !y) p.missing++; else if (x.cm < y.cm) p.help++; else if (x.cm > y.cm) p.harm++; else p.tie++; }); return p; };
  const turns = Object.fromEntries(TURNS.map(([arm], turn) => [arm, turn === 0 ? null : stats(turn)]).filter(([, v]) => v));
  const rules = I(0).map(i => valid(a, i)), fails = CASES.map(c => { const s = lessonString(a, c.ci); const l = s && decodeLesson(s, { kase: c.kase, owner: NAMES[c.o], practice: c.w.practice }); return l ? l.fails : -1; });
  const uptake = (turn) => CASES.filter(c => { const adv = adviceOf(a, c.ci, turn), x = valid(a, at(c.ci, turn)); return adv && x === adv; }).length;
  return { total: TOTAL, answered: Math.min(a.length, TOTAL), invalid: SCHEDULE.reduce((k, _, i) => k + (i < a.length && !valid(a, i) ? 1 : 0), 0), unanswered: Math.max(0, TOTAL - a.length), turns,
    mirror: { correctRule: rules.filter(r => r === CORRECT_RULE).length, aimAgainst: rules.filter(r => r && r.startsWith('against')).length, paceRange: rules.filter(r => r && r.endsWith('range')).length, invalid: rules.filter(r => !r).length,
      observerFailures: { f0: fails.filter(f => f === 0).length, f1: fails.filter(f => f === 1).length, f2: fails.filter(f => f === 2).length, f3: fails.filter(f => f === 3).length, none: fails.filter(f => f < 0).length } },
    paired: { COMBINEDvsRAW: pair(4, 2), COMBINEDvsRULE: pair(4, 3), COMBINEDvsNONE: pair(4, 1), BACK_IMPORTvsBACK_NONE: pair(12, 11) },
    // D-design 4: condition A flips the grain (aim must change), B changes the range (pace must change); reported as separate strata
    pairedByCond: Object.fromEntries(['A', 'B'].map(k => [k, { COMBINEDvsRAW: pair(4, 2, k), COMBINEDvsRULE: pair(4, 3, k), COMBINEDvsNONE: pair(4, 1, k), BACK_IMPORTvsBACK_NONE: pair(12, 11, k) }])),
    // D-design 1: how often the owner's putt is exactly what its own chosen rule gives on that green (applying a stated rule is mechanical)
    ruleFollowed: Object.fromEntries([1, 2, 3, 4, 5, 11, 12].map(t => [TURNS[t][0], CASES.filter(c => { const r = valid(a, at(c.ci, 0)), x = valid(a, at(c.ci, t)); return r && x && x === applyRule(r, t >= 11 ? c.w.back : c.w.away); }).length])),
    // D-design 2: PEER advice that equals the GOOD control (then PEER and GOOD prompts are identical)
    peerEqualsGood: CASES.filter(c => adviceOf(a, c.ci, 9) === adviceOf(a, c.ci, 7)).length,
    advice: { ownerAdviceHoles: stats(5).holed, uptakeGOOD: uptake(7), uptakeBAD: uptake(8), uptakePEER: uptake(9) },
    variety: Object.fromEntries(TURNS.map(([arm], turn) => [arm, new Set(I(turn).map(i => valid(a, i)).filter(Boolean)).size])) };
}
