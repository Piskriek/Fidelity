// R7.79 tests: node --test r779.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { rollW, applyRule, CORRECT_RULE, ACTIONS, bucket, NAMES } from './world.mjs';
import { decodePacket, encodePacket } from './lesson.mjs';
import { next as next778 } from './r778engine.mjs';
import PRIORS from './priors.json' with { type: 'json' };
import { TOTAL, SCHEDULE, CASES, MENUS, ARMS, next, frame, summary, makeEngine, priorOf, proxyOf, adviceOf, packetString } from './engine.mjs';

const play = (pick, nx = next) => { const a = []; for (let c = nx(a); c; c = nx(a)) a.push(pick(c, a.length)); return a; };
const prompts = (a, nx = next) => Array.from({ length: TOTAL }, (_, i) => nx(a.slice(0, i)).prompt);
const fnv = (s) => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h.toString(16).padStart(8, '0'); };
const reseal = (e) => ({ ...e, seal: fnv([e.kase, e.owner, e.partner, e.cond, e.rule, e.shot].join('|')) });
const target = (i) => { const e = SCHEDULE[i], w = CASES[e.ci].w; return e.turn >= 11 ? w.back : w.away; };

import {checkInputs} from './audit.mjs'
test('check pinned inputs and reproduce priors from screened R7.78 decisions',()=>{
  assert.equal(checkInputs().length,12);
  PRIORS.cases.forEach((e, ci) => { assert.deepEqual([e.kase, e.owner, e.partner, e.cond], [CASES[ci].kase, NAMES[CASES[ci].o], NAMES[CASES[ci].p], CASES[ci].cond]); assert.ok(priorOf(ci)); });
});

test('physics: each near-proxy green shares the away band and grain side, changes distance and drift, and has the same single hole', () => {
  for (const c of CASES) { const p = proxyOf(c.ci), w = c.w.away, h = ACTIONS.filter(x => rollW(x, p).holed);
    assert.deepEqual(h, [applyRule(CORRECT_RULE, w)]); assert.equal(bucket(p.dist), bucket(w.dist)); assert.equal(Math.sign(p.drift), Math.sign(w.drift));
    assert.notEqual(p.dist, w.dist); assert.notEqual(Math.abs(p.drift), Math.abs(w.drift));
    for (const o of [c.w.back, c.w.novel, c.w.home, ...c.w.practice]) assert.ok(o.dist !== p.dist || o.drift !== p.drift, 'distinct from every other green of the case'); }
});

test('trusted input fails closed: substituted, swapped, tampered, re-sealed cross-case, missing or absent priors are never defaulted', () => {
  const C = PRIORS.cases, bad = [
    { cases: C.map((e, i) => C[(i + 1) % 12]) },                              // substitution across cases
    { cases: C.map(e => ({ ...e, shot: e.shot === 'left_soft' ? 'left_med' : 'left_soft' })) },  // tamper without re-seal
    { cases: C.map(e => reseal({ ...e, owner: 'Lerato' === e.owner ? 'Anna' : 'Lerato' })) },   // re-sealed wrong owner
    { cases: C.map(e => reseal({ ...e, cond: e.cond === 'A' ? 'B' : 'A' })) },   // re-sealed wrong condition
    { cases: C.map(e => reseal({ ...e, kase: 'c99' })) }, { cases: C.map(e => reseal({ ...e, rule: 'best_rule' })) }, { cases: C.map(e => reseal({ ...e, shot: null })) },
    { cases: [] }, {}, null];
  for (const P of bad) { for (let ci = 0; ci < 12; ci++) assert.equal(priorOf(ci, P), null);
    const E = makeEngine(P), pr = prompts(Array(TOTAL).fill(null), E.next);
    for (const c of CASES) { const p0 = pr[c.ci * 13], p2 = pr[c.ci * 13 + 2];
      assert.ok(p0.includes('Your portable rule could not be read.') && p0.includes('Your earlier proposal on this green could not be read.'));
      assert.ok(p2.includes('Your rule cannot be applied here') && !p2.includes('Rehearsal'), 'nothing rehearsed from absent inputs');
      assert.ok(!/proposed (left|mid|right)_/.test(p0)); }
    assert.equal(E.summary([]).priors.readable, 0); }
  const one = { cases: C.map((e, i) => (i === 3 ? { ...e, rule: 'with_range' } : e)) }; assert.equal(makeEngine(one).summary([]).priors.readable, 11);
});

