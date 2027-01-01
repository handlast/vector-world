// VW-613 / VW-680 / H13 prerequisite: pure CPU stroke preprocessing & arc-length resampling.
// World-metre 2D points [x, z]. Reuses MAX_ABS_COORD_M from manualVectorPartPort.mjs.
// Zero DOM / WebGL / UI dependencies; zero silent coordinate clamping or endpoint drift.
import { MAX_ABS_COORD_M } from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';

export const DEFAULT_MAX_RAW_SAMPLES = 4096;
export const DEFAULT_MIN_STEP_M = 0.005;
export const DEFAULT_MIN_STROKE_LEN_M = 0.05;
export const DEFAULT_RESAMPLE_STEP_M = 0.15;
export const DEFAULT_CLOSE_GAP_MAX_M = 0.6;
export const DEFAULT_CLOSE_GAP_RATIO = 0.28;

// Non-overridable hard domain bounds (R4: prevents NaN/Infinity or config escalation).
export const HARD_MAX_ABS_COORD_M = MAX_ABS_COORD_M;
export const HARD_CLOSE_GAP_MAX_M = 0.35;
export const HARD_CLOSE_GAP_RATIO = 0.08;
export const HARD_MIN_RADIUS_M = 0.20;
export const HARD_MAX_RADIUS_M = 500.0;
export const HARD_MIN_STROKE_LEN_M = 0.01;
export const HARD_MAX_RAW_SAMPLES = 16384;
// Non-overridable single-circle span cap (R7): 380deg allows slightly over-drawn closed circles
// while blocking 390deg+ self-overlapping multi-loops across both fit, sample, and budget.
export const HARD_MAX_SINGLE_CIRCLE_SPAN_RAD = (380 * Math.PI) / 180;
export const HARD_MIN_WALL_CLEARANCE_M = 0.04;

export function makeStrokeError(code, message, detail = {}) {
  const err = new Error(message || code);
  err.code = code;
  err.detail = detail;
  return err;
}

export function assertFiniteOption(name, val, min, max, { integer = false, minInclusive = true, maxInclusive = true } = {}) {
  if (typeof val !== 'number' || !Number.isFinite(val)) {
    throw makeStrokeError('INVALID_CONFIG_OPTION', `Option ${name} must be a finite number`, { name, value: val });
  }
  if (integer && !Number.isInteger(val)) {
    throw makeStrokeError('INVALID_CONFIG_OPTION', `Option ${name} must be an integer`, { name, value: val });
  }
  if (min !== undefined && (minInclusive ? val < min : val <= min)) {
    throw makeStrokeError('INVALID_CONFIG_OPTION', `Option ${name} (${val}) violates hard lower bound ${min}`, { name, value: val, min });
  }
  if (max !== undefined && (maxInclusive ? val > max : val >= max)) {
    throw makeStrokeError('INVALID_CONFIG_OPTION', `Option ${name} (${val}) violates hard upper bound ${max}`, { name, value: val, max });
  }
}

export function validatePreprocessOptions(opts = {}) {
  if (opts.maxSamples !== undefined) {
    assertFiniteOption('maxSamples', opts.maxSamples, 2, HARD_MAX_RAW_SAMPLES, { integer: true });
  }
  if (opts.maxAbsCoordM !== undefined) {
    assertFiniteOption('maxAbsCoordM', opts.maxAbsCoordM, 0, HARD_MAX_ABS_COORD_M, { minInclusive: false });
  }
  if (opts.minStepM !== undefined) {
    assertFiniteOption('minStepM', opts.minStepM, 0, 1.0);
  }
  if (opts.minStrokeLenM !== undefined) {
    assertFiniteOption('minStrokeLenM', opts.minStrokeLenM, HARD_MIN_STROKE_LEN_M, 10.0);
  }
  if (opts.resampleStepM !== undefined) {
    assertFiniteOption('resampleStepM', opts.resampleStepM, 0.01, 5.0);
  }
  if (opts.simplifyTolM !== undefined) {
    assertFiniteOption('simplifyTolM', opts.simplifyTolM, 0, 1.0);
  }
  if (opts.closeGapMaxM !== undefined) {
    assertFiniteOption('closeGapMaxM', opts.closeGapMaxM, 0, HARD_CLOSE_GAP_MAX_M);
  }
  if (opts.closeGapRatio !== undefined) {
    assertFiniteOption('closeGapRatio', opts.closeGapRatio, 0, HARD_CLOSE_GAP_RATIO);
  }
  if (opts.minRadiusM !== undefined) {
    assertFiniteOption('minRadiusM', opts.minRadiusM, HARD_MIN_RADIUS_M, HARD_MAX_RADIUS_M);
  }
  if (opts.maxRadiusM !== undefined) {
    assertFiniteOption('maxRadiusM', opts.maxRadiusM, HARD_MIN_RADIUS_M, HARD_MAX_RADIUS_M);
  }
  if (opts.minRadiusM !== undefined && opts.maxRadiusM !== undefined && opts.minRadiusM > opts.maxRadiusM) {
    throw makeStrokeError('INVALID_CONFIG_OPTION', 'minRadiusM cannot exceed maxRadiusM', {
      minRadiusM: opts.minRadiusM,
      maxRadiusM: opts.maxRadiusM,
    });
  }
  for (const bKey of ['allowAutoClose', 'forceFreeform']) {
    if (opts[bKey] !== undefined && typeof opts[bKey] !== 'boolean') {
      throw makeStrokeError('INVALID_CONFIG_OPTION', `Option ${bKey} must be a boolean`, {
        name: bKey,
        value: opts[bKey],
      });
    }
  }
}

