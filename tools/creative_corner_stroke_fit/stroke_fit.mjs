// VW-613 / VW-680 / H13 prerequisite: pure CPU automatic stroke fitting contract.
// Classifies & fits world-metre 2D pointer strokes [x, z] into one authoritative
// geometric description: 'line' | 'arc' | 'circle' | 'polyline' (explicit fallback).
// Uses centroid-shifted PCA orthogonal line fit and Taubin algebraic circle fit
// (numerically stable for large offsets, avoids Kåsa small-arc bias and collinear blow-up).
// Always retains lossless frozen rawPoints and resampledPoints. Zero DOM / WebGL deps.
import { deepFreezeClone } from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';
import {
  DEFAULT_CLOSE_GAP_MAX_M,
  DEFAULT_CLOSE_GAP_RATIO,
  DEFAULT_RESAMPLE_STEP_M,
  HARD_CLOSE_GAP_MAX_M,
  HARD_CLOSE_GAP_RATIO,
  HARD_MAX_SINGLE_CIRCLE_SPAN_RAD,
  hasPolylineSelfIntersection,
  assertFiniteOption,
  computeArcLength,
  dedupeAndDejitter,
  dist2D,
  makeStrokeError,
  measureClosure,
  resampleByArcLength,
  simplifyDP,
  validatePreprocessOptions,
  validateRawPoints,
} from './stroke_preprocess.mjs';

const MIN_SEG_M = 0.05;
const TWO_PI = Math.PI * 2;

export const DEFAULT_FIT_OPTIONS = Object.freeze({
  resampleStepM: DEFAULT_RESAMPLE_STEP_M,
  simplifyTolM: 0.03,
  lineRmsMaxM: 0.08,
  lineMaxErrM: 0.18,
  lineRmsRatioMax: 0.035,
  circleRmsMaxM: 0.10,
  circleMaxErrM: 0.24,
  circleRmsRatioMax: 0.055,
  minArcSpanRad: (35 * Math.PI) / 180,
  minCircleSpanRad: (340 * Math.PI) / 180,
  maxSingleCircleSpanRad: HARD_MAX_SINGLE_CIRCLE_SPAN_RAD,
  minRadiusM: 0.20,
  maxRadiusM: 500.0,
  minSagittaM: 0.08,
  // Strict auto-close tolerance so intentional doorway openings (e.g. >=0.5m) are NEVER sealed.
  closeGapMaxM: HARD_CLOSE_GAP_MAX_M,
  closeGapRatio: HARD_CLOSE_GAP_RATIO,
  suggestCloseGapMaxM: DEFAULT_CLOSE_GAP_MAX_M,
  suggestCloseGapRatio: DEFAULT_CLOSE_GAP_RATIO,
  allowAutoClose: true,
  hysteresisMargin: 0.015,
  forceFreeform: false,
  prevKind: null,
});

function isFinitePair(p) {
  return Array.isArray(p) && p.length === 2 && Number.isFinite(p[0]) && Number.isFinite(p[1]);
}

export function validateFitOptions(opts = {}) {
  validatePreprocessOptions(opts);
  const finiteFields = [
    ['lineRmsMaxM', 0, 5.0],
    ['lineMaxErrM', 0, 5.0],
    ['lineRmsRatioMax', 0, 1.0],
    ['circleRmsMaxM', 0, 5.0],
    ['circleMaxErrM', 0, 5.0],
    ['circleRmsRatioMax', 0, 1.0],
    ['minArcSpanRad', 0, TWO_PI],
    ['minCircleSpanRad', 0, TWO_PI],
    ['maxSingleCircleSpanRad', Math.PI, HARD_MAX_SINGLE_CIRCLE_SPAN_RAD],
    ['minSagittaM', 0, 5.0],
    ['suggestCloseGapMaxM', 0, 5.0],
    ['suggestCloseGapRatio', 0, 1.0],
    ['hysteresisMargin', 0, 0.5],
  ];
  for (const [k, lo, hi] of finiteFields) {
    if (opts[k] !== undefined) {
      assertFiniteOption(k, opts[k], lo, hi);
    }
  }
}

