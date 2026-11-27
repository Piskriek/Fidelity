#!/usr/bin/env node
// Experimental, local telemetry summaries. Thresholds are illustrative and
// uncalibrated; none of these checks establish identity, intent, cheating,
// physical provenance, or an actual finite-time Lyapunov exponent (FTLE).

import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Legacy export names are retained for callers, but do not establish human or
// robotic attribution. They are example thresholds for elapsed intervals.
export const ROBOTIC_INJECTION_THRESHOLD_MS = 60;
export const PREDICTIVE_THRESHOLD_MS = 130;
export const HUMAN_MIN_REACTION_MS = 130;
export const MAX_ALLOWED_GROUND_SPEED = 16;
export const MAX_ALLOWED_FLIGHT_SPEED = 35;
export const FTLE_NOMINAL_LIMIT = 0.010; // historical name: threshold for the proxy only
export const KINEMATIC_PROXY_THRESHOLD = FTLE_NOMINAL_LIMIT;

const finite = value => typeof value === 'number' && Number.isFinite(value);

function untestedKinematics(status, basis) {
  return { ftle: null, divergenceProxy: null, anomaly: null, evaluated: false, status, basis };
}

/**
 * Historical function name retained for compatibility. Computes a simple
 * constant-velocity prediction-error proxy, NOT a Lyapunov exponent. Samples
 * are expected in one coordinate frame, yards and milliseconds. Missing scale,
 * malformed samples, non-increasing times and map changes are not bridged.
 */
export function evaluateKinematicFTLE(samples, { maxSpeed = MAX_ALLOWED_GROUND_SPEED } = {}) {
  if (!finite(maxSpeed) || maxSpeed <= 0) {
    return untestedKinematics('invalid_configuration', 'maxSpeed must be a finite positive number.');
  }
  if (!Array.isArray(samples) || samples.length < 3) {
    return untestedKinematics('insufficient_data', `Need at least 3 trajectory samples; received ${Array.isArray(samples) ? samples.length : 0}.`);
  }

  const valid = p => p && finite(p.t) && finite(p.x) && finite(p.y) &&
    (p.z == null || finite(p.z)) && (p.speed == null || (finite(p.speed) && p.speed >= 0));
  if (!Array.from(samples).every(valid)) {
    return untestedKinematics('insufficient_valid_samples', 'Trajectory contains missing or non-finite required values or invalid optional values; no samples were bridged.');
  }
  if (samples.some((p, i) => {
    if (i === 0) return false;
    const delta = p.t - samples[i - 1].t;
    return !Number.isFinite(delta) || delta <= 0 || delta / 1000 === 0;
  })) {
    return untestedKinematics('insufficient_valid_samples', 'Trajectory timestamp differences must be finite and strictly positive.');
  }
  const hasMapIds = samples.some(p => p.mapID != null);
  if (hasMapIds && (samples.some(p => p.mapID == null) || samples.some(p => p.mapID !== samples[0].mapID))) {
    return untestedKinematics('inconsistent_coordinate_frame', 'Map IDs are missing or changed; positions from different maps cannot be compared.');
  }
  const hasSegments = samples.some(p => p.segment != null);
  if (hasSegments && (samples.some(p => p.segment == null) || samples.some(p => p.segment !== samples[0].segment))) {
    return untestedKinematics('multiple_sampling_segments', 'Trajectory contains sampling gaps; separate the segments before comparison.');
  }
  const unscaled = samples.some(p => p.scaleStatus === 'insufficient_scale_metadata') ||
    (samples.every(p => p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1) && !samples.every(p => p.isYardScale === true));
  if (unscaled) {
    return untestedKinematics('insufficient_scale_metadata', 'Normalized map coordinates require explicit map dimensions in yards.');
  }

  let totalDivergence = 0;
  let speedViolations = 0;
  let reportedSpeedsChecked = 0;
  for (const p of samples) {
    if (p.speed != null) {
      reportedSpeedsChecked++;
      if (p.speed > maxSpeed) speedViolations++;
    }
  }
  for (let i = 1; i < samples.length; i++) {
    const a = samples[i - 1];
    const b = samples[i];
    const dt = (b.t - a.t) / 1000;
    const dz = a.z != null && b.z != null ? b.z - a.z : 0;
    const speed = Math.hypot(b.x - a.x, b.y - a.y, dz) / dt;
    if (!Number.isFinite(speed)) return untestedKinematics('insufficient_valid_samples', 'Trajectory calculation overflowed.');
    if (speed > maxSpeed) speedViolations++;
  }
  for (let i = 1; i < samples.length - 1; i++) {
    const a = samples[i - 1];
    const b = samples[i];
    const c = samples[i + 1];
    const dt1 = (b.t - a.t) / 1000;
    const dt2 = (c.t - b.t) / 1000;
    const dx = c.x - (b.x + (b.x - a.x) / dt1 * dt2);
    const dy = c.y - (b.y + (b.y - a.y) / dt1 * dt2);
    const dz = a.z != null && b.z != null && c.z != null
      ? c.z - (b.z + (b.z - a.z) / dt1 * dt2) : 0;
    const proxy = Math.log1p(Math.hypot(dx, dy, dz) / 0.1) / dt2 * 0.01;
    if (!Number.isFinite(proxy)) return untestedKinematics('insufficient_valid_samples', 'Trajectory calculation overflowed.');
    totalDivergence += proxy;
  }
  const divergenceProxy = +(totalDivergence / (samples.length - 2)).toFixed(4);
  if (!Number.isFinite(divergenceProxy)) return untestedKinematics('insufficient_valid_samples', 'Trajectory calculation overflowed.');
  const anomaly = divergenceProxy > KINEMATIC_PROXY_THRESHOLD || speedViolations > 0;
  return {
    ftle: null,
    divergenceProxy,
    anomaly,
    speedViolations,
    reportedSpeedsChecked,
    sampleCount: samples.length,
    evaluated: true,
    status: anomaly ? 'kinematic_threshold_flag' : 'no_kinematic_flag',
    basis: `Constant-velocity prediction-error proxy ${divergenceProxy} (example threshold ${KINEMATIC_PROXY_THRESHOLD}); ${speedViolations} speed threshold exceedances. This is not FTLE or proof of cheating; thresholds and game context are uncalibrated.`
  };
}