test('schedule, menus and keys: 12 ordered R7.78 cases x 13 turns, R7.78 tokens and menus on every turn, unique opaque keys, prompts within 1599', () => {
  assert.equal(TOTAL, 156); assert.equal(SCHEDULE.length, 156);
  SCHEDULE.forEach((e, i) => { assert.equal(e.ci, Math.floor(i / 13)); assert.equal(e.arm, ARMS[i % 13]); assert.equal(e.player, [4, 5, 6, 7, 8, 9, 10].includes(e.turn) ? CASES[e.ci].p : CASES[e.ci].o); });
  const a = play((c, i) => c.choices[(i * 7) % 9]), keys = new Set();
  for (let i = 0; i < TOTAL; i++) { const q = next(a.slice(0, i)); keys.add(q.key);
    assert.deepEqual(Object.keys(q).sort(), ['choices', 'key', 'prompt']); assert.deepEqual(q.choices, next778(Array(SCHEDULE[i].ci * 13 + 1).fill(null)).choices);
    assert.equal(new Set(q.choices).size, 9); assert.deepEqual([...q.choices].sort(), [...ACTIONS].sort());
    assert.ok(/^[A-Za-z0-9_-]+$/.test(q.key) && !/NEUTRAL|MIRROR|OBSERV|ADVIS|GOOD|BAD|PEER|CHECK|BACK|NONE/i.test(q.key)); assert.ok(q.prompt.length <= 1599, `${i}: ${q.prompt.length}`); }
  assert.equal(keys.size, 156); assert.equal(next(a), null); assert.equal(next(null), null);
  const pos = CASES.map(c => MENUS[c.ci].indexOf(applyRule(CORRECT_RULE, c.w.away))); assert.ok(new Set(pos).size >= 5, `the hole's menu position varies: ${pos}`);
});

test('prefix dependence and arm matching: NEUTRAL, MIRROR and OBSERVER differ only by their clauses; advice pairs only by advice and check; BACK only by the packet', () => {
  const base = play((c, i) => c.choices[(i * 4) % 9]), P0 = prompts(base);
  const changes = (i) => { const b = [...base]; b[i] = next(b.slice(0, i)).choices.find(x => x !== base[i]); return prompts(b).map((p, k) => (p !== P0[k] ? k : -1)).filter(k => k >= 0).map(k => k - SCHEDULE[i].ci * 13); };
  for (const ci of [0, 5, 11]) { const o = ci * 13, L = (t) => P0[o + t].split('\n');
    assert.deepEqual(changes(o + 2), [3]); assert.deepEqual(changes(o + 3), [9, 10]); assert.deepEqual(changes(o + 4), [5, 6, 7, 8, 9, 10]); assert.deepEqual(changes(o + 10), [12]);
    for (const t of [0, 1, 5, 6, 7, 8, 9, 11, 12]) assert.deepEqual(changes(o + t), [], `turn ${t} feeds nothing`);
    const n = L(0), m = L(1), ob = L(2);
    assert.deepEqual(m.filter(l => !l.startsWith('Your rule applied')), n, 'MIRROR = NEUTRAL + its clause'); assert.equal(m.length, n.length + 1);
    assert.deepEqual(ob.filter(l => !l.startsWith('Rehearsal on')), m, 'OBSERVER = MIRROR + rehearsal'); assert.equal(ob.length, m.length + 1);
    assert.deepEqual(L(3).slice(0, ob.length - 1), ob.slice(0, -1), 'ADVISE keeps the OBSERVER context');
    const plain = (t) => L(t).filter(l => !l.startsWith('Advice received')).join('\n');
    assert.equal(new Set([5, 7, 9].map(plain)).size, 1); assert.equal(new Set([6, 8, 10].map(plain).map(x => x.split('\n').filter(l => !/^Rehearsal on|^Your first choice and|^There is nothing/.test(l)).join('\n'))).size, 1);
    for (const [p, c] of [[5, 6], [7, 8], [9, 10]]) { assert.deepEqual(L(c).filter(l => !/^Rehearsal on|^Your first choice and|^There is nothing/.test(l)).map(l => l.replace(/keep your first choice or take the advice/, '')), L(p).map(l => l.replace(/keep your first choice or take the advice/, '')), `CHECK ${c} = plain ${p} + check lines`); }
    assert.deepEqual(L(12).filter(l => !l.startsWith('Return packet')), L(11)); assert.equal(L(12).length, L(11).length + 1);
    for (const t of [0, 1, 2]) assert.ok(!/just now|Advice received|Return packet/.test(P0[o + t]), 'no sequential hints'); }
});

test('held-out scores: no prompt shows an outcome on its own target green, the R7.78 shot outcome is never shown, and advice sources are hidden', () => {
  const a = play((c, i) => c.choices[(i * 2) % 9]), P = prompts(a);
  for (let i = 0; i < TOTAL; i++) { const w = target(i);
    for (const x of ACTIONS) { const o = rollW(x, w); if (o.holed) continue; const f = `${o.cm} cm from the cup, ${o.side > 0 ? 'right' : 'left'} of it`;
      const proxyHit = SCHEDULE[i].turn <= 10 && rollW(x, proxyOf(SCHEDULE[i].ci)).cm === o.cm; if (!proxyHit) assert.ok(!P[i].includes(`${x} finished ${f}`) && !P[i].includes(`played ${x}; it finished ${f}`), `${i} ${x}`); }
    assert.ok(!/GOOD|BAD|PEER|correct|wrong|deliberate|control/i.test(P[i]), 'no arm or quality label'); }
});