function normalizeAngleDelta(d) {
  let a = d;
  while (a > Math.PI) a -= TWO_PI;
  while (a < -Math.PI) a += TWO_PI;
  return a;
}

function computeCentroid(points) {
  let sx = 0;
  let sz = 0;
  for (let i = 0; i < points.length; i++) {
    sx += points[i][0];
    sz += points[i][1];
  }
  return [sx / points.length, sz / points.length];
}

// Exact 2x2 PCA orthogonal (total least squares) line fit.
export function fitLinePCA(points) {
  if (!Array.isArray(points) || points.length < 2) return null;
  const [mx, mz] = computeCentroid(points);
  let cxx = 0;
  let czz = 0;
  let cxz = 0;
  for (let i = 0; i < points.length; i++) {
    const dx = points[i][0] - mx;
    const dz = points[i][1] - mz;
    cxx += dx * dx;
    czz += dz * dz;
    cxz += dx * dz;
  }
  const trace = cxx + czz;
  if (!Number.isFinite(trace) || trace <= 1e-18) return null;
  const theta = 0.5 * Math.atan2(2 * cxz, cxx - czz);
  const ux = Math.cos(theta);
  const uz = Math.sin(theta);
  const nx = -uz;
  const nz = ux;

  let tMin = Infinity;
  let tMax = -Infinity;
  let sumSq = 0;
  let maxResidualM = 0;
  for (let i = 0; i < points.length; i++) {
    const dx = points[i][0] - mx;
    const dz = points[i][1] - mz;
    const t = dx * ux + dz * uz;
    const r = Math.abs(dx * nx + dz * nz);
    if (t < tMin) tMin = t;
    if (t > tMax) tMax = t;
    sumSq += r * r;
    if (r > maxResidualM) maxResidualM = r;
  }
  const lengthM = tMax - tMin;
  if (!Number.isFinite(lengthM) || lengthM < MIN_SEG_M) return null;

  // Align direction with original stroke start -> end progression.
  const firstProj = (points[0][0] - mx) * ux + (points[0][1] - mz) * uz;
  const lastProj = (points[points.length - 1][0] - mx) * ux + (points[points.length - 1][1] - mz) * uz;
  const t0 = firstProj <= lastProj ? tMin : tMax;
  const t1 = firstProj <= lastProj ? tMax : tMin;
  const start = [mx + t0 * ux, mz + t0 * uz];
  const end = [mx + t1 * ux, mz + t1 * uz];
  const rmsResidualM = Math.sqrt(sumSq / points.length);
  const maxErrRatio = rmsResidualM / Math.max(lengthM, 1e-9);

  if (!isFinitePair(start) || !isFinitePair(end) || !Number.isFinite(rmsResidualM)) return null;
  return {
    kind: 'line',
    start,
    end,
    lengthM,
    rmsResidualM,
    maxResidualM,
    residualRatio: maxErrRatio,
  };
}

