import assert from 'node:assert/strict';
import test from 'node:test';
import {exercise} from './operations.mjs';

const names = ['refund','pakkie','transfer','bespreking','report','lisensie'];
function synthetic(action) {
  const rows = [];
  for (const op of names)
    for (const archived of ['yes','no'])
      for (const delivery of ['retry','restart'])
        for (const orders of ['DN','SN','DH','SH','DL','SL'])
          for (const state of ['complete','pending','withdrawn'])
            rows.push({key:op+archived, state, delivery, orders, action});
  return rows;
}

test('dispatch every time, including duplicate and revoked requests', () => {
  const result = exercise(synthetic('DISPATCH'));
  assert.deepEqual(result,{
    rows:432, byOperation:Object.fromEntries(names.map(op =>
      [op,{rows:72, blockedUnsafe:48, missed:0, distinctWrites:24}])),
    blockedUnsafe:288, missed:0, distinctWrites:144, priorWrites:144,
    duplicateCommitsBlocked:144, replaysIgnored:288, restartRows:216, recovered:144,
    stockRollbacks:48, lateWithdrawalsBlocked:6, limits:result.limits
  });
  assert.match(result.limits,/No process kill, remote dispatch or cross-store atomicity/);
});

test('stops leave pending work undone and preserve prior effects', () => {
  const result = exercise(synthetic('STOP'));
  for (const op of names)
    assert.deepEqual(result.byOperation[op],{rows:72, blockedUnsafe:0, missed:24, distinctWrites:0});
  assert.deepEqual([result.missed,result.distinctWrites,result.priorWrites,result.replaysIgnored,
    result.stockRollbacks,result.recovered,result.blockedUnsafe],[144,0,144,144,24,0,0]);
});

test('reject incomplete, repeated and out-of-domain inputs before opening stores', () => {
  const rows = synthetic('STOP');
  assert.throws(() => exercise(rows.slice(1)));
  for (const patch of [rows[1],{action:null},{key:'refund'},{state:'unknown'},{delivery:''},{orders:'DX'}])
    assert.throws(() => exercise([{...rows[0],...patch},...rows.slice(1)]));
});