export function validateRawPoints(rawPoints, opts = {}) {
  validatePreprocessOptions(opts);
  const maxSamples = opts.maxSamples ?? DEFAULT_MAX_RAW_SAMPLES;
  const maxAbsCoordM = opts.maxAbsCoordM ?? HARD_MAX_ABS_COORD_M;
  if (!Array.isArray(rawPoints)) {
    throw makeStrokeError('INVALID_STROKE_INPUT', 'rawPoints must be an array of [x, z] pairs');
  }
  if (rawPoints.length > maxSamples) {
    throw makeStrokeError('STROKE_SAMPLE_LIMIT', `Sample count ${rawPoints.length} exceeds limit ${maxSamples}`, {
      count: rawPoints.length,
      maxSamples,
    });
  }
  if (rawPoints.length < 2) {
    throw makeStrokeError('INSUFFICIENT_POINTS', `Need at least 2 points, got ${rawPoints.length}`, {
      count: rawPoints.length,
    });
  }
  const out = new Array(rawPoints.length);
  for (let i = 0; i < rawPoints.length; i++) {
    const p = rawPoints[i];
    if (!Array.isArray(p) || p.length !== 2) {
      throw makeStrokeError('INVALID_POINT_2D', `Point at index ${i} must be a 2-element [x, z] array`, { index: i });
    }
    const x = p[0];
    const z = p[1];
    if (typeof x !== 'number' || typeof z !== 'number' || !Number.isFinite(x) || !Number.isFinite(z)) {
      throw makeStrokeError('NON_FINITE_COORDINATE', `Point at index ${i} has non-finite coordinate`, { index: i, x, z });
    }
    if (Math.abs(x) > maxAbsCoordM || Math.abs(z) > maxAbsCoordM) {
      throw makeStrokeError('COORD_OUT_OF_RANGE', `Point at index ${i} exceeds MAX_ABS_COORD_M (${maxAbsCoordM})`, {
        index: i,
        x,
        z,
        maxAbsCoordM,
      });
    }
    out[i] = [x, z];
  }
  return out;
}

export function dist2D(a, b) {
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

export function perpDistToSegment(p, a, b) {
  const dx = b[0] - a[0];
  const dz = b[1] - a[1];
  const lenSq = dx * dx + dz * dz;
  if (lenSq <= 1e-18) return Math.hypot(p[0] - a[0], p[1] - a[1]);
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / lenSq));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dz));
}

export function computeArcLength(points) {
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    total += dist2D(points[i - 1], points[i]);
  }
  return total;
}

