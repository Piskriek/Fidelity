import test from 'node:test';
import assert from 'node:assert/strict';
import './engine.js';

const {review, create, apply, validate} = globalThis.Desk;
const ref = 'RP-1001';
const clear = () => Array(12).fill(0);
const reload = data => JSON.parse(JSON.stringify(data));
const correct = (revision, field, value) => ({type: 'correct', ref, revision, field, value});
const dispatch = revision => ({type: 'dispatch', ref, revision});

// Synthetic contract fixture. Tests never supply replacement branches to the product.
const table = Array.from({length: 6}, () => [
  'ADVANCE', 'DECLINE', 'ASK_B', 'ASK_B',
  'DECLINE', 'DECLINE', 'DECLINE', 'DECLINE',
  'ASK_A',   'DECLINE', 'ASK_A', 'ASK_A',
  'ASK_A',   'DECLINE', 'ASK_A', 'ASK_A'
]);

test('all 96 active cells, including removal and wrong-action mutations', () => {
  for (let gate = 0; gate < 6; gate++) {
    for (let index = 0; index < 16; index++) {
      const states = clear();
      states[2 * gate] = Math.floor(index / 4);
      states[2 * gate + 1] = index % 4;
      const fail = states.indexOf(1);
      const unresolved = states.findIndex(x => x >= 2);
      const expected = fail >= 0 ? {status: 'DECLINED', gate, field: fail}
        : unresolved >= 0 ? {status: 'PENDING', gate, field: unresolved}
        : {status: 'READY', gate: null, field: null};
      const record = create(ref, states);
      assert.deepEqual(review(table, states), expected);
      if (expected.status === 'READY') {
        assert.equal(apply(table, record, dispatch(1)).receipt, 'RP-1001-R1');
      } else {
        assert.throws(() => apply(table, record, dispatch(1)));
      }

      for (const action of [null, 'ADVANCE', 'DECLINE', 'ASK_A', 'ASK_B']) {
        if (action === table[gate][index]) continue;
        const broken = reload(table);
        broken[gate][index] = action;
        assert.deepEqual(review(broken, states), fail >= 0 ? expected : {status: 'HELD', gate, field: null});
        assert.throws(() => apply(broken, record, dispatch(1)));
      }
    }
  }
});

test('any decisive veto outranks a hold, which outranks the first unresolved field', () => {
  const states = clear();
  states[1] = 3;
  states[2] = 2;
  assert.deepEqual(review(table, states), {status: 'PENDING', gate: 0, field: 1});
  const partial = reload(table);
  partial[3] = null;
  assert.deepEqual(review(partial, states), {status: 'HELD', gate: 3, field: null});
  for (let field = 0; field < 12; field++) {
    const veto = [...states];
    veto[field] = 1;
    assert.deepEqual(review(partial, veto), {status: 'DECLINED', gate: Math.floor(field / 2), field});
    assert.throws(() => apply(partial, create(ref, veto), dispatch(1)));
  }
});

test('only the current JSON data cell can authorise a gate', () => {
  const record = create(ref, clear());
  let called = false;
  const code = () => { called = true; return 'ADVANCE'; };
  const broken = reload(table);
  broken[1][1] = null;
  assert.equal(review(broken, record.states).status, 'READY');
  for (const value of ['code()', 'toString', {toString: code}, code, true, 0, undefined]) {
    broken[1][0] = value;
    assert.equal(review(broken, record.states).status, 'HELD');
    assert.throws(() => apply(broken, record, dispatch(1)));
  }
  Object.defineProperty(broken[1], 0, {get: code});
  assert.equal(review(broken, record.states).status, 'HELD');
  assert.equal(called, false);
  for (const invalid of [null, {}, [], table.slice(1), [...table, []], [...table.slice(1), ['ADVANCE']]]) {
    assert.equal(review(invalid, record.states).status, 'HELD');
    assert.throws(() => apply(invalid, record, dispatch(1)));
  }
});

