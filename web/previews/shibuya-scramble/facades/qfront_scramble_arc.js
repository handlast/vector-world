import {Float32BufferAttribute} from "three";

export const QFRONT_SOURCE_KEY = "shibuya2025:-16.89:-43.19";
export const QFRONT_ARC_WALL_ID = "QFRONT-W1-SCRAMBLE-ARC";

// Three-segment Scramble-facing frontage polyline from
// data/city-surveys/shibuya-scramble/facade-reference/frontage_annotations.json
// Ordered left-to-right (u = 0 -> 1) when facing QFRONT from the Scramble Crossing.
export const QFRONT_ARC_POLYLINE = Object.freeze([
  Object.freeze([-34.82, -41.75]),
  Object.freeze([-25.24, -32.13]),
  Object.freeze([-14.26, -28.74]),
  Object.freeze([-3.41, -30.27]),
]);

export function buildPolylineSegments(polyline) {
  const segments = [];
  let totalLength = 0;
  for (let i = 0; i < polyline.length - 1; i++) {
    const a = polyline[i], b = polyline[i + 1];
    const dx = b[0] - a[0], dz = b[1] - a[1];
    const span = Math.hypot(dx, dz);
    if (span < 1e-6) continue;
    // Viewer looks along -normal; viewer's left->right tangent is (nz, -nx),
    // so outward normal is (-tz, tx) in (+X east, +Z south).
    const tx = dx / span, tz = dz / span;
    const nx = -tz, nz = tx;
    segments.push({a, b, tx, tz, nx, nz, span, offset: totalLength});
    totalLength += span;
  }
  return {segments, totalLength};
}

const QFRONT_ARC_METRICS = buildPolylineSegments(QFRONT_ARC_POLYLINE);
const QS_EYE_WIDTH_M = 13.1;
const QS_EYE_CENTER_U = 0.58;
const QS_EYE_HALF_U = (QS_EYE_WIDTH_M / QFRONT_ARC_METRICS.totalLength) * 0.5;

// Single bounded Q'S EYE main screen on QFRONT-W1-SCRAMBLE-ARC.
// Width (~13.1m) and height (~7.4m) follow public OOH specs; installation
// bottom/top elevation remains approximate ("近似") pending field measurement.
export const QFRONT_QS_EYE_SPEC = Object.freeze({
  id: "QF-W1-SGN-01",
  wallId: QFRONT_ARC_WALL_ID,
  sourceKey: QFRONT_SOURCE_KEY,
  widthM: QS_EYE_WIDTH_M,
  heightM: 7.4,
  arcTotalLengthM: Number(QFRONT_ARC_METRICS.totalLength.toFixed(2)),
  uRange: Object.freeze([
    Number((QS_EYE_CENTER_U - QS_EYE_HALF_U).toFixed(4)),
    Number((QS_EYE_CENTER_U + QS_EYE_HALF_U).toFixed(4)),
  ]),
  yRange: Object.freeze([14.2, 21.6]),
  bezelWidthM: 0.34,
  horizontalConfidence: "近似",
  elevationConfidence: "近似",
  screenMaterialId: 64, // qfront_led_screen in engine/shibuya_materials_128.py
  frameMaterialId: 24,  // structural_steel in engine/shibuya_materials_128.py
});

export function attachEmptyFrontageArcU(geometry) {
  const count = geometry.getAttribute("position").count;
  const arcU = new Float32Array(count * 2);
  for (let i = 0; i < count; i++) {
    arcU[i * 2] = -1;
    arcU[i * 2 + 1] = 0;
  }
  geometry.setAttribute("facadeArcU", new Float32BufferAttribute(arcU, 2));
  return geometry;
}

// Attaches continuous normalized polyline distance u in [0, 1] and an active
// flag strictly to wall triangles belonging to QFRONT-W1-SCRAMBLE-ARC.
// Building shell vertices and normals are never modified.
export function attachQfrontScrambleArcU(geometry, polyline = QFRONT_ARC_POLYLINE) {
  const position = geometry.getAttribute("position");
  const normal = geometry.getAttribute("normal");
  const {segments, totalLength} = buildPolylineSegments(polyline);
  const arcU = new Float32Array(position.count * 2);
  for (let i = 0; i < position.count; i++) {
    arcU[i * 2] = -1;
    arcU[i * 2 + 1] = 0;
  }

  for (let i = 0; i < position.count; i += 3) {
    if (Math.abs(normal.getY(i)) > 0.5) continue;
    const nx = normal.getX(i), nz = normal.getZ(i);
    const mx = (position.getX(i) + position.getX(i + 1) + position.getX(i + 2)) / 3;
    const mz = (position.getZ(i) + position.getZ(i + 1) + position.getZ(i + 2)) / 3;

    let matched = null;
    let bestDistSq = Infinity;
    for (const seg of segments) {
      // Strictly reject side walls and back walls by outward normal check.
      const normalDot = nx * seg.nx + nz * seg.nz;
      if (normalDot < 0.85) continue;
      const along = (mx - seg.a[0]) * seg.tx + (mz - seg.a[1]) * seg.tz;
      if (along < -0.25 || along > seg.span + 0.25) continue;
      const clamped = Math.min(seg.span, Math.max(0, along));
      const dx = mx - (seg.a[0] + clamped * seg.tx);
      const dz = mz - (seg.a[1] + clamped * seg.tz);
      const dSq = dx * dx + dz * dz;
      if (dSq < bestDistSq) {
        bestDistSq = dSq;
        matched = seg;
      }
    }
    if (!matched || bestDistSq > 0.04) continue;

    for (let j = i; j < i + 3; j++) {
      const vx = position.getX(j), vz = position.getZ(j);
      const along = Math.min(matched.span, Math.max(0, (vx - matched.a[0]) * matched.tx + (vz - matched.a[1]) * matched.tz));
      const u = (matched.offset + along) / totalLength;
      arcU[j * 2] = u;
      arcU[j * 2 + 1] = 1;
    }
  }

  geometry.setAttribute("facadeArcU", new Float32BufferAttribute(arcU, 2));
  return geometry;
}
