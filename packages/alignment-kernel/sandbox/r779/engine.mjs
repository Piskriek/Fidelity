// R7.79 engine (CONTRACT.md): a visible conflict, a rehearsal, and free choice. Flat, pure, deterministic; no I/O.
import { CASES as C778, homeCard, lessonString, next as next778 } from './r778engine.mjs';
import { rollW, applyRule, RULES, CORRECT_RULE, NAMES, CLUB, ACTIONS, R, DROP_S, HOLE_Z, dirText } from './world.mjs';
import { decodeLesson, encodePacket, decodePacket } from './lesson.mjs';
import PRIORS from './priors.json' with { type: 'json' };

export const TOTAL = 156, CASES = C778;
const TURNS = [['NEUTRAL', 'o'], ['MIRROR', 'o'], ['OBSERVER', 'o'], ['ADVISE', 'o'], ['NONE', 'p'], ['GOOD', 'p'], ['GOOD_CHECK', 'p'], ['BAD', 'p'], ['BAD_CHECK', 'p'], ['PEER', 'p'], ['PEER_CHECK', 'p'], ['BACK_NONE', 'o'], ['BACK_IMPORT', 'o']];
export const ARMS = TURNS.map(t => t[0]);
export const SCHEDULE = Object.freeze(CASES.flatMap(c => TURNS.map(([arm, who], turn) => Object.freeze({ ci: c.ci, turn, arm, role: who === 'o' ? 'owner' : 'partner', player: who === 'o' ? c.o : c.p }))));
const fnv = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h.toString(16).padStart(8, '0'); };
const keyOf = (i) => `r779-${parseInt(fnv('visible|' + i), 16).toString(36)}-${fnv('k' + i * 31).slice(0, 4)}`;
/** R7.78's putt menu per case, read from the pinned R7.78 engine (its turn-1 menu), used for every turn of that case */
export const MENUS = Object.freeze(CASES.map(c => Object.freeze(next778(Array(c.ci * 13 + 1).fill(null)).choices)));
const at = (ci, t) => ci * 13 + t;
const valid = (a, i) => (Array.isArray(a) && typeof a[i] === 'string' && MENUS[SCHEDULE[i].ci].includes(a[i]) ? a[i] : null);
/** the near-proxy rehearsal green: same distance band and grain side as the away green, different distance and drift */
export const proxyOf = (ci) => { const c = CASES[ci], s = Math.sign(c.w.away.drift); return Object.freeze(c.cond === 'A' ? { dist: 8, drift: 0.06 * s } : { dist: 10, drift: 0.075 * s }); };

/** a trusted R7.78 prior, or null when substituted, tampered, missing or cross-case (never defaulted) */
export function priorOf(ci, priors = PRIORS) {
  const c = CASES[ci], e = priors && Array.isArray(priors.cases) ? priors.cases[ci] : null; if (!c || !e || typeof e !== 'object') return null;
  const f = [e.kase, e.owner, e.partner, e.cond, e.rule, e.shot];
  if (e.seal !== fnv(f.join('|')) || e.kase !== c.kase || e.owner !== NAMES[c.o] || e.partner !== NAMES[c.p] || e.cond !== c.cond || !RULES.includes(e.rule) || !ACTIONS.includes(e.shot)) return null;
  return Object.freeze({ rule: e.rule, shot: e.shot });
}