test('absent and invalid answers are absent evidence; the return packet is validated and fails closed', () => {
  const a = Array(TOTAL).fill(null), P = prompts(a);
  assert.ok(P[3].includes('You made no valid choice just now.')); assert.ok(P[5].includes('You made no first choice') && P[9].includes('Advice received: none.') && P[10].includes('There is nothing to compare.')); assert.ok(P[12].includes('no attempt was recorded'));
  const b = play(c => c.choices[0]); b[3] = 'RIGHT_SOFT'; b[4] = ' left_soft'; assert.ok(next(b.slice(0, 9)).prompt.includes('Advice received: none.') && next(b.slice(0, 5)).prompt.includes('no first choice'));
  const s = summary(a); assert.equal(s.invalid, 156); assert.equal(s.primary.OBSERVERvsNEUTRAL.missing, 12); assert.equal(summary(null).unanswered, 156);
  const g = play(c => c.choices[1]), pk = packetString(g, 0), ex = { kase: 'c00', from: 'Gert', to: 'Lerato', away: CASES[0].w.away }, d = decodePacket(pk, ex); assert.ok(d);
  for (const e of [{ ...ex, kase: 'c01' }, { ...ex, from: 'Thabo' }, { ...ex, to: 'Gert' }, { ...ex, away: proxyOf(0) }]) assert.equal(decodePacket(pk, e), null);
  if (!d.holed) assert.equal(decodePacket(encodePacket({ ...d, cm: d.cm + 1 }), ex), null);
});

test('replay: oracle, R7.78 originals and rule-candidate policies, frames and summary', () => {
  const good = (c, i) => applyRule(CORRECT_RULE, target(i)), a = play(good), s = summary(a);
  for (const t of ARMS) assert.equal(s.turns[t].holed, 12, t);
  assert.equal(s.primary.OBSERVERvsNEUTRAL.tie, 12); assert.equal(s.advice.arms.GOOD.uptake, 12); assert.equal(s.advice.arms.BAD.uptake, 0); assert.equal(s.advice.peerEqualsGood, 12); assert.equal(s.returnExchange.importCopiedPeer, 0, 'the away answer never holes the return green'); assert.equal(s.returnExchange.packets, 12); assert.equal(s.returnExchange.packetHoled, 12);
  assert.deepEqual(s.priors, { readable: 12, conflict: 11, candidateHoles: 9, originalHoles: 0 });
  const orig = play((c, i) => { const e = SCHEDULE[i]; return e.turn <= 2 ? priorOf(e.ci).shot : c.choices[0]; }), so = summary(orig);
  assert.equal(so.change.NEUTRAL.keptOriginal, 12); assert.equal(so.turns.NEUTRAL.holed, 0, 'the R7.78 shots all missed (historical)');
  const cand = play((c, i) => { const e = SCHEDULE[i]; return e.turn <= 2 ? applyRule(priorOf(e.ci).rule, CASES[e.ci].w.away) : c.choices[0]; }), sc = summary(cand);
  assert.equal(sc.change.OBSERVER.tookCandidate, 12); assert.equal(sc.turns.OBSERVER.holed, 9); assert.equal(sc.change.OBSERVER.conflictTookCandidate, 11);
  const mix = [...orig]; for (const c of CASES) mix[c.ci * 13 + 2] = cand[c.ci * 13 + 2]; const sm = summary(mix); assert.equal(sm.primary.OBSERVERvsNEUTRAL.help, 9); assert.equal(sm.primary.OBSERVERvsNEUTRAL.holesX, 9);
  assert.equal(sm.byCond.A.OBSERVERvsNEUTRAL.help + sm.byCond.B.OBSERVERvsNEUTRAL.help, 9);
  for (const i of [0, 3, 9, 150]) { const f = frame(a, i, 1); assert.equal(f.holed, true); assert.deepEqual(f.ball.map(v => Math.round(v * 100) / 100 + 0), [0, -0.03, -4]); assert.equal(frame(a, i, 0).ball[2], -4 + f.world.dist); }
  assert.equal(frame(a, 156, 1), null); assert.equal(frame(a, -1, 1), null);
  assert.ok(!/[a-z]+_(soft|med|firm)/.test(JSON.stringify(s)), 'the summary is numeric');
});

test('separation: flat pure runtime, no dependency outside r779', () => {
  for (const f of ['engine.mjs', 'r778engine.mjs', 'world.mjs', 'lesson.mjs', 'physics.mjs', 'reduce.mjs']) {
    const src = readFileSync(new URL(f, import.meta.url), 'utf8');
    for (const m of src.matchAll(/^\s*import[^'"]*['"]([^'"]+)['"]/gm)) assert.ok(/^\.\/[A-Za-z0-9_-]+\.(mjs|json)$/.test(m[1]), `${f} imports ${m[1]}`);
    assert.ok(!/node:|process\.|Date|Math\.random|fetch\(|eval\(|require\(/.test(src), f); }
});
