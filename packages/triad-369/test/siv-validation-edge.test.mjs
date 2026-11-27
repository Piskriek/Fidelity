import test from 'node:test';
import assert from 'node:assert/strict';
import {
  auditWoWSession, evaluateKinematicFTLE, evaluateReactionTime, evaluateShannonEntropy,
  validateHardwareScanCodes, validateRaidCombatLogSync, validateTerrainCollision
} from '../src/wow_anticheat.mjs';
import { evaluateAimAngularKinematics, evaluateGtaVehicleHamiltonian, normalizeShortestAngleDeg, runUniversalAudit } from '../src/universal_anticheat.mjs';

const positions = [
  { t: 0, x: 10, y: 10 }, { t: 100, x: 10.7, y: 10 }, { t: 200, x: 11.4, y: 10 }
];

test('sparse and partially malformed samples are never silently accepted or bridged', () => {
  const sparseTrajectory = [positions[0], , positions[2]];
  assert.equal(evaluateKinematicFTLE(sparseTrajectory).status, 'insufficient_valid_samples');
  assert.equal(evaluateKinematicFTLE([{ ...positions[0], speed: Infinity }, positions[1], positions[2]]).evaluated, false);
  assert.equal(validateTerrainCollision(new Array(3), { bounds: [0, 100, 0, 100] }).status, 'unverified');
  assert.equal(validateTerrainCollision(positions, { bounds: new Array(4) }).status, 'unverified');
  assert.equal(validateRaidCombatLogSync(new Array(2)).status, 'unverified');
  const missingVehicle = evaluateGtaVehicleHamiltonian(new Array(2));
  const missingAim = evaluateAimAngularKinematics(new Array(2));
  assert.equal(missingVehicle.verdict, 'untested');
  assert.equal(missingVehicle.energyAnomalies, null);
  assert.equal(missingAim.verdict, 'untested');
  assert.equal(missingAim.largeAngularStepCount, null);
  assert.equal(auditWoWSession().metrics.shortElapsedIntervals, null);
  const intervals = [1000, 1200, , 1400, 1600, 1800];
  const entropy = evaluateShannonEntropy(intervals);
  assert.equal(entropy.invalidCount, 1);
  assert.equal(entropy.evaluated, false);
  assert.equal(entropy.status, 'partial_data');
});

test('finite timestamps whose differences overflow or underflow remain untested', () => {
  const extremes = [{ t: -1e308, x: 10, y: 10 }, { t: 1e308, x: 11, y: 10 }, { t: 1.1e308, x: 12, y: 10 }];
  assert.equal(evaluateKinematicFTLE(extremes).evaluated, false);
  assert.equal(evaluateGtaVehicleHamiltonian([{ t: -1e308, speedMps: 10, z: 0 }, { t: 1e308, speedMps: 11, z: 0 }]).verdict, 'untested');
  assert.equal(evaluateAimAngularKinematics([{ t: -1e308, yaw: 0, pitch: 0 }, { t: 1e308, yaw: 1, pitch: 0 }]).verdict, 'untested');
  assert.equal(evaluateAimAngularKinematics([{ t: 0, yaw: 0, pitch: 0 }, { t: Number.MIN_VALUE, yaw: 1, pitch: 0 }]).verdict, 'untested');
});

test('map changes and sampling segments are not stitched together', () => {
  assert.equal(evaluateKinematicFTLE(positions.map((p, i) => ({ ...p, mapID: i < 2 ? 1 : 2 }))).status, 'inconsistent_coordinate_frame');
  assert.equal(evaluateKinematicFTLE(positions.map((p, i) => ({ ...p, segment: i < 2 ? 1 : 2 }))).status, 'multiple_sampling_segments');
  assert.equal(validateTerrainCollision(positions.map((p, i) => ({ ...p, mapID: i < 2 ? 1 : 2 })), { bounds: [0, 100, 0, 100] }).status, 'unverified');
  const paused = evaluateShannonEntropy([1000, false, 1500, false, 1000, false, 1500, false, 1000]);
  assert.equal(paused.conditionalEntropyBits, null);
  assert.equal(paused.invalidCount, 0);
  assert.equal(paused.evaluated, true);
  assert.equal(paused.isBottingPattern, null);
});

