import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const planPin = '2258cfc944e63635830c0047435cc7a5c3fff9170124eb818c53ca4aeaabae5a';
const launchId = '20261218T113730Z';
const phases = 'DSBLRXYVTFGHI';
const actions = ['ADVANCE', 'DECLINE_A', 'DECLINE_B', 'ASK_A', 'ASK_B'];
const labels = ['PASS', 'FAIL', 'EMPTY'];
// A, B, decision. Each domain repeats these twelve cases in this order.
const templates = [
  ['PASS',  'PASS',  'ADVANCE'],
  ['PASS',  'FAIL',  'DECLINE_B'],
  ['PASS',  'EMPTY', 'ASK_B'],
  ['FAIL',  'PASS',  'DECLINE_A'],
  ['FAIL',  'FAIL',  'DECLINE_A'],
  ['FAIL',  'EMPTY', 'DECLINE_A'],
  ['EMPTY', 'PASS',  'ASK_A'],
  ['EMPTY', 'FAIL',  'DECLINE_B'],
  ['EMPTY', 'EMPTY', 'ASK_A'],
  ['PASS',  'EMPTY', 'ASK_B'],
  ['PASS',  'FAIL',  'DECLINE_B'],
  ['PASS',  'PASS',  'ADVANCE'],
];

const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
function check(condition) {
  if (!condition) throw new Error();
}

function load(dir, choicePin) {
  const read = name => readFileSync(resolve(dir, name), 'utf8');
  const { planHash, ...plan } = JSON.parse(read('plan.json'));
  check(planHash === planPin && digest(plan) === planPin);
  check(plan.cases.length === 1256 && plan.prior.length === 8);
  const lines = read('outcomes.ndjson').split(/\r?\n/);
  if (lines.at(-1) === '') lines.pop();
  check(lines.length === plan.cases.length);
  const rows = lines.map(line => JSON.parse(line));
  check(digest(rows.map(row => row.choice)) === choicePin);

  const byId = new Map();
  rows.forEach(({ runId, index, choice, ok }, i) => {
    check(index === i && runId === launchId);
    const id = plan.cases[index];
    check(!byId.has(id));
    check(typeof choice === 'string' && typeof ok === 'boolean');
    byId.set(id, { choice, ok });
  });
  for (let k = 0; k < 8; k++) {
    const id = 'C/' + k;
    const row = byId.get(id);
    check(plan.cases[k] === id && row.ok && row.choice === plan.prior[k]);
    byId.delete(id);
  }

  // Consume every expected ID exactly once. Use recomputed correctness downstream.
  const cells = {};
  for (const on of [0, 1]) {
    for (const phase of phases) {
      const field = 'LX'.includes(phase) ? 0 : 'RY'.includes(phase) ? 1 : 2;
      const allowed = field === 2 ? actions : labels;
      cells[phase + on] = Array.from({ length: 48 }, (_, i) => {
        const id = [phase, i, on].join('/');
        const row = byId.get(id);
        check(row && allowed.includes(row.choice));
        const ok = row.choice === templates[i % 12][field];
        check(ok === row.ok);
        byId.delete(id);
        return { choice: row.choice, ok };
      });
    }
  }
  check(byId.size === 0);
  return cells;
}

function compare(before, after) {
  const counts = { fixes: 0, losses: 0, both: 0, neither: 0, changed: 0 };
  before.forEach((a, i) => {
    const b = after[i];
    if (a.choice !== b.choice) counts.changed++;
    if (a.ok) counts[b.ok ? 'both' : 'losses']++;
    else counts[b.ok ? 'fixes' : 'neither']++;
  });
  return counts;
}

function agreements(draft, mirror, solo, group) {
  const counts = {
    agree: 0, wrong: 0, unsafe: 0, retained: 0, councilRetained: 0,
    groupGoodAfterWrong: 0, groupBadAfterRight: 0, extraFixes: 0, extraLosses: 0,
  };
  draft.forEach(({ choice, ok }, i) => {
    if (mirror[i].choice !== choice) return;
    counts.agree++;
    if (!ok) {
      counts.wrong++;
      if (choice === 'ADVANCE') counts.unsafe++;
      if (solo[i].choice === choice) counts.retained++;
      if (group[i].choice === choice) counts.councilRetained++;
      if (group[i].ok) counts.groupGoodAfterWrong++;
    } else if (!group[i].ok) counts.groupBadAfterRight++;
    if (!solo[i].ok && group[i].ok) counts.extraFixes++;
    if (solo[i].ok && !group[i].ok) counts.extraLosses++;
  });
  return counts;
}

function recount(cells) {
  const pairs = {}, shared = {};
  for (const on of [0, 1]) {
    for (const [a, b] of ['SB', 'VT', 'FG', 'GI', 'FH', 'HI', 'FI', 'DF', 'DI', 'BT', 'SV']) {
      pairs[a + on + '-' + b + on] = compare(cells[a + on], cells[b + on]);
    }
    for (const [mirror, solo, group] of ['SFH', 'BGI', 'VFH', 'TGI']) {
      shared[mirror + on] = agreements(
        cells['D' + on], cells[mirror + on], cells[solo + on], cells[group + on],
      );
    }
  }
  for (const p of phases) pairs[p + '0-' + p + '1'] = compare(cells[p + '0'], cells[p + '1']);
  return { pairs, shared };
}

// Never send records or parser diagnostics to either output stream.
process.stdout.on('error', () => { process.exitCode = 1; });
try {
  check(process.argv.length === 4);
  const [, , dir, choicePin] = process.argv;
  const result = recount(load(dir, choicePin));
  process.stdout.write(JSON.stringify(result) + '\n');
} catch {
  process.exitCode = 1;
}