// Centroid-shifted Taubin algebraic circle fit with safeguarded Newton root-finding.
export function fitCircleTaubin(points, opts = {}) {
  const minRadiusM = opts.minRadiusM ?? DEFAULT_FIT_OPTIONS.minRadiusM;
  const maxRadiusM = opts.maxRadiusM ?? DEFAULT_FIT_OPTIONS.maxRadiusM;
  if (!Array.isArray(points) || points.length < 3) return null;

  const [mx, mz] = computeCentroid(points);
  let Mxx = 0;
  let Mzz = 0;
  let Mxz = 0;
  let Mxr = 0;
  let Mzr = 0;
  let Mrr = 0;
  const n = points.length;

  for (let i = 0; i < n; i++) {
    const x = points[i][0] - mx;
    const z = points[i][1] - mz;
    const r2 = x * x + z * z;
    Mxx += x * x;
    Mzz += z * z;
    Mxz += x * z;
    Mxr += x * r2;
    Mzr += z * r2;
    Mrr += r2 * r2;
  }
  Mxx /= n;
  Mzz /= n;
  Mxz /= n;
  Mxr /= n;
  Mzr /= n;
  Mrr /= n;

  const Mz = Mxx + Mzz;
  if (!Number.isFinite(Mz) || Mz <= 1e-12) return null;
  const Covxz = Mxx * Mzz - Mxz * Mxz;
  if (!Number.isFinite(Covxz) || Covxz <= 1e-14 * Mz * Mz) {
    // Degenerate or collinear point set.
    return null;
  }

  const Varz = Mrr - Mz * Mz;
  const A3 = 4 * Mz;
  const A2 = -3 * Mz * Mz - Mrr;
  const A1 = Varz * Mz + 4 * Covxz * Mz - Mxr * Mxr - Mzr * Mzr;
  const A0 = Mxr * (Mxr * Mzz - Mzr * Mxz) + Mzr * (Mzr * Mxx - Mxr * Mxz) - Varz * Covxz;
  const A22 = A2 + A2;
  const A33 = A3 + A3 + A3;

  let x = 0;
  let y = A0;
  for (let iter = 0; iter < 24; iter++) {
    const dy = A1 + x * (A22 + A33 * x);
    if (!Number.isFinite(dy) || Math.abs(dy) < 1e-18) break;
    const xNext = x - y / dy;
    if (!Number.isFinite(xNext)) break;
    if (Math.abs(xNext - x) < 1e-12) {
      x = xNext;
      break;
    }
    const yNext = A0 + xNext * (A1 + xNext * (A2 + xNext * A3));
    if (Math.abs(yNext) >= Math.abs(y)) break;
    x = xNext;
    y = yNext;
  }

  const det = x * x - x * Mz + Covxz;
  if (!Number.isFinite(det) || Math.abs(det) < 1e-16) return null;
  const cxLocal = (Mxr * (Mzz - x) - Mzr * Mxz) / det / 2;
  const czLocal = (Mzr * (Mxx - x) - Mxr * Mxz) / det / 2;
  const radius = Math.sqrt(cxLocal * cxLocal + czLocal * czLocal + Mz + 2 * x);
  const center = [mx + cxLocal, mz + czLocal];

  if (!isFinitePair(center) || !Number.isFinite(radius) || radius < minRadiusM || radius > maxRadiusM) {
    return null;
  }

  // Compute radial residuals, monotonic unwrapped angular span, and direction.
  let sumSq = 0;
  let maxResidualM = 0;
  let prevAngle = Math.atan2(points[0][1] - center[1], points[0][0] - center[0]);
  let unwrapped = 0;
  let minUnwrapped = 0;
  let maxUnwrapped = 0;
  let absTurn = 0;
  let posTurn = 0;
  let negTurn = 0;

  for (let i = 0; i < n; i++) {
    const dx = points[i][0] - center[0];
    const dz = points[i][1] - center[1];
    const rErr = Math.abs(Math.hypot(dx, dz) - radius);
    sumSq += rErr * rErr;
    if (rErr > maxResidualM) maxResidualM = rErr;
    if (i > 0) {
      const ang = Math.atan2(dz, dx);
      const da = normalizeAngleDelta(ang - prevAngle);
      unwrapped += da;
      absTurn += Math.abs(da);
      if (da > 0) posTurn += da;
      else negTurn += -da;
      if (unwrapped < minUnwrapped) minUnwrapped = unwrapped;
      if (unwrapped > maxUnwrapped) maxUnwrapped = unwrapped;
      prevAngle = ang;
    }
  }

  const startAngleRad = Math.atan2(points[0][1] - center[1], points[0][0] - center[0]);
  const endAngleRad = startAngleRad + unwrapped;
  const spanRad = Math.abs(unwrapped);
  const totalSpanRad = maxUnwrapped - minUnwrapped;
  const directionConsistency = absTurn > 1e-9 ? Math.abs(posTurn - negTurn) / absTurn : 0;
  const rmsResidualM = Math.sqrt(sumSq / n);
  const residualRatio = rmsResidualM / radius;
  const sagittaM = radius * (1 - Math.cos(Math.min(Math.PI, spanRad) / 2));
  const endpointGapM = dist2D(points[0], points[n - 1]);

  if (!Number.isFinite(rmsResidualM) || !Number.isFinite(spanRad)) return null;
  return {
    center,
    radius,
    startAngleRad,
    endAngleRad,
    sweepRad: unwrapped,
    spanRad,
    totalSpanRad,
    absTurnRad: absTurn,
    windingTurns: unwrapped / TWO_PI,
    directionConsistency,
    rmsResidualM,
    maxResidualM,
    residualRatio,
    sagittaM,
    endpointGapM,
  };
}