test('interrupt and FPS trigger confirmations use separate explicit schemas', () => {
  for (const event of [{ reactionTimeMs: 25 }, { reactionTimeMs: 25, confirmedInterrupt: 'true' }, { reactionTimeMs: 25, confirmedInterrupt: false }]) {
    assert.equal(evaluateReactionTime([event]).verdict, 'untested');
  }
  assert.equal(evaluateReactionTime([{ reactionTimeMs: 25, confirmedInterrupt: true }], { eventType: 'trigger' }).verdict, 'untested');
  const trigger = evaluateReactionTime([{ reactionTimeMs: 25, confirmedTrigger: true }], { eventType: 'trigger' });
  assert.equal(trigger.subThresholdCount, 1);
  assert.equal(trigger.eventType, 'trigger');
  const fps = runUniversalAudit({ profile: 'fps', sessionData: { triggerEvents: [{ reactionTimeMs: 25, confirmedTrigger: true }] } });
  assert.equal(fps.overall_verdict, 'HEURISTIC_FLAGS');
  assert.equal(fps.evidence_score, '1/2');
  assert.equal(fps.confidence, null);
  const mixed = auditWoWSession({ interrupts: [{ reactionTimeMs: 25, confirmedInterrupt: true }, { reactionTimeMs: 200 }] });
  assert.equal(mixed.evidence_score, '0/3');
  assert.equal(mixed.overall_verdict, 'HEURISTIC_FLAGS');
  assert.deepEqual(mixed.flags, ['short_elapsed_interval']);
});

test('vehicle calculations require actual finite measurements and report assumptions', () => {
  assert.equal(evaluateGtaVehicleHamiltonian([{ t: 0, speedMps: 10 }, { t: 100, speedMps: 20 }]).verdict, 'untested');
  assert.equal(evaluateGtaVehicleHamiltonian([{ t: 0, speedMps: -1, z: 0 }, { t: 100, speedMps: 1, z: 0 }]).verdict, 'untested');
  assert.equal(evaluateGtaVehicleHamiltonian([{ t: 0, speedMps: 10, z: 0 }, { t: 100, speedMps: 20, z: 0 }], Infinity).status, 'invalid_configuration');
  const collision = evaluateGtaVehicleHamiltonian([{ t: 0, speedMps: 10, z: 0 }, { t: 100, speedMps: 20, z: 0, collisionOccurred: true }]);
  assert.equal(collision.verdict, 'untested');
  const oneEndZero = evaluateGtaVehicleHamiltonian([{ t: 0, speedMps: 10, z: 0, throttle: 0 }, { t: 1000, speedMps: 11, z: 0, throttle: 1 }]);
  assert.equal(oneEndZero.energyAnomalies, 0);
  assert.equal(oneEndZero.assumedMassKg, 1500);
  const bothEndsZero = evaluateGtaVehicleHamiltonian([{ t: 0, speedMps: 10, z: 0, throttle: 0 }, { t: 1000, speedMps: 11, z: 0, throttle: 0 }]);
  assert.equal(bothEndsZero.energyAnomalies, 1);
  assert.match(bothEndsZero.basis, /not prove/i);
});

test('aim rejects non-finite inputs and profile selection cannot silently fall back', () => {
  assert.equal(normalizeShortestAngleDeg(Infinity), null);
  for (const value of [NaN, Infinity, -Infinity]) {
    assert.equal(evaluateAimAngularKinematics([{ t: 0, yaw: 0, pitch: 0 }, { t: 10, yaw: value, pitch: 0 }]).verdict, 'untested');
  }
  assert.throws(() => runUniversalAudit({ profile: '__proto__' }), /profile/i);
  assert.throws(() => runUniversalAudit({ profile: 'fps', sessionData: null }), /sessionData/i);
});

test('auxiliary checks report self-supplied observations rather than attestation', () => {
  const hardware = validateHardwareScanCodes([{ scanCode: 32, isInjected: true }, { scanCode: null }]);
  assert.equal(hardware.status, 'reported_injection_flag');
  assert.equal(hardware.rejectedCount, 1);
  assert.equal(hardware.source_verified, false);
  const inverted = validateRaidCombatLogSync([{ timestamp: 20 }, { timestamp: 10 }]);
  assert.equal(inverted.status, 'timestamp_order_inversion_observed');
  assert.equal(inverted.inversions, 1);
  assert.match(inverted.basis, /not verify.*synchronization/i);
  assert.equal(validateTerrainCollision([{ x: 12, y: 5 }], { bounds: [0, 10, 0, 10] }).status, 'outside_provided_bounds');
});
