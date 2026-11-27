import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { auditSavedVariablesFile, normalizeSavedVariables, parseLuaSource } from '../src/wow_adapter.mjs';

const require = createRequire(import.meta.url);
const luaCli = require.resolve('fengari-node-cli/src/lua-cli.js');
const root = fileURLToPath(new URL('../../..', import.meta.url));
const fixture = 'packages/triad-369/test/fixtures/wow-addon-lifecycle.lua';
const adapterCli = fileURLToPath(new URL('../src/wow_adapter.mjs', import.meta.url));

for (const addon of ['packages/wow-syntropic', 'packages/triad-369/wow-syntropic']) {
  test(`mocked addon exports round-trip through the adapter: ${addon}`, t => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wow-addon-roundtrip-'));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const generated = spawnSync(process.execPath, [luaCli, fixture, addon, 'roundtrip'], { cwd: root, encoding: 'utf8', timeout: 15000 });
    assert.equal(generated.status, 0, generated.stderr || generated.stdout);
    assert.match(generated.stdout, /mocked addon exports serialized/, generated.stderr);
    const account = name => path.join(dir, `account-${name}.lua`);
    const character = name => path.join(dir, `character-${name}.lua`);
    for (const line of generated.stdout.split('\n')) {
      const match = line.match(/^SAVED\|(\w+)\|(account|character)\|(.*)$/);
      if (match) fs.writeFileSync(match[2] === 'account' ? account(match[1]) : character(match[1]), match[3]);
    }
    for (const name of ['nominal', 'gap', 'invalid', 'stutter', 'paused', 'optout', 'reoptin']) {
      assert.ok(fs.existsSync(account(name)) && fs.existsSync(character(name)), `Missing ${name} export`);
    }
    const options = { mapScaleYards: { x: 1000, y: 1200 }, characterFile: character('nominal') };

    const nominal = normalizeSavedVariables(parseLuaSource(fs.readFileSync(account('nominal'), 'utf8')), options);
    assert.deepEqual(nominal.sessionData.trajectory.map(point => point.segment), [1, 1, 1, 1]);
    assert.equal(nominal.movementEvents.length, 1);
    assert.equal(nominal.sessionData.interrupts[0].confirmedInterrupt, true);
    assert.equal(nominal.sessionData.interrupts[0].reactionTimeMs, 200);
    assert.deepEqual(nominal.sessionData.castIntervals, [1100, 1350, 1200, 1450, 1300, 1500, 1250, 1700]);

    const unscaled = auditSavedVariablesFile(account('nominal'), { characterFile: character('nominal') });
    assert.equal(unscaled.density_review[1].status, 'insufficient_scale_metadata');
    assert.equal(unscaled.evidence_score, '2/3');
    assert.equal(unscaled.overall_verdict, 'INSUFFICIENT_EVIDENCE');
    const scaled = auditSavedVariablesFile(account('nominal'), options);
    assert.equal(scaled.character, 'MockCharacter');
    assert.equal(scaled.realm, 'MockRealm');
    assert.equal(scaled.density_review[1].status, 'no_kinematic_flag');
    assert.equal(scaled.evidence_score, '3/3');
    assert.equal(scaled.overall_verdict, 'NO_HEURISTIC_FLAGS');
    assert.equal(scaled.metrics.lyapunovFTLE, null);

    // Missing positions must not be silently bridged as a single trajectory.
    const gap = normalizeSavedVariables(parseLuaSource(fs.readFileSync(account('gap'), 'utf8')), options);
    assert.deepEqual(gap.sessionData.trajectory.map(point => point.segment), [1, 1, 1, 1, 2]);
    const gapAudit = auditSavedVariablesFile(account('gap'), options);
    assert.equal(gapAudit.density_review[1].status, 'multiple_sampling_segments');
    assert.equal(gapAudit.evidence_score, '2/3');

    const invalid = normalizeSavedVariables(parseLuaSource(fs.readFileSync(account('invalid'), 'utf8')), options);
    assert.deepEqual(invalid.sessionData.trajectory.map(point => point.segment), [1, 1, 1, 1, 2, 3]);
    assert.equal(auditSavedVariablesFile(account('invalid'), options).density_review[1].status, 'multiple_sampling_segments');

    const stutter = normalizeSavedVariables(parseLuaSource(fs.readFileSync(account('stutter'), 'utf8')), options);
    assert.deepEqual(stutter.sessionData.trajectory.map(point => point.segment), [1, 1, 1, 1, 2, 3, 4]);
    assert.equal(auditSavedVariablesFile(account('stutter'), options).density_review[1].status, 'multiple_sampling_segments');

    const paused = normalizeSavedVariables(parseLuaSource(fs.readFileSync(account('paused'), 'utf8')), options);
    assert.deepEqual(paused.sessionData.trajectory.map(point => point.segment), [1, 1, 1, 1, 2, 3, 4, 5]);
    assert.equal(paused.sessionData.castIntervals.at(-1), false);
    assert.equal(auditSavedVariablesFile(account('paused'), options).density_review[1].status, 'multiple_sampling_segments');

    const optoutAccount = parseLuaSource(fs.readFileSync(account('optout'), 'utf8'));
    const optoutCharacter = parseLuaSource(fs.readFileSync(character('optout'), 'utf8'));
    assert.equal(optoutAccount.FidelityWoW_Config.optIn, false);
    assert.deepEqual(Object.keys(optoutCharacter.FidelityWoW_Telemetry), []);
    const optoutAudit = auditSavedVariablesFile(account('optout'), { characterFile: character('nominal') });
    assert.equal(optoutAudit.overall_verdict, 'OPT_IN_REQUIRED');
    assert.equal(optoutAudit.character, null);
    const reoptin = normalizeSavedVariables(parseLuaSource(fs.readFileSync(account('reoptin'), 'utf8')), options);
    assert.deepEqual(reoptin.sessionData.trajectory.map(point => point.segment), [1]);
    assert.deepEqual(reoptin.sessionData.castIntervals, []);
    assert.deepEqual(reoptin.sessionData.interrupts, []);

    const cli = spawnSync(process.execPath, [adapterCli, account('nominal'), '--character-file', character('nominal'), '--map-scale-yards', '1000,1200'], { cwd: root, encoding: 'utf8' });
    assert.equal(cli.status, 0, cli.stderr);
    const cliAudit = JSON.parse(cli.stdout);
    assert.equal(cliAudit.overall_verdict, scaled.overall_verdict);
    assert.equal(cliAudit.metrics.kinematicDivergenceProxy, scaled.metrics.kinematicDivergenceProxy);
  });
}