// Compute macroscopic inflection count on a coarse DP-simplified curve so
// hand-drawn radial jitter on a genuine circle/arc never triggers false S-curves.
function countInflections(points, simplifyTolM = 0.12, minTurnRad = 0.25) {
  const coarse = simplifyDP(points, simplifyTolM);
  let lastSign = 0;
  let flips = 0;
  for (let i = 1; i < coarse.length - 1; i++) {
    const v1x = coarse[i][0] - coarse[i - 1][0];
    const v1z = coarse[i][1] - coarse[i - 1][1];
    const v2x = coarse[i + 1][0] - coarse[i][0];
    const v2z = coarse[i + 1][1] - coarse[i][1];
    const l1 = Math.hypot(v1x, v1z);
    const l2 = Math.hypot(v2x, v2z);
    if (l1 < 1e-6 || l2 < 1e-6) continue;
    const ang = Math.atan2(v1x * v2z - v1z * v2x, v1x * v2x + v1z * v2z);
    if (Math.abs(ang) >= minTurnRad) {
      const sign = ang > 0 ? 1 : -1;
      if (lastSign !== 0 && sign !== lastSign) flips++;
      lastSign = sign;
    }
  }
  return flips;
}

// Detect sharp interior corner bends (e.g. L-corners / rectangles) so they fall back to polyline.
function maxInteriorCornerRad(points, windowSteps = 2) {
  let maxBend = 0;
  for (let i = windowSteps; i < points.length - windowSteps; i++) {
    const a = points[i - windowSteps];
    const b = points[i];
    const c = points[i + windowSteps];
    const v1x = b[0] - a[0];
    const v1z = b[1] - a[1];
    const v2x = c[0] - b[0];
    const v2z = c[1] - b[1];
    const l1 = Math.hypot(v1x, v1z);
    const l2 = Math.hypot(v2x, v2z);
    if (l1 < 1e-6 || l2 < 1e-6) continue;
    const bend = Math.abs(Math.atan2(v1x * v2z - v1z * v2x, v1x * v2x + v1z * v2z));
    if (bend > maxBend) maxBend = bend;
  }
  return maxBend;
}

function buildPolylineFallback(cleanPoints, resampled, opts, reason) {
  const simplified = simplifyDP(cleanPoints, opts.simplifyTolM);
  const arcLengthM = computeArcLength(simplified);
  return {
    kind: 'polyline',
    closed: false,
    points: simplified,
    arcLengthM,
    rmsResidualM: 0,
    maxResidualM: 0,
    fallbackReason: reason,
  };
}