/**
 * Summarize event-to-event elapsed intervals. WoW records require an explicit
 * confirmedInterrupt; FPS records require confirmedTrigger. Neither confirms
 * a person's perception or proves the cause of a short interval.
 */
export function evaluateReactionTime(events, { eventType = 'interrupt' } = {}) {
  if (!['interrupt', 'trigger'].includes(eventType)) throw new TypeError('eventType must be interrupt or trigger.');
  const untested = (status, basis) => ({
    verdict: 'untested', status, eventType, evaluated: false, minReactionMs: null, minElapsedMs: null,
    subThresholdCount: null, shortIntervalCount: null, longerIntervalCount: null, sampleCount: 0, basis
  });
  if (!Array.isArray(events) || events.length === 0) return untested('no_data', `No ${eventType} events supplied.`);
  const confirmation = eventType === 'interrupt' ? 'confirmedInterrupt' : 'confirmedTrigger';
  const valid = events.filter(e => e && e[confirmation] === true && finite(e.reactionTimeMs) && e.reactionTimeMs >= 0);
  if (valid.length === 0) return untested('invalid_data', `No events have ${confirmation}=true and a finite nonnegative reactionTimeMs.`);

  const minElapsedMs = valid.reduce((minimum, e) => Math.min(minimum, e.reactionTimeMs), Infinity);
  const subThresholdCount = valid.filter(e => e.reactionTimeMs < ROBOTIC_INJECTION_THRESHOLD_MS).length;
  const shortIntervalCount = valid.filter(e => e.reactionTimeMs >= ROBOTIC_INJECTION_THRESHOLD_MS && e.reactionTimeMs < PREDICTIVE_THRESHOLD_MS).length;
  const longerIntervalCount = valid.length - subThresholdCount - shortIntervalCount;
  const rejectedCount = events.length - valid.length;
  const status = rejectedCount > 0 ? 'partial_data' : subThresholdCount ? 'very_short_interval_observed' : shortIntervalCount ? 'short_interval_observed' : 'interval_observed';
  return {
    verdict: subThresholdCount ? 'very_short_elapsed_interval' : shortIntervalCount ? 'short_elapsed_interval' : 'elapsed_interval_observed',
    status, eventType, evaluated: rejectedCount === 0,
    minReactionMs: +minElapsedMs.toFixed(1), minElapsedMs: +minElapsedMs.toFixed(1),
    subThresholdCount, shortIntervalCount, longerIntervalCount, sampleCount: valid.length, rejectedCount,
    basis: `${valid.length} confirmed ${eventType} events; ${subThresholdCount} elapsed intervals below ${ROBOTIC_INJECTION_THRESHOLD_MS} ms and ${shortIntervalCount} from ${ROBOTIC_INJECTION_THRESHOLD_MS} to ${PREDICTIVE_THRESHOLD_MS} ms; ${rejectedCount} rejected. Elapsed event time is not a measured human reaction, and these illustrative thresholds are not proof of automation.`
  };
}

