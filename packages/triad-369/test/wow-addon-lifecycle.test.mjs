import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const cli = require.resolve('fengari-node-cli/src/lua-cli.js');
const root = fileURLToPath(new URL('../../..', import.meta.url));
const fixture = 'packages/triad-369/test/fixtures/wow-addon-lifecycle.lua';
const copies = ['packages/wow-syntropic', 'packages/triad-369/wow-syntropic'];
const scenarios = {
  optout: /consent, cleanup, cache and pause lifecycle passed/,
  persisted: /persisted consent starts a fresh session/,
  disabled: /disabled sampling does not gather identity until enabled/
};

test('addon mirrors contain identical files', () => {
  for (const name of ['Core.lua', 'Kinematics.lua', 'SomaticFlow.lua', 'UI.lua', 'FidelityWoW.toc', 'README.md']) {
    assert.deepEqual(fs.readFileSync(path.join(root, copies[0], name)), fs.readFileSync(path.join(root, copies[1], name)), name);
  }
});

for (const copy of copies) {
  for (const [scenario, marker] of Object.entries(scenarios)) {
    test(`mocked WoW lifecycle: ${copy} / ${scenario}`, () => {
      const result = spawnSync(process.execPath, [cli, fixture, copy, scenario], { cwd: root, encoding: 'utf8', timeout: 15000 });
      assert.equal(result.status, 0, result.stderr || result.stdout);
      assert.match(result.stdout, marker, result.stderr);
    });
  }
}