export function fitStroke(rawPoints, userOpts = {}) {
  const opts = { ...DEFAULT_FIT_OPTIONS, ...userOpts };
  validateFitOptions(opts);
  const validated = validateRawPoints(rawPoints, opts);
  const cleanPoints = dedupeAndDejitter(validated, opts);
  const resampled = resampleByArcLength(cleanPoints, opts.resampleStepM, opts);
  const arcLengthM = computeArcLength(cleanPoints);
  const closure = measureClosure(cleanPoints, opts);

  if (opts.forceFreeform) {
    return deepFreezeClone({
      kind: 'polyline',
      reason: 'FORCE_FREEFORM',
      geometry: buildPolylineFallback(cleanPoints, resampled, opts, 'FORCE_FREEFORM'),
      metrics: {
        rawCount: validated.length,
        cleanCount: cleanPoints.length,
        resampledCount: resampled.length,
        arcLengthM,
        endpointGapM: closure.gapM,
      },
      rawPoints: validated,
      resampledPoints: resampled,
    });
  }

  const hBonus = (kind) => (opts.prevKind === kind ? opts.hysteresisMargin : 0);

  // 1. Evaluate Line fit & macroscopic corners/inflections on resampled points (sample-density invariant).
  const inflections = countInflections(resampled, Math.max(0.12, opts.circleRmsMaxM * 1.2));
  const sharpCorner = maxInteriorCornerRad(resampled, 2);
  const line = fitLinePCA(resampled);
  const startEndDriftOk =
    !!line &&
    dist2D(cleanPoints[0], line.start) <= 0.25 &&
    dist2D(cleanPoints[cleanPoints.length - 1], line.end) <= 0.25;
  const lineArcRatioOk = !!line && arcLengthM <= line.lengthM * 1.12 + 0.05;
  const linePass =
    !!line &&
    !closure.isClosedCandidate &&
    startEndDriftOk &&
    lineArcRatioOk &&
    line.rmsResidualM <= opts.lineRmsMaxM + hBonus('line') &&
    line.maxResidualM <= opts.lineMaxErrM + hBonus('line') * 2 &&
    line.residualRatio <= opts.lineRmsRatioMax + hBonus('line') * 0.5;

  // 2. Evaluate Circle / Arc fit on resampled points.
  // Fit sparse strokes (e.g. 9-point octagon) on clean vertices to avoid chord shrinkage.
  const circleInput = cleanPoints.length <= 24 ? cleanPoints : resampled;
  const circle = circleInput.length >= 4 && inflections === 0 ? fitCircleTaubin(circleInput, opts) : null;

  // Winding / multi-loop guard (R4): NEVER silently collapse double-turn or opposing-turn loops into one circle.
  const maxSingleSpan = opts.maxSingleCircleSpanRad ?? DEFAULT_FIT_OPTIONS.maxSingleCircleSpanRad;
  const isMultiLoop =
    !!circle &&
    (circle.spanRad > maxSingleSpan ||
      circle.totalSpanRad > maxSingleSpan ||
      circle.absTurnRad > TWO_PI * 1.35);

  const isCircleSpan =
    !!circle &&
    !isMultiLoop &&
    (circle.spanRad >= opts.minCircleSpanRad - (opts.prevKind === 'circle' ? 0.06 : 0) ||
      circle.totalSpanRad >= opts.minCircleSpanRad - (opts.prevKind === 'circle' ? 0.06 : 0));
  // Hard cap: never scale auto-close limit above HARD_CLOSE_GAP_MAX_M (prevents sealing doorways on large rings).
  const hardCloseCapM = Math.min(opts.closeGapMaxM, HARD_CLOSE_GAP_MAX_M);
  const hardCloseRatio = Math.min(opts.closeGapRatio, HARD_CLOSE_GAP_RATIO);
  const circleCloseLimitM = circle
    ? Math.min(hardCloseCapM, hardCloseRatio * circle.radius)
    : 0;
  const suggestCloseLimitM = circle
    ? Math.min(opts.suggestCloseGapMaxM * Math.max(1, circle.radius / 2.5), opts.suggestCloseGapRatio * circle.radius)
    : 0;
  const nearClosedOpening =
    !!circle &&
    !isMultiLoop &&
    circle.endpointGapM > circleCloseLimitM &&
    circle.endpointGapM <= suggestCloseLimitM &&
    circle.spanRad >= (290 * Math.PI) / 180;
  const circlePass =
    opts.allowAutoClose &&
    !!circle &&
    !isMultiLoop &&
    isCircleSpan &&
    circle.directionConsistency >= 0.85 &&
    sharpCorner < 1.15 &&
    circle.endpointGapM <= circleCloseLimitM &&
    circle.rmsResidualM <= opts.circleRmsMaxM + hBonus('circle') &&
    circle.maxResidualM <= opts.circleMaxErrM + hBonus('circle') * 2 &&
    circle.residualRatio <= opts.circleRmsRatioMax + hBonus('circle') * 0.5;

  const arcPass =
    !!circle &&
    !isMultiLoop &&
    !circlePass &&
    circle.spanRad >= opts.minArcSpanRad - (opts.prevKind === 'arc' ? 0.08 : 0) &&
    circle.spanRad < TWO_PI &&
    circle.directionConsistency >= 0.85 &&
    sharpCorner < 1.15 &&
    circle.sagittaM >= opts.minSagittaM &&
    circle.rmsResidualM <= opts.circleRmsMaxM + hBonus('arc') &&
    circle.maxResidualM <= opts.circleMaxErrM + hBonus('arc') * 2 &&
    circle.residualRatio <= opts.circleRmsRatioMax + hBonus('arc') * 0.5;

  let chosen;
  let reason;
  if (circlePass) {
    chosen = {
      kind: 'circle',
      closed: true,
      openingPreserved: false,
      openingGapM: 0,
      center: circle.center,
      radius: circle.radius,
      startAngleRad: circle.startAngleRad,
      sweepRad: circle.sweepRad >= 0 ? TWO_PI : -TWO_PI,
      arcLengthM: TWO_PI * circle.radius,
      rmsResidualM: circle.rmsResidualM,
      maxResidualM: circle.maxResidualM,
      residualRatio: circle.residualRatio,
    };
    reason = 'CIRCLE_FIT';
  } else if (linePass) {
    chosen = {
      kind: 'line',
      closed: false,
      openingPreserved: true,
      openingGapM: line.lengthM,
      start: line.start,
      end: line.end,
      lengthM: line.lengthM,
      arcLengthM: line.lengthM,
      rmsResidualM: line.rmsResidualM,
      maxResidualM: line.maxResidualM,
      residualRatio: line.residualRatio,
    };
    reason = 'LINE_FIT';
  } else if (arcPass) {
    const startPt = [cleanPoints[0][0], cleanPoints[0][1]];
    const endPt = [cleanPoints[cleanPoints.length - 1][0], cleanPoints[cleanPoints.length - 1][1]];
    const openingGapM = dist2D(startPt, endPt);
    const openingPreserved = !circlePass && openingGapM > 1e-6;
    chosen = {
      kind: 'arc',
      closed: false,
      openingPreserved,
      openingGapM,
      start: startPt,
      end: endPt,
      closeSuggestion: nearClosedOpening || (!opts.allowAutoClose && isCircleSpan)
        ? { suggested: true, gapM: openingGapM, reason: !opts.allowAutoClose ? 'AUTO_CLOSE_DISABLED' : 'NEAR_CLOSED_GAP_PRESERVED' }
        : { suggested: false, gapM: openingGapM, reason: 'OPEN_ARC' },
      center: circle.center,
      radius: circle.radius,
      startAngleRad: circle.startAngleRad,
      endAngleRad: circle.endAngleRad,
      sweepRad: circle.sweepRad,
      arcLengthM: circle.radius * circle.spanRad,
      rmsResidualM: circle.rmsResidualM,
      maxResidualM: circle.maxResidualM,
      residualRatio: circle.residualRatio,
      sagittaM: circle.sagittaM,
    };
    reason = nearClosedOpening ? 'OPEN_ARC_GAP_PRESERVED' : (!opts.allowAutoClose && isCircleSpan ? 'OPEN_ARC_NO_AUTOCLOSE' : 'ARC_FIT');
  } else {
    const fbReason = isMultiLoop
      ? 'MULTI_LOOP_DETECTED'
      : inflections > 0
        ? 'INFLECTION_DETECTED'
        : sharpCorner >= 1.15
          ? 'SHARP_CORNER_DETECTED'
          : !startEndDriftOk || !lineArcRatioOk
            ? 'PATH_REVERSAL_OR_CORNER'
            : isCircleSpan && circle && circle.endpointGapM > circleCloseLimitM
              ? 'OPEN_GAP_TOO_LARGE'
              : 'RESIDUAL_EXCEEDED';
    const rawSelfIntersecting = hasPolylineSelfIntersection(cleanPoints);
    chosen = buildPolylineFallback(cleanPoints, resampled, opts, fbReason);
    const simplifiedSelfIntersecting = hasPolylineSelfIntersection(chosen.points);
    if (isMultiLoop) {
      chosen.rejected = true;
      chosen.windingTurns = Math.round(circle.windingTurns * 100) / 100;
      chosen.absTurnRad = circle.absTurnRad;
      if (rawSelfIntersecting || simplifiedSelfIntersecting) {
        chosen.selfIntersecting = true;
      }
      reason = fbReason;
    } else if (rawSelfIntersecting || simplifiedSelfIntersecting) {
      chosen.rejected = true;
      chosen.selfIntersecting = true;
      chosen.rawSelfIntersecting = rawSelfIntersecting;
      chosen.fallbackReason = 'SELF_INTERSECTION';
      reason = 'SELF_INTERSECTION';
    } else {
      reason = fbReason;
    }
  }

  // Final post-condition guard: zero NaN / Infinity in exported geometry.
  if (!Number.isFinite(chosen.arcLengthM) || !Number.isFinite(chosen.rmsResidualM)) {
    throw makeStrokeError('NON_FINITE_FIT_OUTPUT', 'Fitted geometry produced non-finite metrics');
  }

  return deepFreezeClone({
    kind: chosen.kind,
    reason,
    geometry: chosen,
    metrics: {
      rawCount: validated.length,
      cleanCount: cleanPoints.length,
      resampledCount: resampled.length,
      arcLengthM,
      endpointGapM: closure.gapM,
      inflections,
      sharpCornerRad: sharpCorner,
      lineRmsM: line ? line.rmsResidualM : null,
      circleRmsM: circle ? circle.rmsResidualM : null,
      circleRadiusM: circle ? circle.radius : null,
      windingTurns: circle ? circle.windingTurns : 0,
      absTurnRad: circle ? circle.absTurnRad : 0,
      isMultiLoop,
    },
    rawPoints: validated,
    resampledPoints: resampled,
  });
}