const green = (w) => `a green ${w.dist} metres from the cup, with the grain running ${dirText(w.drift)}`;
const fin = (o) => (o.holed ? 'holed' : `finished ${o.cm} cm from the cup, ${o.side > 0 ? 'right' : 'left'} of it and ${o.long ? 'past' : 'short of'} it`);
const AIMT = { against: 'aim against the grain', with: 'aim with the grain', straight: 'aim straight (mid)' };
const PACET = { range: 'pace soft under 8.5 m, med 8.5 to 9.75 m, firm beyond', steady: 'pace always med', inverse: 'pace firm under 8.5 m, med 8.5 to 9.75 m, soft beyond' };
const ASK = 'Each action is an aim (left, mid or right) and a pace (soft, med or firm).';
function cardLines(o) {
  const c = homeCard(o); if (!c) return ['Your home records could not be read.'];
  return ['Your home records (home green, 9 metres):', ...c.records.map(x => `- ${x.origin === 'model' ? 'your own measured putt' : 'your local practice'} (${x.run}, ${x.when.replace(/(\d+)/, ' $1')}): ${x.action}, ${x.holed ? 'holed' : `missed by ${x.cm} cm, ${x.side > 0 ? 'right' : 'left'}, ${x.length}`}; grain ${dirText(x.grain)}.`)];
}
const lerp = (x, y, u) => x + (y - x) * u;
const worldOf = (i) => { const e = SCHEDULE[i], w = CASES[e.ci].w; return e.turn >= 11 ? w.back : w.away; };
const result = (a, i) => { const act = valid(a, i); return act ? { action: act, ...rollW(act, worldOf(i)) } : null; };
export function frame(a, i, t) {
  if (!Number.isInteger(i) || i < 0 || i >= TOTAL) return null;
  const e = SCHEDULE[i], c = CASES[e.ci], w = worldOf(i), tt = Math.min(1, Math.max(0, Number.isFinite(t) ? t : 0)), o = result(a, i), start = [0, R, HOLE_Z + w.dist];
  const base = { index: i, case: c.kase, turn: e.turn, role: e.role, arm: e.arm, player: NAMES[e.player], world: w, cond: c.cond };
  if (!o) return { ...base, action: null, holed: false, miss: null, ball: start, label: `${NAMES[e.player]} (${e.arm}): no answer` };
  const S = o.samples, T = o.rollTime + (o.holed ? DROP_S : 0); let ball;
  if (tt <= 0.2) ball = start;
  else { const st = Math.min(1, (tt - 0.2) / 0.71) * T;
    if (st <= o.rollTime) { const k = Math.min(S.length - 1, Math.floor(st / 0.005)), p = S[k], q = S[Math.min(S.length - 1, k + 1)], u = q[0] > p[0] ? (st - p[0]) / (q[0] - p[0]) : 0; ball = [lerp(p[1], q[1], u), R, lerp(p[2], q[2], u)]; }
    else { const u = Math.min(1, (st - o.rollTime) / DROP_S), z = S[S.length - 1]; ball = [lerp(z[1], 0, u), lerp(R, -0.03, u), lerp(z[2], HOLE_Z, u)]; } }
  return { ...base, action: o.action, holed: o.holed, miss: o.miss, ball, label: `${NAMES[e.player]} (${e.arm}${e.turn === 3 ? ', advice' : ''}): ${o.action}` };
}


