import test from 'node:test';
import assert from 'node:assert/strict';
import {
  evaluateGtaVehicleHamiltonian,
  evaluateAimAngularKinematics,
  normalizeShortestAngleDeg,
  runUniversalAudit
} from '../src/universal_anticheat.mjs';

test('GTA energy proxy flags a large synthetic power spike without asserting its cause', () => {
  // Realistic acceleration (30m/s to 32m/s in 500ms)
  const legalVehicle = [
    { t: 0, speedMps: 30.0, z: 10.0 },
    { t: 500, speedMps: 32.0, z: 10.0 }
  ];
  const legalRes = evaluateGtaVehicleHamiltonian(legalVehicle);
  assert.equal(legalRes.verdict, 'NO_HEURISTIC_FLAGS');
  assert.equal(legalRes.status, 'no_vehicle_energy_flag');
  assert.equal(legalRes.energyAnomalies, 0);

  // Example large energy change (30m/s to 70m/s in 100ms)
  const hackVehicle = [
    { t: 0, speedMps: 30.0, z: 10.0 },
    { t: 100, speedMps: 70.0, z: 10.0 }
  ];
  const hackRes = evaluateGtaVehicleHamiltonian(hackVehicle);
  assert.equal(hackRes.verdict, 'HEURISTIC_FLAGS');
  assert.equal(hackRes.status, 'vehicle_energy_threshold_flag');
  assert.ok(hackRes.energyAnomalies > 0);
});

test('Aim kinematics reports large angular steps without attributing aimbot use', () => {
  const smoothAim = [
    { t: 0, yaw: 10.0, pitch: 0.0 },
    { t: 50, yaw: 12.0, pitch: 0.5 },
    { t: 100, yaw: 14.0, pitch: 1.0 }
  ];
  const smoothRes = evaluateAimAngularKinematics(smoothAim);
  assert.equal(smoothRes.verdict, 'NO_HEURISTIC_FLAGS');
  assert.equal(smoothRes.largeAngularStepCount, 0);

  // Large observed change: 45 degree yaw jump in 10ms
  const snapAim = [
    { t: 0, yaw: 10.0, pitch: 0.0 },
    { t: 10, yaw: 55.0, pitch: 20.0 }
  ];
  const snapRes = evaluateAimAngularKinematics(snapAim);
  assert.equal(snapRes.verdict, 'HEURISTIC_FLAGS');
  assert.ok(snapRes.largeAngularStepCount > 0);
});

test('FPS yaw wrap normalizes shortest arc without false aimbot snap', () => {
  // Turning from 179° to -179° in 10ms is a 2° turn across the wrap boundary, NOT a 358° snap
  assert.equal(normalizeShortestAngleDeg(-179 - 179), 2);
  assert.equal(normalizeShortestAngleDeg(179 - (-179)), -2);

  const wrapAim = [
    { t: 0, yaw: 179.0, pitch: 0.0 },
    { t: 10, yaw: -179.0, pitch: 0.5 }
  ];
  const res = evaluateAimAngularKinematics(wrapAim);
  assert.equal(res.verdict, 'NO_HEURISTIC_FLAGS');
  assert.equal(res.largeAngularStepCount, 0);
  assert.ok(res.maxAngularSpeedDegPerSec < 1000.0);
});

test('Universal audit gates empty sessions with INSUFFICIENT_EVIDENCE and zero confidence', () => {
  for (const prof of ['wow', 'gta6', 'fps']) {
    const emptyAudit = runUniversalAudit({ profile: prof, sessionData: {} });
    assert.equal(emptyAudit.overall_verdict, 'INSUFFICIENT_EVIDENCE');
    assert.equal(emptyAudit.confidence, 0.0);
  }
});

test('Universal audit runs across GTA 6 and FPS profiles with valid data', () => {
  const gtaAudit = runUniversalAudit({
    profile: 'gta6',
    sessionData: {
      vehicleTelemetry: [
        { t: 0, speedMps: 20, z: 5 },
        { t: 500, speedMps: 22, z: 5 }
      ],
      aimVectors: [
        { t: 0, yaw: 0, pitch: 0 },
        { t: 50, yaw: 1, pitch: 0 }
      ]
    }
  });
  assert.equal(gtaAudit.profile, 'gta6');
  assert.equal(gtaAudit.overall_verdict, 'NO_HEURISTIC_FLAGS');
  assert.equal(gtaAudit.confidence, null);
  assert.equal(gtaAudit.evidence_coverage, 1);

  const fpsAudit = runUniversalAudit({
    profile: 'fps',
    sessionData: {
      aimVectors: [
        { t: 0, yaw: 0, pitch: 0 },
        { t: 50, yaw: 2, pitch: 0.5 }
      ],
      triggerEvents: [{ reactionTimeMs: 190, confirmedTrigger: true }]
    }
  });
  assert.equal(fpsAudit.profile, 'fps');
  assert.equal(fpsAudit.overall_verdict, 'NO_HEURISTIC_FLAGS');
  assert.equal(fpsAudit.confidence, null);
  assert.equal(fpsAudit.evidence_coverage, 1);
});
