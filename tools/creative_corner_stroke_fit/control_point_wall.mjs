// VW-613 / VW-680 / H13 (Option B prototype): editable control-point wall centerline.
// Aligned with tiny-glade-control-point-architecture-20261230-2156.md:
// - Source of truth is an ordered, immutable list of editable control points + role/material params.
// - Raw pointer samples are intent/diagnostic input only, never persistent wall authority.
// - Topology legality (self-intersection) and MIN_SEG_M (0.05m) are checked BEFORE any simplification.
// - Slight closed-loop overdraw (e.g. 361deg circle) yields explicit 'suggest_close' instead of silent write.
// Zero DOM / WebGL deps; pure CPU contract ready to plug into ManualPartTransactionPort.
import { MAX_ABS_COORD_M, deepFreezeClone } from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';
import {
  HARD_MAX_SINGLE_CIRCLE_SPAN_RAD,
  dist2D,
  hasPolylineSelfIntersection,
  makeStrokeError,
} from './stroke_preprocess.mjs';
import { fitStroke } from './stroke_fit.mjs';

export const MIN_CONTROL_SEG_M = 0.05;
const TWO_PI = Math.PI * 2;

function assertFinitePoint(pt, label = 'point') {
  if (!Array.isArray(pt) || pt.length !== 2 || !Number.isFinite(pt[0]) || !Number.isFinite(pt[1])) {
    throw makeStrokeError('INVALID_CONTROL_POINT', `${label} must be a finite [x, z] pair`, { pt });
  }
  if (Math.abs(pt[0]) > MAX_ABS_COORD_M || Math.abs(pt[1]) > MAX_ABS_COORD_M) {
    throw makeStrokeError('CONTROL_POINT_OUT_OF_BOUNDS', `${label} exceeds MAX_ABS_COORD_M (${MAX_ABS_COORD_M})`, { pt });
  }
  return [pt[0], pt[1]];
}

function assertPositiveFinite(name, val) {
  if (typeof val !== 'number' || !Number.isFinite(val) || val <= 0) {
    throw makeStrokeError('INVALID_WALL_PARAM', `${name} must be a positive finite number`, { name, val });
  }
  return val;
}

function validateControlTopology(points, closed) {
  const n = points.length;
  if (closed && n < 3) {
    throw makeStrokeError('CLOSED_WALL_TOO_FEW_POINTS', 'Closed wall requires at least 3 control points', { count: n });
  }
  if (!closed && n < 2) {
    throw makeStrokeError('WALL_TOO_FEW_POINTS', 'Wall requires at least 2 control points', { count: n });
  }
  const segCount = closed ? n : n - 1;
  for (let i = 0; i < segCount; i++) {
    const a = points[i];
    const b = points[(i + 1) % n];
    const len = dist2D(a, b);
    if (len < MIN_CONTROL_SEG_M - 1e-9) {
      throw makeStrokeError('SEGMENT_TOO_SHORT', `Segment ${i} length ${len.toFixed(4)}m < MIN_CONTROL_SEG_M (${MIN_CONTROL_SEG_M}m)`, {
        segmentIndex: i,
        lengthM: len,
      });
    }
  }
  const poly = closed ? points.concat([points[0]]) : points;
  if (hasPolylineSelfIntersection(poly)) {
    throw makeStrokeError('SELF_INTERSECTION', 'Control-point centerline self-intersects', { closed });
  }
}

export function createControlPointWall({
  id = 'wall/0',
  points,
  closed = false,
  role = 'wood',
  construction = 'solid',
  height = 2.4,
  depthM = 0.04,
  baseY = 0.0,
  seed = 0,
} = {}) {
  if (typeof id !== 'string' || id.length === 0) {
    throw makeStrokeError('INVALID_WALL_ID', 'Wall id must be a non-empty string', { id });
  }
  if (typeof closed !== 'boolean') {
    throw makeStrokeError('INVALID_WALL_PARAM', 'closed must be a boolean', { closed });
  }
  if (!Array.isArray(points)) {
    throw makeStrokeError('INVALID_CONTROL_POINT', 'points must be an array of [x, z] pairs');
  }
  assertPositiveFinite('height', height);
  assertPositiveFinite('depthM', depthM);
  if (typeof baseY !== 'number' || !Number.isFinite(baseY)) {
    throw makeStrokeError('INVALID_WALL_PARAM', 'baseY must be finite', { baseY });
  }
  if (typeof seed !== 'number' || !Number.isFinite(seed)) {
    throw makeStrokeError('INVALID_WALL_PARAM', 'seed must be finite', { seed });
  }
  const clean = points.map((p, i) => assertFinitePoint(p, `points[${i}]`));
  validateControlTopology(clean, closed);
  return deepFreezeClone({
    kind: 'control_point_wall',
    id,
    points: clean,
    closed,
    role,
    construction,
    height,
    depthM,
    baseY,
    seed,
  });
}

export function wallToSegments(wall) {
  const n = wall.points.length;
  const segCount = wall.closed ? n : n - 1;
  const out = [];
  for (let i = 0; i < segCount; i++) {
    const start = wall.points[i];
    const end = wall.points[(i + 1) % n];
    out.push({
      id: `${wall.id}/seg-${i}`,
      index: i,
      start: [start[0], start[1]],
      end: [end[0], end[1]],
      lengthM: dist2D(start, end),
      role: wall.role,
      construction: wall.construction,
      height: wall.height,
      depthM: wall.depthM,
      baseY: wall.baseY,
      seed: wall.seed,
    });
  }
  return deepFreezeClone(out);
}