test('invalid refs, malformed states, holes, and invalid field codes fail closed', () => {
  for (const id of ['', null, 1, ' ', ' A', '<img>', 'x'.repeat(65)]) {
    assert.throws(() => create(id, clear()));
  }
  for (const states of [null, {}, [], Array(12), clear().slice(1), [...clear(), 0]]) {
    assert.throws(() => create(ref, states));
    assert.throws(() => review(table, states));
  }
  const record = create(ref, clear());
  for (const value of [-1, 4, 1.5, Infinity, NaN, '0', false, null, undefined]) {
    const states = clear();
    states[11] = value;
    assert.throws(() => create(ref, states));
    assert.throws(() => review(table, states));
    assert.throws(() => apply(table, record, correct(2, 11, value)));
  }
  for (const field of [-1, 12, 2.5, NaN, '0', null, undefined]) {
    assert.throws(() => apply(table, record, correct(2, field, 1)));
  }
});

test('stale, foreign, skipped and malformed events cannot alter the source record', () => {
  const record = apply(table, create(ref, clear()), correct(2, 5, 0));
  const snapshot = reload(record);
  for (const event of [
    null, {}, {type: 'other', ref, revision: 2}, {...dispatch(2), field: 0},
    {...correct(3, 0, 0), extra: 1}, {...correct(3, 0, 0), ref: 'RP-1002'},
    {...dispatch(2), ref: 'RP-1002'}, dispatch(1), dispatch(3), dispatch('2'),
    correct(1, 0, 0), correct(2, 0, 0), correct(4, 0, 0), correct('3', 0, 0)
  ]) assert.throws(() => apply(table, record, event));
  assert.deepEqual(record, snapshot);
});

test('withdraw, correct, reload and dispatch once with independent history snapshots', () => {
  const states = clear();
  const first = create(ref, states);
  states[0] = 1;
  assert.deepEqual(first, {ref, states: clear(), revision: 1, receipt: null, history: []});
  const event = correct(2, 0, 1);
  const withdrawn = apply(table, first, event);
  event.value = 0;
  assert.equal(first.states[0], 0);
  assert.equal(review(table, withdrawn.states).status, 'DECLINED');
  assert.throws(() => apply(table, reload(withdrawn), dispatch(2)));
  const pending = apply(table, withdrawn, correct(3, 0, 3));
  const ready = apply(table, reload(pending), correct(4, 0, 0));
  const sent = apply(table, reload(ready), dispatch(4));
  assert.equal(ready.receipt, null);
  assert.equal(sent.receipt, 'RP-1001-R4');
  assert.equal(sent.history.length, 4);
  for (const record of [first, withdrawn, pending, ready, sent]) assert.equal(validate(table, reload(record)), true);
  withdrawn.history[0].before[0] = 1;
  assert.equal(pending.history[0].before[0], 0);
  assert.throws(() => apply(table, reload(sent), dispatch(4)));
  assert.throws(() => apply(table, reload(sent), correct(5, 0, 1)));
  const partial = reload(table);
  partial[5][0] = null;
  assert.throws(() => validate(partial, reload(sent)));
});

test('replay detects changed records, forged receipts and inconsistent histories', () => {
  const a = apply(table, create(ref, clear()), correct(2, 11, 2));
  const b = apply(table, a, correct(3, 11, 0));
  const sent = apply(table, b, dispatch(3));
  for (const change of [
    r => { r.ref = 'RP-1002'; }, r => { r.revision++; }, r => { r.states[9] = 1; },
    r => { r.receipt = null; }, r => { r.receipt = 'RP-1001-R1'; }, r => { r.extra = true; },
    r => { r.history[0].before[11] = 3; }, r => { r.history[0].check++; },
    r => { r.history[0].value = 1; }, r => { r.history[1].field = 1; },
    r => { r.history[1].ref = 'X'; }, r => { r.history[1].revision = 1; },
    r => { r.history[2].before[0] = 1; }, r => { r.history[2].extra = true; },
    r => { r.history = null; }, r => r.history.reverse(), r => r.history.pop(),
    r => r.history.push(r.history[2])
  ]) {
    const damaged = reload(sent);
    change(damaged);
    assert.throws(() => validate(table, damaged));
  }
  const forged = {...b, receipt: sent.receipt};
  assert.throws(() => apply(table, forged, dispatch(3)));
  b.history[0].before[11] = 3;
  assert.throws(() => apply(table, b, dispatch(3)));
});
