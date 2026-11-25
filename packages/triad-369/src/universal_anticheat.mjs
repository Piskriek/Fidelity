#!/usr/bin/env node
// Experimental WoW/GTA/FPS telemetry summaries. The sample thresholds and
// vehicle assumptions are not calibrated to a game or an enforcement policy.
// A flag is not proof of cheating; an absence of flags is not verification.

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { evaluateReactionTime, auditWoWSession } from './wow_anticheat.mjs';

// These values are illustrative defaults, not game-specific validated limits.
export const GAME_PROFILES = {
  wow: { name: 'World of Warcraft / MMORPG', kinematicDomain: 'player_movement_and_gcd' },
  gta6: { name: 'Grand Theft Auto VI / FiveM Vehicle & Pedestrian', maxEnginePowerWatts: 600000, kinematicDomain: 'vehicle_energy_and_aim' },
  fps: { name: 'Tactical Shooter (CS2 / Valorant / Apex)', kinematicDomain: 'camera_angles_and_trigger_intervals' }
};

const finite = value => typeof value === 'number' && Number.isFinite(value);

/** The shortest signed arc in degrees; non-finite input is unavailable. */
export function normalizeShortestAngleDeg(deltaDeg) {
  if (!finite(deltaDeg)) return null;
  return (((deltaDeg + 180) % 360 + 360) % 360) - 180;
}

/**
 * A mechanical-energy change proxy, using assumed mass and engine power. It
 * is not a full vehicle physics model. Explicit collision steps are skipped;
 * other forces and the game's real parameters may be unknown.
 */
export function evaluateGtaVehicleHamiltonian(vehicleTelemetry, vehicleMassKg = 1500, maxEnginePowerWatts = 600000) {
  const untested = (status, basis) => ({
    verdict: 'untested', status, evaluated: false, maxPowerObservedWatts: null, energyAnomalies: null, sampleCount: 0, basis
  });
  if (!finite(vehicleMassKg) || vehicleMassKg <= 0 || !finite(maxEnginePowerWatts) || maxEnginePowerWatts <= 0 || !Number.isFinite(maxEnginePowerWatts * 1.5)) {
    return untested('invalid_configuration', 'Vehicle mass and engine power assumptions must be finite and positive.');
  }
  if (!Array.isArray(vehicleTelemetry) || vehicleTelemetry.length < 2) {
    return untested('insufficient_data', 'At least two vehicle samples are required.');
  }
  const valid = s => s && finite(s.t) && finite(s.speedMps) && s.speedMps >= 0 && finite(s.z) &&
    (s.throttle == null || (finite(s.throttle) && s.throttle >= 0 && s.throttle <= 1)) &&
    (s.unpowered == null || typeof s.unpowered === 'boolean') &&
    (s.collisionOccurred == null || typeof s.collisionOccurred === 'boolean');
  if (!Array.from(vehicleTelemetry).every(valid) || vehicleTelemetry.some((s, i) => {
    if (i === 0) return false;
    const delta = s.t - vehicleTelemetry[i - 1].t;
    return !Number.isFinite(delta) || delta <= 0 || delta / 1000 === 0;
  })) {
    return untested('insufficient_valid_steps', 'Every sample needs finite t, speedMps and z, valid optional fields, and finite positive timestamp differences.');
  }

  let maxPowerObserved = -Infinity;
  let energyAnomalies = 0;
  let validSteps = 0;
  let skippedCollisionSteps = 0;
  for (let i = 1; i < vehicleTelemetry.length; i++) {
    const a = vehicleTelemetry[i - 1];
    const b = vehicleTelemetry[i];
    if (b.collisionOccurred === true) { skippedCollisionSteps++; continue; }
    const dt = (b.t - a.t) / 1000;
    const deltaEnergy = 0.5 * vehicleMassKg * (b.speedMps ** 2 - a.speedMps ** 2) + vehicleMassKg * 9.81 * (b.z - a.z);
    const power = deltaEnergy / dt;
    if (!Number.isFinite(deltaEnergy) || !Number.isFinite(power)) return untested('insufficient_valid_steps', 'Vehicle energy calculation overflowed.');
    maxPowerObserved = Math.max(maxPowerObserved, power);
    const unpoweredAtBothEnds = (a.unpowered === true && b.unpowered === true) || (a.throttle === 0 && b.throttle === 0);
    if (power > maxEnginePowerWatts * 1.5 || (unpoweredAtBothEnds && deltaEnergy > 1000)) energyAnomalies++;
    validSteps++;
  }
  if (!validSteps) return untested('insufficient_valid_steps', 'No usable collision-free vehicle steps were supplied.');
  const flagged = energyAnomalies > 0;
  return {
    verdict: flagged ? 'HEURISTIC_FLAGS' : 'NO_HEURISTIC_FLAGS',
    status: skippedCollisionSteps ? 'partial_data' : flagged ? 'vehicle_energy_threshold_flag' : 'no_vehicle_energy_flag',
    evaluated: skippedCollisionSteps === 0, maxPowerObservedWatts: Math.round(maxPowerObserved), energyAnomalies,
    sampleCount: validSteps, skippedCollisionSteps, assumedMassKg: vehicleMassKg, assumedMaxEnginePowerWatts: maxEnginePowerWatts,
    basis: `${energyAnomalies} energy-change threshold flags across ${validSteps} steps; ${skippedCollisionSteps} reported collision steps skipped. Results use assumed mass/power and may be affected by unreported collisions or other forces; they do not prove legal physics or cheating.`
  };
}