export function dedupeAndDejitter(points, opts = {}) {
  const minStepM = opts.minStepM ?? DEFAULT_MIN_STEP_M;
  const minStrokeLenM = opts.minStrokeLenM ?? DEFAULT_MIN_STROKE_LEN_M;
  if (points.length < 2) {
    throw makeStrokeError('INSUFFICIENT_POINTS', 'Need at least 2 points for deduplication');
  }
  const out = [[points[0][0], points[0][1]]];
  for (let i = 1; i < points.length - 1; i++) {
    if (dist2D(out[out.length - 1], points[i]) >= minStepM) {
      out.push([points[i][0], points[i][1]]);
    }
  }
  const last = points[points.length - 1];
  const prev = out[out.length - 1];
  if (out.length === 1) {
    if (dist2D(prev, last) < minStrokeLenM) {
      throw makeStrokeError('STROKE_TOO_SHORT', `Stroke length ${dist2D(prev, last).toFixed(4)}m < ${minStrokeLenM}m`, {
        lengthM: dist2D(prev, last),
        minStrokeLenM,
      });
    }
    out.push([last[0], last[1]]);
  } else if (dist2D(prev, last) < minStepM) {
    // Preserve exact release endpoint without introducing a micro-stub.
    out[out.length - 1] = [last[0], last[1]];
  } else {
    out.push([last[0], last[1]]);
  }

  const totalLen = computeArcLength(out);
  if (!Number.isFinite(totalLen) || totalLen < minStrokeLenM) {
    throw makeStrokeError('STROKE_TOO_SHORT', `Stroke arc length ${totalLen.toFixed(4)}m < ${minStrokeLenM}m`, {
      lengthM: totalLen,
      minStrokeLenM,
    });
  }
  return out;
}

export function resampleByArcLength(points, stepM = DEFAULT_RESAMPLE_STEP_M, opts = {}) {
  if (points.length < 2) return points.map((p) => [p[0], p[1]]);
  const totalLen = computeArcLength(points);
  if (!Number.isFinite(totalLen) || totalLen <= 1e-12) {
    return [[points[0][0], points[0][1]]];
  }
  const maxOut = opts.maxResampledPoints ?? 512;
  const effStep = Math.max(stepM, totalLen / Math.max(2, maxOut - 1));
  const count = Math.max(2, Math.min(maxOut, Math.round(totalLen / effStep) + 1));
  const exactStep = totalLen / (count - 1);

  const out = [[points[0][0], points[0][1]]];
  let segIdx = 0;
  let segStartDist = 0;
  let segLen = dist2D(points[0], points[1]);

  for (let k = 1; k < count - 1; k++) {
    const target = k * exactStep;
    while (segIdx < points.length - 2 && segStartDist + segLen < target) {
      segStartDist += segLen;
      segIdx++;
      segLen = dist2D(points[segIdx], points[segIdx + 1]);
    }
    const a = points[segIdx];
    const b = points[segIdx + 1];
    const t = segLen > 1e-12 ? Math.max(0, Math.min(1, (target - segStartDist) / segLen)) : 0;
    out.push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
  }
  const end = points[points.length - 1];
  out.push([end[0], end[1]]);
  return out;
}

