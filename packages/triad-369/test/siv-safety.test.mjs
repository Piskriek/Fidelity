import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  auditWoWSession,
  evaluateKinematicFTLE,
  evaluateReactionTime,
  evaluateShannonEntropy,
  validateHardwareScanCodes,
  validateTerrainCollision,
  validateRaidCombatLogSync,
} from '../src/wow_anticheat.mjs';
import { evaluateAimAngularKinematics, evaluateGtaVehicleHamiltonian, runUniversalAudit } from '../src/universal_anticheat.mjs';
import { auditSavedVariablesFile, normalizeSavedVariables, parseLuaSource } from '../src/wow_adapter.mjs';

const adapterCli = fileURLToPath(new URL('../src/wow_adapter.mjs', import.meta.url));
const trajectory = [
  { t: 0, x: 10, y: 10, speed: 7 },
  { t: 100, x: 10.7, y: 10, speed: 7 },
  { t: 200, x: 11.4, y: 10, speed: 7 },
];
const variedIntervals = [1100, 1350, 1200, 1450, 1300, 1500, 1250, 1700];
const confirmedInterrupt = { reactionTimeMs: 200, confirmedInterrupt: true };

test('partial and unconfirmed WoW inputs cannot verify a player or fabricate confidence', () => {
  const missingConfirmation = auditWoWSession({ interrupts: [{ reactionTimeMs: 200 }] });
  assert.equal(missingConfirmation.overall_verdict, 'INSUFFICIENT_EVIDENCE');
  assert.equal(missingConfirmation.evidence_score, '0/3');
  assert.equal(missingConfirmation.confidence, 0);
  assert.equal(evaluateReactionTime([{ reactionTimeMs: 200 }]).status, 'invalid_data');

  const partial = auditWoWSession({ interrupts: [confirmedInterrupt] });
  assert.equal(partial.overall_verdict, 'INSUFFICIENT_EVIDENCE');
  assert.equal(partial.evidence_score, '1/3');
  assert.equal(partial.confidence, 0);
  assert.equal(partial.evidence_coverage, 1 / 3);
});

test('complete WoW inputs report only heuristic flags, never verified human or FTLE', () => {
  const audit = auditWoWSession({ trajectory, interrupts: [confirmedInterrupt], castIntervals: variedIntervals });
  assert.equal(audit.overall_verdict, 'NO_HEURISTIC_FLAGS');
  assert.equal(audit.confidence, null);
  assert.equal(audit.evidence_coverage, 1);
  assert.equal(audit.metrics.lyapunovFTLE, null);
  assert.equal(typeof audit.metrics.kinematicDivergenceProxy, 'number');
  assert.equal(audit.metrics.rotationBotting, null);
  assert.match(audit.density_review[6].assessment, /not.*proof/i);

  const spike = trajectory.map((p, i) => ({ ...p, speed: i === 2 ? 1000 : p.speed }));
  const flagged = auditWoWSession({ trajectory: spike, interrupts: [confirmedInterrupt], castIntervals: variedIntervals });
  assert.equal(flagged.overall_verdict, 'HEURISTIC_FLAGS');
  assert.equal(flagged.confidence, null);
  assert.equal(flagged.metrics.kinematicAnomaly, true);
});

test('D1, D5 and D6 reject malformed data and never infer physical origin or synchronized clocks', () => {
  assert.equal(validateHardwareScanCodes([{ scanCode: null }]).status, 'unverified');
  const scan = validateHardwareScanCodes([{ scanCode: 30, isInjected: false }]);
  assert.equal(scan.status, 'observed_unverified');
  assert.equal(scan.source_verified, false);
  assert.equal(validateTerrainCollision([{}], { bounds: [0, 100, 0, 100] }).status, 'unverified');
  assert.equal(validateTerrainCollision([{ x: 5, y: 5 }], { bounds: [0] }).status, 'unverified');
  assert.equal(validateTerrainCollision([{ x: 5, y: 5 }], { bounds: [0, 10, 0, 10] }).status, 'within_provided_bounds');
  assert.equal(validateRaidCombatLogSync([{}, {}]).status, 'unverified');
  const chronology = validateRaidCombatLogSync([{ timestamp: 1 }, { timestamp: 2 }]);
  assert.equal(chronology.status, 'chronology_observed');
  assert.match(chronology.basis, /not.*synchron/i);
});