/** Reports large angular steps, not aimbot detection or human attribution. */
export function evaluateAimAngularKinematics(aimVectors) {
  const untested = (status, basis) => ({
    verdict: 'untested', status, evaluated: false, maxAngularSpeedDegPerSec: null, largeAngularStepCount: null, sampleCount: 0, basis
  });
  if (!Array.isArray(aimVectors) || aimVectors.length < 2) return untested('insufficient_data', 'At least two aim vectors are required.');
  const valid = a => a && finite(a.t) && finite(a.yaw) && finite(a.pitch);
  if (!Array.from(aimVectors).every(valid) || aimVectors.some((a, i) => {
    if (i === 0) return false;
    const delta = a.t - aimVectors[i - 1].t;
    return !Number.isFinite(delta) || delta <= 0 || delta / 1000 === 0;
  })) {
    return untested('insufficient_valid_steps', 'Every aim vector requires finite t, yaw and pitch and finite positive timestamp differences.');
  }
  let maxAngularSpeed = 0;
  let largeAngularStepCount = 0;
  for (let i = 1; i < aimVectors.length; i++) {
    const a = aimVectors[i - 1];
    const b = aimVectors[i];
    const dt = (b.t - a.t) / 1000;
    const deltaYaw = normalizeShortestAngleDeg(b.yaw - a.yaw);
    const angularDistance = Math.hypot(deltaYaw, b.pitch - a.pitch);
    const speed = angularDistance / dt;
    if (deltaYaw === null || !Number.isFinite(speed)) return untested('insufficient_valid_steps', 'Aim calculation overflowed.');
    maxAngularSpeed = Math.max(maxAngularSpeed, speed);
    if (angularDistance > 35 && dt <= 0.020) largeAngularStepCount++;
  }
  const flagged = largeAngularStepCount > 0;
  return {
    verdict: flagged ? 'HEURISTIC_FLAGS' : 'NO_HEURISTIC_FLAGS',
    status: flagged ? 'large_angular_step_observed' : 'no_aim_threshold_flag', evaluated: true,
    maxAngularSpeedDegPerSec: +maxAngularSpeed.toFixed(1), largeAngularStepCount, sampleCount: aimVectors.length - 1,
    basis: `${largeAngularStepCount} steps exceeded the illustrative 35 degree / 20 ms threshold; yaw used the shortest arc. Input timing and game conditions are uncalibrated; this is not proof of an aimbot or human play.`
  };
}

