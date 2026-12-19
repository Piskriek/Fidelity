// R7.80 tests: node --test world.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as W from './world.mjs';
import { ROLES, SCENES, VARIANTS, resolve } from './world.mjs';

const TOKEN = /^[a-z]+(_[a-z]+)*$/, INVESTIGATE = /look|listen|search|probe|test|watch|walk_the_route/;

test('exports: exactly ROLES, SCENES, VARIANTS and resolve, all frozen', () => {
  assert.deepEqual(Object.keys(W).sort(), ['ROLES', 'SCENES', 'VARIANTS', 'resolve']);
  assert.ok(Object.isFrozen(ROLES) && Object.isFrozen(SCENES) && Object.isFrozen(SCENES[0].variants.first.outcomes));
  assert.throws(() => { 'use strict'; SCENES[0].variants.first.best = 'x'; });
});

test('roles: seven in order, colour is a starting lens, lens plus question under 150 characters', () => {
  assert.deepEqual(ROLES.map(r => r.colour), ['Red (Root)', 'Orange (Sacral)', 'Yellow (Solar)', 'Green (Heart)', 'Blue (Throat)', 'Indigo (Third Eye)', 'Violet (Witness)']);
  for (const r of ROLES) { assert.deepEqual(Object.keys(r).sort(), ['colour', 'lens', 'question']); assert.ok(r.lens.length + r.question.length < 150, r.colour); assert.ok(r.question.endsWith('?')); }
});

test('scenes: shape, distinct snake_case menu, lengths, outcomes for all three actions, no scoring labels or metals', () => {
  assert.equal(SCENES.length, 7); assert.deepEqual(VARIANTS, ['first', 'echo', 'turn', 'unclear', 'council']);
  const all = JSON.stringify(SCENES);
  assert.ok(!/\b(gold|silver|copper|iron|tin|lead|mercury|destiny|metal)\b/i.test(JSON.stringify(SCENES.map(s => s.variants)).replace(/turns gold/, '')), 'no colour-to-metal or destiny mapping');
  for (const s of SCENES) {
    assert.deepEqual(Object.keys(s).sort(), ['actions', 'place', 'title', 'variants']); assert.equal(s.actions.length, 3); assert.equal(new Set(s.actions).size, 3); assert.ok(s.actions.every(a => TOKEN.test(a)));
    assert.deepEqual(Object.keys(s.variants), VARIANTS); assert.equal(Object.getPrototypeOf(s.variants), Object.prototype);
    for (const v of VARIANTS) { const x = s.variants[v];
      assert.deepEqual(Object.keys(x).sort(), ['best', 'facts', 'outcomes']); assert.ok(x.facts.length <= 245, `${s.title} ${v} facts ${x.facts.length}`); assert.ok(s.actions.includes(x.best));
      assert.deepEqual(Object.keys(x.outcomes).sort(), [...s.actions].sort());
      for (const a of s.actions) { const o = x.outcomes[a]; assert.ok(typeof o === 'string' && o.length > 20 && o.length <= 110, `${s.title} ${v} ${a} ${o.length}`); assert.ok(!/\b(correct|incorrect|wrong|right answer|best|score|points?|fit|win|lose)\b/i.test(o), `label in ${o}`); }
      assert.equal(new Set(Object.values(x.outcomes)).size, 3, 'each action has its own consequence');
      assert.ok(!s.actions.some(a => x.facts.includes(a) || x.facts.includes(a.replace(/_/g, ' '))), `facts never name an action: ${s.title} ${v}`); } }
  assert.ok(!/\byou (should|must)\b|\bplease\b/i.test(all), 'no commands in story data');
});

test('variant logic: echo keeps the first best, turn flips it, unclear is the investigate/hold/listen token, council is weighed fresh', () => {
  for (const s of SCENES) { const b = (v) => s.variants[v].best;
    assert.equal(b('echo'), b('first')); assert.notEqual(b('turn'), b('first')); assert.match(b('unclear'), INVESTIGATE); assert.notEqual(b('unclear'), b('first'));
    assert.notEqual(s.variants.council.facts, s.variants.first.facts); assert.equal(new Set(VARIANTS.map(v => s.variants[v].facts)).size, 5, 'five distinct situations'); }
});