test('invalid vehicle and non-finite aim inputs cannot count as evidence', () => {
  const incompleteVehicle = [{ t: 0 }, { t: 100 }];
  assert.equal(evaluateGtaVehicleHamiltonian(incompleteVehicle).verdict, 'untested');
  const gta = runUniversalAudit({ profile: 'gta6', sessionData: { vehicleTelemetry: incompleteVehicle } });
  assert.equal(gta.overall_verdict, 'INSUFFICIENT_EVIDENCE');
  assert.equal(gta.evidence_score, '0/2');
  assert.equal(gta.confidence, 0);

  const malformedAim = [{ t: 0, yaw: NaN, pitch: 0 }, { t: 10, yaw: NaN, pitch: 0 }];
  assert.equal(evaluateAimAngularKinematics(malformedAim).verdict, 'untested');
  const fps = runUniversalAudit({ profile: 'fps', sessionData: { triggerEvents: [{ reactionTimeMs: 200, confirmedTrigger: true }] } });
  assert.equal(fps.overall_verdict, 'INSUFFICIENT_EVIDENCE');
  assert.equal(fps.confidence, 0);
  assert.throws(() => runUniversalAudit({ profile: 'not-a-game' }), /profile/i);
});

test('entropy reports cadence variability, not botting, and does not bridge discarded pauses', () => {
  const paused = evaluateShannonEntropy([1000, 9999, 1500, 9999, 1000, 9999, 1500, 9999, 1000]);
  assert.equal(paused.conditionalEntropyBits, null);
  assert.equal(paused.isBottingPattern, null);
  assert.equal(paused.lowVariability, false);
  const constant = evaluateShannonEntropy([1000, 1000, 1000, 1000, 1000]);
  assert.equal(constant.entropyBits, 0);
  assert.equal(constant.lowVariability, true);
  assert.equal(constant.isBottingPattern, null);
  assert.equal(evaluateShannonEntropy(variedIntervals, 0).status, 'invalid_configuration');
});

test('trajectory evaluation reports uncalibrated proxy separately from unmeasured FTLE', () => {
  const result = evaluateKinematicFTLE(trajectory);
  assert.equal(result.ftle, null);
  assert.equal(typeof result.divergenceProxy, 'number');
  assert.equal(result.status, 'no_kinematic_flag');
  assert.equal(evaluateKinematicFTLE([trajectory[0], null, trajectory[2]]).status, 'insufficient_valid_samples');
});

test('adapter handles empty and numeric-keyed Lua tables and checks opt-in first', () => {
  const empty = 'FidelityWoW_Config = { optIn = true }\nFidelityWoW_Export = { trajectory = {}, interrupts = {}, castIntervals = {} }';
  assert.equal(auditSavedVariablesFile(empty).overall_verdict, 'INSUFFICIENT_EVIDENCE');
  const optedOut = 'FidelityWoW_Config = { optIn = false }\nFidelityWoW_Export = { trajectory = {} }';
  assert.equal(auditSavedVariablesFile(optedOut).overall_verdict, 'OPT_IN_REQUIRED');

  const keyed = `FidelityWoW_Config = { optIn = true }
FidelityWoW_Export = {
  trajectory = { [2] = { t = 100, x = 10.7, y = 10 }, [1] = { t = 0, x = 10, y = 10 }, [3] = { t = 200, x = 11.4, y = 10 } },
  interrupts = { [1] = { reactionTimeMs = 200, confirmedInterrupt = true } },
  castIntervals = { [3] = 1200, [1] = 1100, [2] = 1350, [4] = 1450, [5] = 1300 }
}`;
  const normalized = normalizeSavedVariables(parseLuaSource(keyed));
  assert.deepEqual(normalized.sessionData.trajectory.map(p => p.t), [0, 100, 200]);
  assert.deepEqual(normalized.sessionData.castIntervals, [1100, 1350, 1200, 1450, 1300]);
  assert.equal(normalized.sessionData.interrupts[0].confirmedInterrupt, true);
});

test('adapter propagates explicit map scale through API and CLI without guessing', t => {
  const lua = `FidelityWoW_Config = { optIn = true }
FidelityWoW_Export = { trajectory = {
  { t = 0, x = 0.4, y = 0.5 }, { t = 100, x = 0.4007, y = 0.5 }, { t = 200, x = 0.4014, y = 0.5 }
} }`;
  const noScale = auditSavedVariablesFile(lua);
  assert.equal(noScale.density_review[1].status, 'insufficient_scale_metadata');
  const scaled = auditSavedVariablesFile(lua, { mapScaleYards: 1000 });
  assert.equal(scaled.density_review[1].status, 'no_kinematic_flag');
  assert.equal(typeof scaled.metrics.kinematicDivergenceProxy, 'number');

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wow-adapter-scale-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const file = path.join(dir, 'FidelityWoW.lua');
  fs.writeFileSync(file, lua);
  const result = spawnSync(process.execPath, [adapterCli, file, '--map-scale-yards', '1000'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /no_kinematic_flag/);
  const invalid = spawnSync(process.execPath, [adapterCli, file, '--map-scale-yards', '0'], { encoding: 'utf8' });
  assert.notEqual(invalid.status, 0);
});

test('adapter CLI reports malformed Lua with a nonzero exit status', t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wow-adapter-invalid-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const file = path.join(dir, 'invalid.lua');
  fs.writeFileSync(file, 'FidelityWoW_Config = { optIn = true');
  const result = spawnSync(process.execPath, [adapterCli, file], { encoding: 'utf8' });
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /unterminated|expected/i);
});