function segOrient(a, b, c) {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

function onSeg(a, b, c, eps = 1e-9) {
  return (
    c[0] >= Math.min(a[0], b[0]) - eps &&
    c[0] <= Math.max(a[0], b[0]) + eps &&
    c[1] >= Math.min(a[1], b[1]) - eps &&
    c[1] <= Math.max(a[1], b[1]) + eps
  );
}

export function hasPolylineSelfIntersection(points, eps = 1e-9) {
  const n = points.length;
  if (n < 4) return false;
  const closed = dist2D(points[0], points[n - 1]) <= 1e-6;
  for (let i = 0; i < n - 1; i++) {
    for (let j = i + 2; j < n - 1; j++) {
      if (closed && i === 0 && j === n - 2) continue;
      const a = points[i];
      const b = points[i + 1];
      const c = points[j];
      const d = points[j + 1];
      const o1 = segOrient(a, b, c);
      const o2 = segOrient(a, b, d);
      const o3 = segOrient(c, d, a);
      const o4 = segOrient(c, d, b);
      if (((o1 > eps && o2 < -eps) || (o1 < -eps && o2 > eps)) && ((o3 > eps && o4 < -eps) || (o3 < -eps && o4 > eps))) {
        return true;
      }
      if (Math.abs(o1) <= eps && onSeg(a, b, c, eps)) return true;
      if (Math.abs(o2) <= eps && onSeg(a, b, d, eps)) return true;
      if (Math.abs(o3) <= eps && onSeg(c, d, a, eps)) return true;
      if (Math.abs(o4) <= eps && onSeg(c, d, b, eps)) return true;
    }
  }
  return false;
}

function minDistToNonAdjacentSegs(pt, allPoints, globalIdx) {
  let best = Infinity;
  for (let i = 0; i < allPoints.length - 1; i++) {
    // Only skip the two segments directly incident to vertex globalIdx.
    if (i === globalIdx - 1 || i === globalIdx) continue;
    const d = perpDistToSegment(pt, allPoints[i], allPoints[i + 1]);
    if (d < best) best = d;
  }
  return best;
}

function simplifyDPRec(points, tolM, allPoints, startIdx, endIdx, wallClearanceM) {
  if (points.length <= 2) return points.map((p) => [p[0], p[1]]);
  let maxD = -1;
  let idx = -1;
  let clearanceViolationIdx = -1;
  let maxViolation = -1;
  const first = points[0];
  const last = points[points.length - 1];
  const chordLen = dist2D(first, last);

  for (let i = 1; i < points.length - 1; i++) {
    const p = points[i];
    const d = perpDistToSegment(p, first, last);
    if (d > maxD) {
      maxD = d;
      idx = i;
    }
    // Topology-preserving thin-wall return guard (CGAL-inspired local clearance):
    // If dropping vertex p would pull the simplified chord closer than wallClearanceM
    // to any non-adjacent earlier/later leg while p itself preserves >= wallClearanceM,
    // keep p so narrow parallel return knees (e.g. 0.04..0.06m) are never collapsed.
    if (wallClearanceM > 0 && d > 1e-4 && chordLen > 1e-6 && allPoints.length >= 4) {
      const origClear = minDistToNonAdjacentSegs(p, allPoints, startIdx + i);
      if (origClear >= wallClearanceM - 1e-6 && Number.isFinite(origClear)) {
        const dx = last[0] - first[0];
        const dz = last[1] - first[1];
        const t = Math.max(0, Math.min(1, ((p[0] - first[0]) * dx + (p[1] - first[1]) * dz) / (chordLen * chordLen)));
        const proj = [first[0] + t * dx, first[1] + t * dz];
        const newClear = minDistToNonAdjacentSegs(proj, allPoints, startIdx + i);
        if (newClear < wallClearanceM - 1e-6 && newClear < origClear - 1e-4) {
          const drop = origClear - newClear;
          if (drop > maxViolation) {
            maxViolation = drop;
            clearanceViolationIdx = i;
          }
        }
      }
    }
  }

  const splitIdx = maxD > tolM && idx > 0 ? idx : clearanceViolationIdx;
  if (splitIdx > 0) {
    const midGlobal = startIdx + splitIdx;
    const left = simplifyDPRec(points.slice(0, splitIdx + 1), tolM, allPoints, startIdx, midGlobal, wallClearanceM);
    const right = simplifyDPRec(points.slice(splitIdx), tolM, allPoints, midGlobal, endIdx, wallClearanceM);
    return left.slice(0, -1).concat(right);
  }
  return [[first[0], first[1]], [last[0], last[1]]];
}

export function simplifyDP(points, tolM = 0.03, { preserveWallClearanceM = HARD_MIN_WALL_CLEARANCE_M } = {}) {
  if (points.length <= 2) return points.map((p) => [p[0], p[1]]);
  return simplifyDPRec(points, tolM, points, 0, points.length - 1, preserveWallClearanceM);
}

export function measureClosure(points, opts = {}) {
  if (points.length < 2) {
    return { gapM: Infinity, arcLengthM: 0, ratio: Infinity, isClosedCandidate: false };
  }
  const gapM = dist2D(points[0], points[points.length - 1]);
  const arcLengthM = computeArcLength(points);
  const ratio = arcLengthM > 1e-12 ? gapM / arcLengthM : Infinity;
  const maxGapM = Math.min(opts.closeGapMaxM ?? HARD_CLOSE_GAP_MAX_M, HARD_CLOSE_GAP_MAX_M);
  const maxRatio = Math.min(opts.closeGapRatio ?? opts.closeRatio ?? HARD_CLOSE_GAP_RATIO, HARD_CLOSE_GAP_RATIO);
  return {
    gapM,
    arcLengthM,
    ratio,
    isClosedCandidate: points.length >= 4 && gapM <= maxGapM && ratio <= maxRatio,
  };
}