/** Shannon entropy of active intervals and lag-1 conditional entropy.
 * Out-of-window intervals remain gaps: transitions are never created across a
 * discarded interval. Low variability is not evidence of bot identity.
 */
export function evaluateShannonEntropy(intervalsMs, binWidthMs = 50) {
  const untested = (status, basis) => ({
    entropyBits: null, conditionalEntropyBits: null, sequentialEntropyBits: null,
    lowVariability: null, lowTransitionEntropy: null, isBottingPattern: null, evaluated: false, status, basis
  });
  if (!finite(binWidthMs) || binWidthMs < 1 || binWidthMs > 3300) {
    return untested('invalid_configuration', 'binWidthMs must be finite and between 1 and 3300 milliseconds.');
  }
  if (!Array.isArray(intervalsMs) || intervalsMs.length < 5) {
    return untested('insufficient_data', `Need at least 5 intervals; received ${Array.isArray(intervalsMs) ? intervalsMs.length : 0}.`);
  }
  const isActive = dt => finite(dt) && dt >= 200 && dt <= 3500;
  const valid = intervalsMs.filter(isActive);
  if (valid.length < 5) return untested('insufficient_valid_data', `Only ${valid.length} intervals are in the active window [200, 3500] ms; need at least 5.`);

  const numBins = Math.ceil(3300 / binWidthMs);
  const bin = dt => Math.min(numBins - 1, Math.floor((dt - 200) / binWidthMs));
  const counts = new Map();
  for (const dt of valid) counts.set(bin(dt), (counts.get(bin(dt)) ?? 0) + 1);
  let H = 0;
  for (const count of counts.values()) {
    const p = count / valid.length;
    H -= p * Math.log2(p);
  }
  H = +H.toFixed(3);

  const transitions = new Map();
  for (let i = 1; i < intervalsMs.length; i++) {
    if (!isActive(intervalsMs[i - 1]) || !isActive(intervalsMs[i])) continue;
    const from = bin(intervalsMs[i - 1]);
    const to = bin(intervalsMs[i]);
    const next = transitions.get(from) ?? new Map();
    next.set(to, (next.get(to) ?? 0) + 1);
    transitions.set(from, next);
  }
  let revisitedCount = 0;
  let weightedH = 0;
  for (const next of transitions.values()) {
    const count = [...next.values()].reduce((a, b) => a + b, 0);
    if (count < 2) continue;
    let stateH = 0;
    for (const n of next.values()) {
      const p = n / count;
      stateH -= p * Math.log2(p);
    }
    weightedH += count * stateH;
    revisitedCount += count;
  }
  const conditionalEntropyBits = revisitedCount >= 4 ? +(weightedH / revisitedCount).toFixed(3) : null;
  const lowVariability = H < 0.8;
  const lowTransitionEntropy = conditionalEntropyBits === null ? null : conditionalEntropyBits < 0.1;
  // false is an explicit sampling-pause marker, not an interval.
  const invalidCount = Array.from(intervalsMs).filter(dt => dt !== false && (!finite(dt) || dt <= 0)).length;
  const flag = lowVariability || lowTransitionEntropy === true;
  return {
    entropyBits: H, conditionalEntropyBits, sequentialEntropyBits: conditionalEntropyBits,
    binWidthMs, sampleCount: valid.length, excludedCount: intervalsMs.length - valid.length, invalidCount,
    lowVariability, lowTransitionEntropy, isBottingPattern: null, evaluated: invalidCount === 0,
    status: invalidCount ? 'partial_data' : flag ? 'low_cadence_variability' : 'cadence_variability_observed',
    basis: `Binned entropy ${H} bits; conditional entropy ${conditionalEntropyBits ?? 'unavailable'} bits from ${valid.length} active intervals. ${intervalsMs.length - valid.length} intervals excluded without joining across gaps. Low variability is an uncalibrated descriptive flag, not proof of botting or human play.`
  };
}