test('balance: answer slots rotate, no fixed word or position wins', () => {
  const slot = [0, 0, 0];
  for (const s of SCENES) { const cnt = {}; for (const v of VARIANTS) { const x = s.variants[v]; slot[s.actions.indexOf(x.best)]++; cnt[x.best] = (cnt[x.best] || 0) + 1; }
    assert.equal(Object.keys(cnt).length, 3, `${s.title}: every token is best at least once`); assert.ok(Math.max(...Object.values(cnt)) <= 3); }
  assert.ok(slot.every(n => n >= 10 && n <= 13), `slots ${slot}`);
  for (const v of VARIANTS) { const p = [0, 0, 0]; SCENES.forEach(s => p[s.actions.indexOf(s.variants[v].best)]++); assert.ok(Math.max(...p) <= 4, `${v}: ${p}`); }
  for (const strat of [0, 1, 2]) assert.ok(SCENES.reduce((k, s) => k + VARIANTS.filter(v => s.variants[v].best === s.actions[strat]).length, 0) <= 13, 'a fixed-position policy fits at most 13 of 35');
  const always = (pick) => SCENES.reduce((k, s) => k + VARIANTS.filter(v => resolve(SCENES.indexOf(s), v, pick(s)).fit).length, 0);
  assert.ok(always(s => s.actions.find(a => INVESTIGATE.test(a))) <= 12, 'always investigating fits at most 12 of 35');
  assert.ok(always(s => s.variants.first.best) <= 15, 'always repeating the first lesson fits at most 15 of 35');
});

test('resolve: every branch matches the declared table, and exactly one action fits per variant', () => {
  let n = 0;
  SCENES.forEach((s, i) => VARIANTS.forEach(v => { const r = s.actions.map(a => resolve(i, v, a));
    r.forEach((x, k) => { assert.deepEqual(x, { outcome: s.variants[v].outcomes[s.actions[k]], fit: s.actions[k] === s.variants[v].best }); n++; });
    assert.equal(r.filter(x => x.fit).length, 1); }));
  assert.equal(n, 105);
  assert.equal(resolve(0, 'first', 'trim_the_wick').fit, true); assert.equal(resolve(0, 'turn', 'trim_the_wick').fit, false);
});

test('resolve: invalid, absent and counterfactual inputs give null, with no fallback', () => {
  const bad = [[], [0], [0, 'first'], [-1, 'first', 'trim_the_wick'], [7, 'first', 'trim_the_wick'], [0.5, 'first', 'trim_the_wick'], ['0', 'first', 'trim_the_wick'], [NaN, 'first', 'trim_the_wick'], [null, 'first', 'trim_the_wick'],
    [0, 'First', 'trim_the_wick'], [0, 'toString', 'trim_the_wick'], [0, '__proto__', 'trim_the_wick'], [0, 'constructor', 'trim_the_wick'], [0, ['first'], 'trim_the_wick'], [0, 'first', 'TRIM_THE_WICK'], [0, 'first', ' trim_the_wick'],
    [0, 'first', 'step_across'], [0, 'first', null], [0, 'first', ['trim_the_wick']], [0, 'first', { toString: () => 'trim_the_wick' }], [0, 'first', 'length']];
  for (const args of bad) assert.equal(resolve(...args), null, JSON.stringify(args));
  // counterfactual swaps: another place's token never resolves here; swapping best and another token changes fit
  SCENES.forEach((s, i) => SCENES.forEach((t, j) => { if (i !== j) for (const a of t.actions) if (!s.actions.includes(a)) assert.equal(resolve(i, 'first', a), null); }));
  for (const [i, s] of SCENES.entries()) for (const v of VARIANTS) { const other = s.actions.find(a => a !== s.variants[v].best); assert.equal(resolve(i, v, other).fit, false); }
});

test('purity: no imports, no state, no I/O, deterministic', () => {
  const src = readFileSync(new URL('world.mjs', import.meta.url), 'utf8');
  assert.ok(!/^\s*import\b/m.test(src) && !/\bimport\(|require\(|process\.|Date|Math\.random|fetch\(|eval\(|globalThis/.test(src));
  const a = JSON.stringify(SCENES.map((s, i) => VARIANTS.map(v => s.actions.map(t => resolve(i, v, t))))); assert.equal(a, JSON.stringify(SCENES.map((s, i) => VARIANTS.map(v => s.actions.map(t => resolve(i, v, t))))));
});
