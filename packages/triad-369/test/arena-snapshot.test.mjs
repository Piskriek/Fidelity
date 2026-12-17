import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { runArenaNode } from '../src/arena_node.mjs';
import { stepGrowth } from '../src/arena_growth.mjs';

function fixture(t) {
  const syncDir = fs.mkdtempSync(path.join(os.tmpdir(), 'arena-snapshot-'));
  t.after(() => fs.rmSync(syncDir, { recursive: true, force: true }));
  const input = path.join(syncDir, 'triad_telemetry.json');
  const output = path.join(syncDir, 'arena_telemetry.json');
  const options = { syncDir, env: {} };
  fs.writeFileSync(input, JSON.stringify({ query: { id: 'initial', question: 'test' } }));
  fs.writeFileSync(output, '{}');
  return { input, output, options };
}

function blockRename(t, target, code, onBlock, count = Infinity) {
  const rename = fs.renameSync;
  let attempts = 0;
  t.mock.method(fs, 'renameSync', (from, to) => {
    if (to === target && ++attempts <= count) {
      onBlock?.();
      throw Object.assign(new Error('rename failed'), { code });
    }
    return rename(from, to);
  });
  return () => attempts;
}

function checkCleanup({ syncDir }) {
  assert.deepEqual(fs.readdirSync(syncDir).filter(file => file.endsWith('.tmp')), []);
}

test('snapshot fails immediately on a non-lock error and keeps the previous file', async t => {
  const { options, output } = fixture(t);
  const attempts = blockRename(t, output, 'ENOSPC');
  await assert.rejects(runArenaNode(options), { code: 'ENOSPC' });
  assert.equal(attempts(), 1);
  assert.equal(fs.readFileSync(output, 'utf8'), '{}');
  checkCleanup(options);
});

test('a persistent rename failure is bounded and keeps the old snapshot', { timeout: 5000 }, async t => {
  const { options, output } = fixture(t);
  const attempts = blockRename(t, output, 'EPERM');
  await assert.rejects(runArenaNode(options), { code: 'EPERM' });
  assert.equal(attempts(), process.platform === 'win32' ? 101 : 1);
  assert.equal(fs.readFileSync(output, 'utf8'), '{}');
  checkCleanup(options);
});

if (process.platform === 'win32') {
  test('Windows retries transient reader contention without deleting the old snapshot', async t => {
    const { options, output } = fixture(t);
    const attempts = blockRename(t, output, 'EPERM', () => assert.equal(fs.readFileSync(output, 'utf8'), '{}'), 2);
    const result = await runArenaNode(options);
    assert.equal(result.status, 'awaiting_reasoner');
    assert.equal(attempts(), 3);
    assert.equal(JSON.parse(fs.readFileSync(output, 'utf8')).lastQueryResponse.id, 'initial');
    checkCleanup(options);
  });

  for (const change of ['input', 'output', 'growth']) {
    test(`Windows rejects stale writes when ${change} changes before retry`, async t => {
      const { options, input, output } = fixture(t);
      const growth = change === 'growth';
      const target = growth ? path.join(options.syncDir, 'arena_growth_state.json') : output;
      if (growth) await stepGrowth(options);
      const newer = JSON.stringify({ query: { id: 'new', question: 'changed' } });
      const attempts = blockRename(t, target, 'EBUSY', () => {
        fs.writeFileSync(change === 'input' ? input : target, newer);
      }, 1);
      const reason = { input: /input changed/, output: /output changed/, growth: /Growth state changed/ };
      await assert.rejects(growth ? stepGrowth(options) : runArenaNode(options), reason[change]);
      assert.equal(attempts(), 1);
      assert.equal(fs.readFileSync(target, 'utf8'), change === 'input' ? '{}' : newer);
      checkCleanup(options);
    });
  }
}