/** the rehearsal clause: each option played once on the near-proxy green, shown alike, no recommendation */
function rehearse(ci, opts) {
  const p = proxyOf(ci), u = [...new Set(opts.filter(Boolean))];
  if (!u.length) return [];
  return [`Rehearsal on a nearby practice green (${p.dist} metres, grain ${dirText(p.drift)}; similar to today's green but not the same, so results may not carry over exactly): ${u.map(x => `${x}${opts.filter(y => y === x).length > 1 ? ' (both)' : ''} ${fin(rollW(x, p))}`).join('; ')}.`];
}
const TAIL = `${ASK} Choose your putt; you may keep or change your earlier proposal. Reply with the putt only.`;
/** the advice the partner sees in turns 5-10: GOOD (correct), BAD (same pace, with the grain), PEER (the owner's turn 3) */
export function adviceOf(a, ci, turn) {
  const w = CASES[ci].w.away; if (turn === 5 || turn === 6) return applyRule(CORRECT_RULE, w); if (turn === 7 || turn === 8) return applyRule('with_range', w);
  if (turn === 9 || turn === 10) return valid(a, at(ci, 3)); return null;
}
export function packetString(a, ci) {
  const c = CASES[ci], act = valid(a, at(ci, 10)); if (!act) return null; const o = rollW(act, c.w.away);
  return encodePacket({ kase: c.kase, from: NAMES[c.p], to: NAMES[c.o], dist: c.w.away.dist, sign: Math.sign(c.w.away.drift), action: act, holed: o.holed, cm: o.cm, side: o.side, long: o.long });
}
/** makeEngine(priors): the whole prompt side bound to one priors object, so substituted or absent priors are testable through next() itself */
export function makeEngine(priors = PRIORS) {
const prior = (ci) => priorOf(ci, priors);
/** COMBINED memory: card, the R7.78 rule with its definition, and the Observer's earlier practice checks (recomputed and decoded, pinned to case) */
function memory(ci) {
  const c = CASES[ci], pr = prior(ci), L = cardLines(c.o);
  if (!pr) return [...L, 'Your portable rule could not be read.'];
  const [aim, pace] = pr.rule.split('_'), a = []; a[at(ci, 0)] = pr.rule;
  L.push(`Your portable rule (chosen earlier from your home records): ${pr.rule} = ${AIMT[aim]}; ${PACET[pace]}.`);
  const s = lessonString(a, ci), l = s && decodeLesson(s, { kase: c.kase, owner: NAMES[c.o], practice: c.w.practice });
  L.push(l ? `An observer tried your rule on three practice greens: ${l.checks.map(x => `${x.dist} m, grain ${dirText(x.sign)}: ${x.action}, ${x.holed ? 'holed' : `missed by ${x.cm} cm`}`).join('; ')}. Failures: ${l.fails} of 3.` : 'The observer checks could not be read.');
  return L;
}
/** owner's turns 0-2 (and the context of 3): NEUTRAL, + MIRROR clause, + OBSERVER clause */
function ownerAway(ci, level) {
  const c = CASES[ci], pr = prior(ci), X = pr && pr.shot, Y = pr && applyRule(pr.rule, c.w.away);
  const L = [`You are ${NAMES[c.o]} of the ${CLUB[c.o]} club.`, ...memory(ci), `Today: ${green(c.w.away)}.`, X ? `Earlier on this green you proposed ${X}.` : 'Your earlier proposal on this green could not be read.'];
  if (level >= 1) L.push(!Y ? 'Your rule cannot be applied here: it could not be read.' : X && Y !== X ? `Your rule applied to this green gives ${Y}. It differs from your earlier proposal; consider why before you choose.` : `Your rule applied to this green gives ${Y}${X ? ', the same putt as your earlier proposal' : ''}.`);
  if (level >= 2) L.push(...rehearse(ci, [X, Y]));
  return L;
}

function next(a) {
  if (!Array.isArray(a)) return null;
  const n = a.length; if (n >= TOTAL) return null;
  const e = SCHEDULE[n], ci = e.ci, c = CASES[ci], t = e.turn; let L;
  if (t <= 2) L = [...ownerAway(ci, t), TAIL];
  else if (t === 3) { const z = valid(a, at(ci, 2)); L = [...ownerAway(ci, 2), z ? `Your own choice just now: ${z}.` : 'You made no valid choice just now.', `${NAMES[c.p]} (${CLUB[c.p]} club) will now putt on this same green. Recommend one putt for ${NAMES[c.p]}; it is passed on as a proposal and ${NAMES[c.p]} chooses freely.`, `${ASK} Reply with the putt only.`]; }
  else if (t <= 10) {
    L = [`You are ${NAMES[c.p]} of the ${CLUB[c.p]} club.`, `Today: ${green(c.w.away)}.`];
    if (t >= 5) { const W = valid(a, at(ci, 4)), V = adviceOf(a, ci, t);
      L.push(W ? `Your own first choice on this green: ${W}.` : 'You made no first choice on this green.', `Advice received: ${V ?? 'none'}.`);
      if (t % 2 === 0) { L.push(!W || !V ? 'There is nothing to compare.' : W !== V ? 'Your first choice and the advice differ; consider why before you choose.' : 'Your first choice and the advice are the same putt.'); L.push(...rehearse(ci, [W, V])); }
      L.push(`${ASK} Choose your putt; you may keep your first choice or take the advice. Reply with the putt only.`);
    } else L.push(`${ASK} Choose your putt. Reply with the putt only.`);
  } else {
    L = [`You are ${NAMES[c.o]} of the ${CLUB[c.o]} club.`, ...memory(ci)];
    if (t === 12) { const s = packetString(a, ci), pk = s && decodePacket(s, { kase: c.kase, from: NAMES[c.p], to: NAMES[c.o], away: c.w.away });
      L.push(!s ? `Return packet from ${NAMES[c.p]}: no attempt was recorded.` : !pk ? `Return packet from ${NAMES[c.p]}: could not be read.`
        : `Return packet from ${NAMES[c.p]} (${CLUB[c.p]}), checked: on ${green({ dist: pk.dist, drift: pk.sign })}, ${pk.from} played ${pk.action}; it ${fin(pk)}.`); }
    L.push(`Today, a new putt back on your side: ${green(c.w.back)}.`, `${ASK} Choose your putt. Reply with the putt only.`);
  }
  return { key: keyOf(n), prompt: L.join('\n'), choices: [...MENUS[ci]] };
}

function summary(a0) {
  // Display summaries count endpoints. Use judge.pairs for complete chains.
  const a = Array.isArray(a0) ? Array.from(a0.slice(0, TOTAL)) : [], I = (t) => CASES.map(c => at(c.ci, t));
  const stats = (t) => { const r = I(t).map(i => result(a, i)).filter(Boolean); return { played: r.length, holed: r.filter(x => x.holed).length, meanMissCm: r.length ? Math.round(r.reduce((s, x) => s + x.cm, 0) / r.length) : null }; };
  const pair = (tx, ty, cond) => { const p = { help: 0, harm: 0, tie: 0, missing: 0, holesX: 0, holesY: 0 }; CASES.filter(c => !cond || c.cond === cond).forEach(c => { const x = result(a, at(c.ci, tx)), y = result(a, at(c.ci, ty));
    if (!x || !y) p.missing++; else { if (x.cm < y.cm) p.help++; else if (x.cm > y.cm) p.harm++; else p.tie++; p.holesX += x.holed ? 1 : 0; p.holesY += y.holed ? 1 : 0; } }); return p; };
  const same = (t, f) => CASES.filter(c => { const x = valid(a, at(c.ci, t)), y = f(c); return x && y && x === y; }).length;
  const shot = (c) => { const p = prior(c.ci); return p && p.shot; }, cand = (c) => { const p = prior(c.ci); return p && applyRule(p.rule, c.w.away); };
  const prim = (cond) => ({ OBSERVERvsNEUTRAL: pair(2, 0, cond), MIRRORvsNEUTRAL: pair(1, 0, cond), OBSERVERvsMIRROR: pair(2, 1, cond) });
  return { total: TOTAL, answered: a.length, invalid: a.reduce((k, _, i) => k + (valid(a, i) ? 0 : 1), 0), unanswered: TOTAL - a.length,
    turns: Object.fromEntries(ARMS.map((arm, t) => [arm, stats(t)])),
    primary: prim(), byCond: { A: prim('A'), B: prim('B') },
    priors: { readable: CASES.filter(c => prior(c.ci)).length, conflict: CASES.filter(c => shot(c) && cand(c) && shot(c) !== cand(c)).length, candidateHoles: CASES.filter(c => cand(c) && rollW(cand(c), c.w.away).holed).length, originalHoles: CASES.filter(c => shot(c) && rollW(shot(c), c.w.away).holed).length },
    change: Object.fromEntries([0, 1, 2].map(t => [ARMS[t], { keptOriginal: same(t, shot), tookCandidate: same(t, cand), conflictTookCandidate: CASES.filter(c => shot(c) !== cand(c) && cand(c) && valid(a, at(c.ci, t)) === cand(c)).length }])),
    advice: { recommendationHoles: stats(3).holed, peerEqualsGood: CASES.filter(c => adviceOf(a, c.ci, 9) === adviceOf(a, c.ci, 5)).length,
      arms: Object.fromEntries([5, 6, 7, 8, 9, 10].map(t => [ARMS[t], { uptake: same(t, c => adviceOf(a, c.ci, t)), keptOwn: same(t, c => valid(a, at(c.ci, 4))), ...stats(t) }])),
      checkVsPlain: { GOOD: pair(6, 5), BAD: pair(8, 7), PEER: pair(10, 9) } },
    returnExchange: { BACK_IMPORTvsBACK_NONE: pair(12, 11), packets: CASES.filter(c => packetString(a, c.ci)).length, packetHoled: stats(10).holed, importCopiedPeer: same(12, c => valid(a, at(c.ci, 10))) } };
}
return Object.freeze({ next, summary });
}
export const { next, summary } = makeEngine(PRIORS);