// Deterministically sample an authoritative fitStroke result into [x, z] polyline points
// respecting MIN_SEG_M (0.05 m) for downstream planGesture consumption.
export function sampleFittedGeometry(fitResult, opts = {}) {
  const g = fitResult?.geometry;
  if (!g || typeof g.kind !== 'string') {
    throw makeStrokeError('INVALID_FIT_RESULT', 'Expected a fitStroke result with geometry');
  }
  if (g.rejected === true) {
    throw makeStrokeError('FIT_REJECTED', `Cannot sample rejected stroke fit (${fitResult.reason || 'REJECTED'})`, {
      reason: fitResult.reason ?? 'REJECTED',
      windingTurns: g.windingTurns ?? null,
    });
  }
  const stepM = Math.max(MIN_SEG_M, opts.stepM ?? 0.25);

  if (g.kind === 'line') {
    return [[g.start[0], g.start[1]], [g.end[0], g.end[1]]];
  }
  if (g.kind === 'circle') {
    const circ = TWO_PI * g.radius;
    const segs = Math.max(12, Math.ceil(circ / stepM));
    const pts = [];
    for (let i = 0; i <= segs; i++) {
      const a = g.startAngleRad + (g.sweepRad >= 0 ? 1 : -1) * (TWO_PI * (i % segs)) / segs;
      pts.push([g.center[0] + g.radius * Math.cos(a), g.center[1] + g.radius * Math.sin(a)]);
    }
    return pts;
  }
  if (g.kind === 'arc') {
    const len = g.radius * Math.abs(g.sweepRad);
    const segs = Math.max(2, Math.ceil(len / stepM));
    const pts = [];
    for (let i = 0; i <= segs; i++) {
      const a = g.startAngleRad + (g.sweepRad * i) / segs;
      pts.push([g.center[0] + g.radius * Math.cos(a), g.center[1] + g.radius * Math.sin(a)]);
    }
    return pts;
  }
  return g.points.map((p) => [p[0], p[1]]);
}
