const validPoint = (point) => Array.isArray(point) && point.length === 3 && point.every(Number.isFinite);

export const SLASH_BLADE_TRAVEL_MS = 260;
export const SLASH_BLADE_FADE_MS = 100;
const clamp01 = (value) => Math.min(1, Math.max(0, value));
const ease = (value) => {
  const p = clamp01(value);
  return p * p * (3 - 2 * p);
};

// The visible blade has its own compact silhouette, but its origin moves on
// the original 3D polyline (including any Y change and unequal segments).
export function compileSlashPath(points) {
  const segments = [];
  let length = 0;
  if (!Array.isArray(points) || !points.every(validPoint)) return { segments, length };
  for (let i = 1; i < points.length; i += 1) {
    const start = points[i - 1];
    const delta = points[i].map((coord, axis) => coord - start[axis]);
    const span = Math.hypot(...delta);
    if (!span) continue;
    segments.push({
      start: [...start], delta, span, offset: length,
      forward: delta.map((coord) => coord / span),
    });
    length += span;
  }
  return { segments, length };
}

export function sampleSlashPath(path, progress) {
  if (!path?.length || !Number.isFinite(progress)) return null;
  const distance = clamp01(progress) * path.length;
  const segment = path.segments.find(({ offset, span }) => distance < offset + span) ?? path.segments.at(-1);
  const t = clamp01((distance - segment.offset) / segment.span);
  return {
    center: segment.start.map((coord, axis) => coord + segment.delta[axis] * t),
    forward: [...segment.forward],
  };
}

export function sampleSlashBlade(path, elapsedMs) {
  if (!path?.length || !Number.isFinite(elapsedMs) || elapsedMs < 0
    || elapsedMs >= SLASH_BLADE_TRAVEL_MS + SLASH_BLADE_FADE_MS) return null;
  const progress = clamp01(elapsedMs / SLASH_BLADE_TRAVEL_MS);
  const fade = ease((elapsedMs - SLASH_BLADE_TRAVEL_MS) / SLASH_BLADE_FADE_MS);
  return {
    ...sampleSlashPath(path, progress), progress,
    opacity: ease(elapsedMs / 30) * (1 - fade),
    trailProgress: Math.max(0, progress - Math.min(0.055, 1.2 / path.length)),
  };
}

// Called once per drawing frame. Wall-clock stalls cannot consume the entire
// effect without drawing it; normal frame times advance at ordinary speed.
export function advanceSlashVisualTime(age, previousTimestamp, frameTimestamp) {
  const step = previousTimestamp == null ? 12 : Math.min(66, Math.max(0, frameTimestamp - previousTimestamp));
  return Math.min(500, (age ?? 0) + step);
}

export function lanesForComparison(lanes) {
  if (!Array.isArray(lanes)) return [];
  const seen = new Set();
  return lanes.filter((lane) => {
    const { id, points, radius } = lane ?? {};
    if (typeof id !== "string" || !id || seen.has(id) || !Number.isFinite(radius) || radius <= 0
      || !Array.isArray(points) || points.length < 2 || !points.every(validPoint)
      || !points.some(([x, , z], i) => i && (x !== points[0][0] || z !== points[0][2]))) return false;
    seen.add(id);
    return true;
  });
}

// World-space x/z projection of the same path and radius the engine supplies.
// Segments use capsules, so bends and endpoints do not acquire square corners
// or get turned into a single fan spanning unoccupied space between lanes.
export function laneGeometry(lane, groundY = 0) {
  const fill = [];
  const distances = [];
  const outside = [];
  const track = [];
  let length = 0;
  const points = [];
  for (const point of lane.points) {
    const last = points.at(-1);
    const before = points.at(-2);
    if (last?.[0] === point[0] && last[2] === point[2]) continue;
    if (before) {
      const ax = last[0] - before[0], az = last[2] - before[2];
      const bx = point[0] - last[0], bz = point[2] - last[2];
      if (ax * bx + az * bz > 0 && Math.abs(ax * bz - az * bx) < 1e-8) points.pop();
    }
    points.push(point);
  }
  const segments = points.slice(1).map((end, i) => {
    const start = points[i];
    const dx = end[0] - start[0], dz = end[2] - start[2];
    const segmentLength = Math.hypot(dx, dz);
    const offset = length;
    length += segmentLength;
    return { start, end, dx, dz, offset, segmentLength };
  });
  const append = (a, b, c) => {
    for (const [x, z, along] of [a, b, c]) {
      fill.push(x, groundY, z);
      distances.push(along);
    }
  };
  for (const { start, end, dx, dz, offset, segmentLength } of segments) {
    if (!segmentLength) continue;
    const [x0, , z0] = start, [x1, , z1] = end;
    const t0 = offset / length, t1 = (offset + segmentLength) / length;
    const heading = Math.atan2(dz, dx);
    const ring = [];
    // Build a convex rounded-ended outline, then triangulate around its centre.
    for (const [x, z, angle, t] of [[x0, z0, heading + Math.PI / 2, t0], [x1, z1, heading - Math.PI / 2, t1]]) {
      for (let step = 0; step <= 8; step += 1) {
        const a = angle + step * Math.PI / 8;
        ring.push([x + Math.cos(a) * lane.radius, z + Math.sin(a) * lane.radius, t]);
      }
    }
    const center = [(x0 + x1) * 0.5, (z0 + z1) * 0.5, (t0 + t1) * 0.5];
    for (let i = 0; i < ring.length; i += 1) {
      const a = ring[i], b = ring[(i + 1) % ring.length];
      append(center, a, b);
      outside.push(a[0], groundY, a[1], b[0], groundY, b[1]);
    }
    track.push(x0, groundY, z0, x1, groundY, z1);
  }
  return { fill, distances, outside, track };
}

export function comparisonView(view, aspect) {
  if (!validPoint(view?.eye) || !validPoint(view?.target)) return null;
  // Keep the same angle, aiming point and lens. Portrait viewport dolly is
  // aspect-only; it cannot change across variants, cast phase or mouse input.
  const target = [...view.target];
  const scale = Math.max(1, Math.min(2.5, 0.86 / Math.max(0.1, aspect)));
  const eye = view.eye.map((value, i) => target[i] + (value - target[i]) * scale);
  return { eye, target };
}

export function resolveComparisonRequest(request, previous, next) {
  if (!request) return true;
  if (request.type === "skill_ab_exit") return next == null;
  if (request.type === "skill_ab_setup") {
    // Setup itself commits an atomic board restart; even reselecting an
    // already-ready version must await that new board, not a stale tick.
    return next?.variant === request.variant && next.phase === "ready" && request.boardCommitted;
  }
  return next?.phase === "resolved" || (next?.phase === "windup" && previous?.phase !== "windup");
}