/** Input records are self-reported and cannot attest physical device origin. */
export function validateHardwareScanCodes(hardwareEvents) {
  if (!Array.isArray(hardwareEvents) || hardwareEvents.length === 0) {
    return { status: 'unverified', source_verified: false, basis: 'No raw hardware scan-code telemetry supplied.' };
  }
  const valid = hardwareEvents.filter(e => e && Number.isSafeInteger(e.scanCode) && e.scanCode >= 0 &&
    (e.isVirtual === undefined || typeof e.isVirtual === 'boolean') &&
    (e.isInjected === undefined || typeof e.isInjected === 'boolean'));
  if (!valid.length) return { status: 'unverified', source_verified: false, basis: 'No events have a valid nonnegative integer scanCode.' };
  const syntheticCount = valid.filter(e => e.isVirtual === true || e.isInjected === true).length;
  return {
    status: syntheticCount ? 'reported_injection_flag' : 'observed_unverified',
    source_verified: false, syntheticCount, sampleCount: valid.length, rejectedCount: hardwareEvents.length - valid.length,
    basis: `${valid.length} scan-code records inspected; ${syntheticCount} carry a caller-supplied injection/virtual flag. Device origin and the reported flags are not independently verified.`
  };
}

/** Checks a caller-provided 2D rectangle, not a terrain collision mesh. */
export function validateTerrainCollision(trajectory, terrainMesh) {
  const b = terrainMesh?.bounds;
  if (!Array.isArray(b) || b.length !== 4 || !Array.from(b).every(finite) || b[0] > b[1] || b[2] > b[3]) {
    return { status: 'unverified', basis: 'Provide four finite, ordered bounds [minX, maxX, minY, maxY].' };
  }
  if (!Array.isArray(trajectory) || trajectory.length === 0 || !Array.from(trajectory).every(p => p && finite(p.x) && finite(p.y))) {
    return { status: 'unverified', basis: 'Trajectory must contain finite x and y for every point.' };
  }
  if (trajectory.some(p => p.mapID != null) && (trajectory.some(p => p.mapID == null) || trajectory.some(p => p.mapID !== trajectory[0].mapID))) {
    return { status: 'unverified', basis: 'Bounds cannot be applied across missing or different map IDs.' };
  }
  const outOfBoundsCount = trajectory.filter(p => p.x < b[0] || p.x > b[1] || p.y < b[2] || p.y > b[3]).length;
  return {
    status: outOfBoundsCount ? 'outside_provided_bounds' : 'within_provided_bounds', outOfBoundsCount, sampleCount: trajectory.length,
    basis: `${outOfBoundsCount} of ${trajectory.length} points outside the supplied 2D rectangle. Coordinate frame and terrain collisions are not independently verified.`
  };
}

/** Checks supplied order only; this is not multi-client clock synchronization. */
export function validateRaidCombatLogSync(events) {
  if (!Array.isArray(events) || events.length < 2 || !Array.from(events).every(e => e && finite(e.timestamp))) {
    return { status: 'unverified', basis: 'At least two events with finite numeric timestamps are required.' };
  }
  let inversions = 0;
  for (let i = 1; i < events.length; i++) if (events[i].timestamp < events[i - 1].timestamp) inversions++;
  return {
    status: inversions ? 'timestamp_order_inversion_observed' : 'chronology_observed',
    inversions, sampleCount: events.length,
    basis: `${inversions} timestamp inversions in supplied order. This does not verify multi-source clock synchronization or data provenance.`
  };
}

