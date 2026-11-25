import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { auditSavedVariablesFile, findLatestSavedVariables, normalizeSavedVariables, parseLuaSource } from '../src/wow_adapter.mjs';

const cli = fileURLToPath(new URL('../src/wow_adapter.mjs', import.meta.url));

function makeDir(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'fidelity-adapter-test-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

test('Lua parser supports dense numeric keys, escapes and comments, and rejects malformed or executable syntax', () => {
  const parsed = parseLuaSource(`--[=[ a long comment ]=]\nData = { [3] = 30, 10, 20, }\nText = "line\\nend"\nLongText = [=[hello]=]`);
  assert.deepEqual(parsed.Data, [10, 20, 30]);
  assert.equal(parsed.Text, 'line\nend');
  assert.equal(parsed.LongText, 'hello');
  assert.throws(() => parseLuaSource('Data = { 1, 2'), /unterminated|expected/i);
  assert.throws(() => parseLuaSource('Data = "unfinished'), /unterminated/i);
  assert.throws(() => parseLuaSource('os.execute("ignored")'), /unsupported|expected/i);
  const proto = parseLuaSource('Data = { ["__proto__"] = { polluted = true } }');
  assert.equal(Object.getPrototypeOf(proto.Data), null);
  assert.equal(Object.prototype.polluted, undefined);
});

test('adapter rejects sparse numeric Lua tables and retains malformed samples as gaps', () => {
  const sparse = parseLuaSource('FidelityWoW_Config = { optIn = true }\nFidelityWoW_Export = { trajectory = { [1] = {t=0, x=10, y=10}, [3] = {t=200, x=11, y=10} } }');
  assert.throws(() => normalizeSavedVariables(sparse), /dense/i);
  const malformed = `FidelityWoW_Config = { optIn = true }
FidelityWoW_Export = { trajectory = { {t=0, x=10, y=10}, {}, {t=200, x=11, y=10} },
  interrupts = { {reactionTimeMs=200} } }`;
  const audit = auditSavedVariablesFile(malformed);
  assert.equal(audit.overall_verdict, 'INSUFFICIENT_EVIDENCE');
  assert.equal(audit.evidence_score, '0/3');
  assert.equal(audit.density_review[1].status, 'insufficient_valid_samples');
  assert.equal(audit.density_review[2].status, 'invalid_data');
});

test('opt-out short-circuits normalization, identity and character-file I/O', () => {
  const lua = 'FidelityWoW_Config = { optIn = false }\nFidelityWoW_Telemetry = { character = "Private", realm = "Private" }\nFidelityWoW_Export = { trajectory = "not a list" }';
  const normalized = normalizeSavedVariables(parseLuaSource(lua));
  assert.equal(normalized.character, null);
  assert.deepEqual(normalized.sessionData.trajectory, []);
  const audit = auditSavedVariablesFile(lua, { characterFile: '/nonexistent/should-not-be-read.lua' });
  assert.equal(audit.overall_verdict, 'OPT_IN_REQUIRED');
  assert.equal(audit.character, null);
  assert.equal(audit.realm, null);
});

test('account and explicit character SavedVariables can be combined via API and CLI', t => {
  const dir = makeDir(t);
  const accountFile = path.join(dir, 'account.lua');
  const charFile = path.join(dir, 'character.lua');
  fs.writeFileSync(accountFile, `FidelityWoW_Config = { optIn = true }
FidelityWoW_Export = { trajectory = {
  { t=0, x=0.4, y=0.5, mapID=1 }, { t=100, x=0.4007, y=0.5, mapID=1 }, { t=200, x=0.4014, y=0.5, mapID=1 }
} }`);
  fs.writeFileSync(charFile, 'FidelityWoW_Config = { optIn = false }\nFidelityWoW_Telemetry = { character = "Jaina", realm = "Dalaran" }');
  const withoutCharacter = auditSavedVariablesFile(accountFile, { mapScaleYards: { x: 1000, y: 1200 } });
  assert.equal(withoutCharacter.character, null);
  assert.equal(withoutCharacter.density_review[1].status, 'no_kinematic_flag');
  const withCharacter = auditSavedVariablesFile(accountFile, { mapScaleYards: { x: 1000, y: 1200 }, characterFile: charFile });
  assert.equal(withCharacter.character, 'Jaina');
  assert.equal(withCharacter.realm, 'Dalaran');
  assert.equal(withCharacter.overall_verdict, 'INSUFFICIENT_EVIDENCE');
  const result = spawnSync(process.execPath, [cli, accountFile, '--character-file', charFile, '--map-scale-yards', '1000,1200'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  const output = JSON.parse(result.stdout);
  assert.equal(output.character, 'Jaina');
  assert.equal(output.density_review[1].status, 'no_kinematic_flag');
  assert.throws(() => auditSavedVariablesFile(accountFile, { mapScaleYards: { x: 1000, y: 0 } }), /mapScaleYards/i);
  const invalid = spawnSync(process.execPath, [cli, accountFile, '--map-scale-yards', '1000,-2'], { encoding: 'utf8' });
  assert.notEqual(invalid.status, 0);
});

test('auto-discovery considers account-level files, never guesses a character file', t => {
  const root = makeDir(t);
  const accountA = path.join(root, 'WTF', 'Account', 'AccountA', 'SavedVariables', 'FidelityWoW.lua');
  const accountB = path.join(root, 'WTF', 'Account', 'AccountB', 'SavedVariables', 'FidelityWoW.lua');
  const character = path.join(root, 'WTF', 'Account', 'AccountA', 'Realm', 'Character', 'SavedVariables', 'FidelityWoW.lua');
  for (const file of [accountA, accountB, character]) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, 'FidelityWoW_Config = { optIn = false }');
  }
  fs.utimesSync(accountA, 100, 100);
  fs.utimesSync(accountB, 200, 200);
  fs.utimesSync(character, 300, 300);
  assert.equal(findLatestSavedVariables({ roots: [root] }), accountB);
});