function summary(evidenceCount, totalChecks, flags) {
  const overall_verdict = flags.length ? 'HEURISTIC_FLAGS' : evidenceCount === totalChecks ? 'NO_HEURISTIC_FLAGS' : 'INSUFFICIENT_EVIDENCE';
  return {
    overall_verdict,
    // Legacy zero is only an insufficient-evidence sentinel, not a probability.
    confidence: overall_verdict === 'INSUFFICIENT_EVIDENCE' ? 0 : null,
    evidence_score: `${evidenceCount}/${totalChecks}`, evidence_coverage: evidenceCount / totalChecks, flags
  };
}

/** Run one explicitly selected profile. Unknown profiles are errors. */
export function runUniversalAudit({ profile = 'wow', sessionData = {} } = {}) {
  if (typeof profile !== 'string' || !Object.hasOwn(GAME_PROFILES, profile)) throw new TypeError(`Unsupported game profile: ${String(profile)}`);
  if (!sessionData || typeof sessionData !== 'object' || Array.isArray(sessionData)) throw new TypeError('sessionData must be an object.');
  const cfg = GAME_PROFILES[profile];
  const base = { schema: 'syntropic-universal-audit-v3', profile, gameName: cfg.name };

  if (profile === 'gta6') {
    const vehicle = evaluateGtaVehicleHamiltonian(sessionData.vehicleTelemetry, sessionData.vehicleMassKg ?? 1500, cfg.maxEnginePowerWatts);
    const aim = evaluateAimAngularKinematics(sessionData.aimVectors);
    const flags = [];
    if (vehicle.energyAnomalies > 0) flags.push('vehicle_energy_threshold');
    if (aim.largeAngularStepCount > 0) flags.push('large_angular_step');
    return { ...base, ...summary(Number(vehicle.evaluated) + Number(aim.evaluated), 2, flags), vehicle_hamiltonian: vehicle, aim_kinematics: aim, audited_at: new Date().toISOString() };
  }
  if (profile === 'fps') {
    const aim = evaluateAimAngularKinematics(sessionData.aimVectors);
    const trigger = evaluateReactionTime(sessionData.triggerEvents, { eventType: 'trigger' });
    const flags = [];
    if (aim.largeAngularStepCount > 0) flags.push('large_angular_step');
    if (trigger.subThresholdCount > 0) flags.push('short_elapsed_interval');
    return { ...base, ...summary(Number(aim.evaluated) + Number(trigger.evaluated), 2, flags), aim_kinematics: aim, trigger_latency: trigger, audited_at: new Date().toISOString() };
  }
  const wow = auditWoWSession({
    trajectory: sessionData.trajectory, interrupts: sessionData.interrupts, castIntervals: sessionData.castIntervals,
    hardwareScanCodes: sessionData.hardwareScanCodes, terrainCollisionBounds: sessionData.terrainCollisionBounds,
    raidCombatLogSync: sessionData.raidCombatLogSync, character: sessionData.character ?? null, realm: sessionData.realm ?? null
  });
  return {
    ...base, overall_verdict: wow.overall_verdict, confidence: wow.confidence, evidence_score: wow.evidence_score,
    evidence_coverage: wow.evidence_coverage, flags: wow.flags, metrics: wow.metrics,
    density_review: wow.density_review, audited_at: wow.audited_at
  };
}

async function main() {
  console.log('Experimental telemetry summaries (thresholds are not calibrated).');
  for (const profile of ['wow', 'gta6', 'fps']) {
    const res = runUniversalAudit({ profile });
    console.log(`${profile}: ${res.overall_verdict}, evidence ${res.evidence_score}`);
  }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  main().catch(error => { console.error(error); process.exitCode = 1; });
}