/**
 * Report coverage and illustrative flags, not calibrated confidence. A clean
 * result requires all three core checks; a partial flag remains visible.
 */
export function auditWoWSession({
  trajectory = [], interrupts = [], castIntervals = [], hardwareScanCodes = null,
  terrainCollisionBounds = null, raidCombatLogSync = null, character = null, realm = null
} = {}) {
  const kinematics = evaluateKinematicFTLE(trajectory);
  const reaction = evaluateReactionTime(interrupts);
  const entropy = evaluateShannonEntropy(castIntervals);
  const d1 = validateHardwareScanCodes(hardwareScanCodes);
  const d5 = validateTerrainCollision(trajectory, terrainCollisionBounds);
  const d6 = validateRaidCombatLogSync(raidCombatLogSync);
  const evidenceScore = [kinematics, reaction, entropy].filter(result => result.evaluated).length;
  const flags = [];
  if (kinematics.anomaly === true) flags.push('kinematic_threshold');
  if (reaction.subThresholdCount > 0) flags.push('short_elapsed_interval');
  if (entropy.lowVariability === true || entropy.lowTransitionEntropy === true) flags.push('low_cadence_variability');
  if (d1.status === 'reported_injection_flag') flags.push('reported_input_flag');
  if (d5.status === 'outside_provided_bounds') flags.push('outside_provided_bounds');
  const overallVerdict = flags.length ? 'HEURISTIC_FLAGS' : evidenceScore === 3 ? 'NO_HEURISTIC_FLAGS' : 'INSUFFICIENT_EVIDENCE';
  const densityReview = [
    { rung: 'D1', name: 'Atoms & Hardware Substrate', status: d1.status, assessment: d1.basis },
    { rung: 'D2', name: 'Kinematic Parts & Trajectories', status: kinematics.status, assessment: kinematics.basis },
    { rung: 'D3', name: 'Vessel & Somatics', status: reaction.status, assessment: reaction.basis },
    { rung: 'D4', name: 'Assembly & Rotation Cadence', status: entropy.status, assessment: entropy.basis },
    { rung: 'D5', name: 'Biome & World Terrain Mesh', status: d5.status, assessment: d5.basis },
    { rung: 'D6', name: 'Space & Global Raid Stream', status: d6.status, assessment: d6.basis },
    {
      rung: 'D7', name: 'Summary',
      status: overallVerdict === 'INSUFFICIENT_EVIDENCE' ? 'untested' : overallVerdict === 'HEURISTIC_FLAGS' ? 'heuristic_flags' : 'no_heuristic_flags',
      assessment: 'This is an uncalibrated telemetry summary, not proof of human play, cheating, legality, or data provenance.'
    }
  ];
  return {
    schema: 'wow-syntropic-audit-v4', character, realm, audited_at: new Date().toISOString(),
    overall_verdict: overallVerdict,
    confidence: overallVerdict === 'INSUFFICIENT_EVIDENCE' ? 0 : null,
    evidence_score: `${evidenceScore}/3`, evidence_coverage: evidenceScore / 3, flags,
    metrics: {
      lyapunovFTLE: null, kinematicDivergenceProxy: kinematics.divergenceProxy, kinematicAnomaly: kinematics.anomaly,
      minReactionMs: reaction.minReactionMs, shortElapsedIntervals: reaction.subThresholdCount,
      shannonEntropyBits: entropy.entropyBits, conditionalEntropyBits: entropy.conditionalEntropyBits,
      sequentialEntropyBits: entropy.conditionalEntropyBits, lowCadenceVariability: entropy.lowVariability,
      lowTransitionEntropy: entropy.lowTransitionEntropy, rotationBotting: null
    },
    density_review: densityReview
  };
}

async function main() {
  console.log('Experimental WoW telemetry summaries (thresholds are not calibrated).');
  const result = auditWoWSession();
  console.log(JSON.stringify(result, null, 2));
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  main().catch(error => { console.error(error); process.exitCode = 1; });
}
