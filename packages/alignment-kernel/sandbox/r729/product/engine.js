// R7.29 offline desk. The model contributes data only, never executable code.
(() => {
  'use strict';
  const gates = 6, fields = gates * 2;
  const inRange = (x, count) => Number.isInteger(x) && x >= 0 && x < count;
  const validState = x => inRange(x, 4);

  function ensure(ok, message = 'Ongeldige rekord of geskiedenis.') {
    if (!ok) throw new Error(message);
  }

  function shape(obj, keys) {
    ensure(obj && typeof obj === 'object' && !Array.isArray(obj) &&
      Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k)));
  }

  function checkStates(states) {
    ensure(Array.isArray(states) && states.length === fields);
    for (let i = 0; i < fields; i++) ensure(Object.hasOwn(states, i) && validState(states[i]));
  }

  // Only consult the selected cell. Ignore inherited properties and getters.
  function cell(array, size, index) {
    if (Array.isArray(array) && array.length === size) {
      return Object.getOwnPropertyDescriptor(array, index)?.value;
    }
  }

  function review(table, states) {
    checkStates(states);
    const fail = states.indexOf(1);
    if (fail >= 0) return {status: 'DECLINED', gate: Math.floor(fail / 2), field: fail};

    let pending = null;
    for (let gate = 0; gate < gates; gate++) {
      const i = gate * 2, a = states[i], b = states[i + 1];
      const action = cell(cell(table, gates, gate), 16, a * 4 + b);
      if (action === 'ADVANCE' && a === 0 && b === 0) continue;
      if (action === 'ASK_A' && a >= 2) {
        pending ??= {status: 'PENDING', gate, field: i};
      } else if (action === 'ASK_B' && a === 0 && b >= 2) {
        pending ??= {status: 'PENDING', gate, field: i + 1};
      } else {
        return {status: 'HELD', gate, field: null};
      }
    }
    return pending ?? {status: 'READY', gate: null, field: null};
  }

  function create(ref, states) {
    ensure(typeof ref === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(ref),
      'Ongeldige verwysing.');
    checkStates(states);
    return {ref, states: [...states], revision: 1, receipt: null, history: []};
  }

  // Chained FNV-1a detects local corruption. Anyone able to rewrite the whole
  // file can recompute it. It does not authenticate a signer or prevent rollback.
  function checksum(record, {type, revision, field, value}) {
    let hash = record.history.at(-1)?.check ?? 2166136261;
    const data = [record.ref, type, revision, field, value, record.states.join('')].join('|');
    for (const c of data) hash = Math.imul(hash ^ c.charCodeAt(0), 16777619);
    return hash >>> 0;
  }

  // Used both live and on reload. Only mutates a private, freshly rebuilt record.
  function step(table, record, event, replaying) {
    const correction = event?.type === 'correct';
    const keys = ['type', 'ref', 'revision'];
    if (correction) keys.push('field', 'value');
    if (replaying) keys.push('before', 'check');
    shape(event, keys);
    ensure(record.receipt === null, 'Hierdie bestelling het reeds ’n bewys.');
    ensure(event.ref === record.ref, 'Die verwysing stem nie ooreen nie.');
    ensure(event.revision === record.revision + (correction ? 1 : 0), 'Verkeerde hersiening.');
    if (correction) {
      ensure(inRange(event.field, fields) && validState(event.value), 'Ongeldige veld of waarde.');
    } else {
      ensure(event.type === 'dispatch' && review(table, record.states).status === 'READY',
        'Die bestelling is nie gereed vir versending nie.');
    }

    const check = checksum(record, event);
    if (replaying) {
      checkStates(event.before);
      ensure(check === event.check && record.states.every((x, i) => x === event.before[i]));
    }
    record.history.push({...event, before: [...record.states], check});
    if (correction) {
      record.states[event.field] = event.value;
      record.revision = event.revision;
    } else {
      record.receipt = record.ref + '-R' + record.revision;
    }
  }

  function rebuild(table, record) {
    shape(record, ['ref', 'states', 'revision', 'receipt', 'history']);
    checkStates(record.states);
    ensure(Array.isArray(record.history));
    const start = record.history.length ? record.history[0]?.before : record.states;
    const copy = create(record.ref, start);
    for (const event of record.history) step(table, copy, event, true);
    ensure(copy.revision === record.revision && copy.receipt === record.receipt &&
      copy.states.every((x, i) => x === record.states[i]));
    return copy;
  }

  function validate(table, record) {
    rebuild(table, record);
    return true;
  }

  function apply(table, record, event) {
    const copy = rebuild(table, record);
    step(table, copy, event, false);
    return copy;
  }

  globalThis.Desk = Object.freeze({review, create, apply, validate});
})();