export function moveControlPoint(wall, index, nextPt) {
  if (!Number.isInteger(index) || index < 0 || index >= wall.points.length) {
    throw makeStrokeError('INVALID_CONTROL_INDEX', `Index ${index} out of bounds`, { index, count: wall.points.length });
  }
  const pt = assertFinitePoint(nextPt, 'nextPt');
  const nextPoints = wall.points.map((p, i) => (i === index ? pt : [p[0], p[1]]));
  validateControlTopology(nextPoints, wall.closed);
  return deepFreezeClone({ ...wall, points: nextPoints });
}

export function insertControlPoint(wall, afterIndex, nextPt) {
  const maxAfter = wall.closed ? wall.points.length - 1 : wall.points.length - 2;
  if (!Number.isInteger(afterIndex) || afterIndex < 0 || afterIndex > maxAfter) {
    throw makeStrokeError('INVALID_CONTROL_INDEX', `afterIndex ${afterIndex} out of bounds`, { afterIndex, maxAfter });
  }
  const pt = assertFinitePoint(nextPt, 'nextPt');
  const nextPoints = wall.points.map((p) => [p[0], p[1]]);
  nextPoints.splice(afterIndex + 1, 0, pt);
  validateControlTopology(nextPoints, wall.closed);
  return deepFreezeClone({ ...wall, points: nextPoints });
}

export function removeControlPoint(wall, index) {
  if (!Number.isInteger(index) || index < 0 || index >= wall.points.length) {
    throw makeStrokeError('INVALID_CONTROL_INDEX', `Index ${index} out of bounds`, { index, count: wall.points.length });
  }
  const nextPoints = wall.points.filter((_, i) => i !== index).map((p) => [p[0], p[1]]);
  validateControlTopology(nextPoints, wall.closed);
  return deepFreezeClone({ ...wall, points: nextPoints });
}

export function setWallClosed(wall, closed) {
  if (typeof closed !== 'boolean') {
    throw makeStrokeError('INVALID_WALL_PARAM', 'closed must be a boolean', { closed });
  }
  validateControlTopology(wall.points, closed);
  return deepFreezeClone({ ...wall, closed });
}

// Option A/B bridge: evaluate raw pointer samples WITHOUT silently overwriting user intent.
// - Raw self-intersection on a non-circle path -> status: 'rejected' (zero-write).
// - Slight circle overdraw (<= HARD_MAX_SINGLE_CIRCLE_SPAN_RAD, e.g. 361deg) -> status: 'suggest_close'
//   (requires explicit user confirmation before writing; never silently writes on raw crossover).
// - Valid open line / polyline -> status: 'valid' with editable proposedWall & segments.
export function evaluateWallSuggestion(rawSamples, wallOpts = {}) {
  if (!Array.isArray(rawSamples) || rawSamples.length < 2) {
    return deepFreezeClone({
      status: 'rejected',
      reason: 'TOO_FEW_POINTS',
      rawSelfIntersecting: false,
      proposedWall: null,
      segments: [],
    });
  }
  const cleanRaw = rawSamples.map((p, i) => assertFinitePoint(p, `rawSamples[${i}]`));
  const rawSelfIntersecting = hasPolylineSelfIntersection(cleanRaw);
  const fit = fitStroke(cleanRaw);

  // Explicit closed-loop suggestion only when fitStroke produced a valid non-rejected circle
  // within HARD_MAX_SINGLE_CIRCLE_SPAN_RAD (380deg). Never silently auto-commit raw overdraw.
  if (fit.kind === 'circle' && !fit.geometry.rejected && fit.geometry.sweepRad <= HARD_MAX_SINGLE_CIRCLE_SPAN_RAD) {
    return deepFreezeClone({
      status: 'suggest_close',
      reason: rawSelfIntersecting ? 'OVERDRAW_CIRCLE_SUGGESTION' : 'CLOSED_CIRCLE_SUGGESTION',
      rawSelfIntersecting,
      requiresConfirmation: true,
      center: fit.geometry.center,
      radius: fit.geometry.radius,
      sweepRad: fit.geometry.sweepRad,
      proposedWall: null,
      segments: [],
    });
  }

  // Reject any raw self-intersection or rejected fit (including 390..720deg multi-loops).
  if (rawSelfIntersecting || fit.geometry.rejected) {
    return deepFreezeClone({
      status: 'rejected',
      reason: rawSelfIntersecting && fit.reason !== 'MULTI_LOOP_DETECTED' ? 'SELF_INTERSECTION' : fit.reason,
      rawSelfIntersecting,
      proposedWall: null,
      segments: [],
    });
  }

  const pts = fit.kind === 'line'
    ? [fit.geometry.start, fit.geometry.end]
    : fit.kind === 'polyline'
      ? fit.geometry.points
      : cleanRaw;

  const wall = createControlPointWall({ ...wallOpts, points: pts, closed: false });
  return deepFreezeClone({
    status: 'valid',
    reason: fit.reason,
    rawSelfIntersecting: false,
    requiresConfirmation: false,
    proposedWall: wall,
    segments: wallToSegments(wall),
  });
}
