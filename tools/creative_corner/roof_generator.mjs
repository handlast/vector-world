// Pillar C (VW-473/474/477-480, Aichholzer et al. 1995 straight-skeleton / wing roof):
// Detects genuine closed wall footprints (rotated rectangles & 6-wall L-shapes)
// from real ManualPartTransactionPort records, computes 2D ridge/eave geometry,
// compiles real bakeSector convex vector prisms (gable, shed, flat, L cross-gable),
// and supports single-ledger editable pitch/overhang/elevation/style/local sync.
// Explicitly rejects open, self-intersecting, or arbitrary unsupported concave loops
// rather than inventing fixed templates or bounding-box fakes.
import { extractPartFootprint, yawAxesXZ, polygonArea2D } from './connection_advisor.mjs';
import {detectDomeWallLoops,validateDomeRing,domeHeight,domeShellFaces} from './roof_dome.mjs';
import {domeCeramicChildren,timberDomeBed} from './dome_shingles.mjs';
export {detectDomeWallLoops} from './roof_dome.mjs';
import {shingleChildren,darkCraftBedColor} from './roof_shingles.mjs';
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';
import { manualTiltFrame } from './manual_tilt.mjs';
import { defaultSurfaceFinish } from '../../web/tw-buildings/city/material_local.mjs';
import { CITY_ROLE_SEM } from '../../web/tw-buildings/city/palette.mjs';
import { deepFreezeClone, ALLOWED_LODS } from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';

const EPS = 1e-6;
const MIN_PITCH_DEG = 5;
const MAX_PITCH_DEG = 65;
const MAX_OVERHANG_M = 3.0;
const MIN_THICKNESS_M = 0.04;
const MAX_THICKNESS_M = 1.5;
const ALLOWED_ROOF_STYLES = new Set(['gable', 'shed', 'flat', 'dome']);
const ALLOWED_RIDGE_AXES = new Set(['z', 'x']);

const finite = v => typeof v === 'number' && Number.isFinite(v);
const dot2 = (a, b) => a[0] * b[0] + a[1] * b[1];
const cross2 = (a, b) => a[0] * b[1] - a[1] * b[0];
const sub2 = (a, b) => [a[0] - b[0], a[1] - b[1]];
const add2 = (a, b) => [a[0] + b[0], a[1] + b[1]];
const mul2 = (a, s) => [a[0] * s, a[1] * s];
const len2 = a => Math.hypot(a[0], a[1]);

function toLocalXZ(p, center, axes) {
  const d = sub2(p, center);
  return [dot2(d, axes[0]), dot2(d, axes[1])];
}
function toWorldXZ(lp, center, axes) {
  return [
    center[0] + axes[0][0] * lp[0] + axes[1][0] * lp[1],
    center[1] + axes[0][1] * lp[0] + axes[1][1] * lp[1],
  ];
}

function segmentsProperlyIntersect(a1, a2, b1, b2) {
  const d1 = sub2(a2, a1), d2 = sub2(b2, b1);
  const denom = cross2(d1, d2);
  if (Math.abs(denom) <= 1e-10) return false;
  const qp = sub2(b1, a1);
  const t = cross2(qp, d2) / denom;
  const u = cross2(qp, d1) / denom;
  return t > 1e-4 && t < 1 - 1e-4 && u > 1e-4 && u < 1 - 1e-4;
}

function isSimplePolygon(verts) {
  const n = verts.length;
  if (n < 3) return false;
  for (let i = 0; i < n; i++) {
    const a1 = verts[i], a2 = verts[(i + 1) % n];
    if (len2(sub2(a2, a1)) <= 0.05) return false;
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue;
      if (segmentsProperlyIntersect(a1, a2, verts[j], verts[(j + 1) % n])) return false;
    }
  }
  return polygonArea2D(verts) > 0.15;
}

function signedArea2D(verts) {
  let s = 0;
  for (let i = 0; i < verts.length; i++) {
    const a = verts[i], b = verts[(i + 1) % verts.length];
    s += a[0] * b[1] - b[0] * a[1];
  }
  return s * 0.5;
}

function lineIntersect2D(p1, d1, p2, d2) {
  const denom = cross2(d1, d2);
  if (Math.abs(denom) <= 1e-8) return null;
  const t = cross2(sub2(p2, p1), d2) / denom;
  return add2(p1, mul2(d1, t));
}

function isWallCandidate(fp) {
  if (!fp || fp.isRoof) return false;
  if (Math.abs(fp.tiltRad) > 0.05) return false;
  const longLen = fp.half[fp.longAxisIdx] * 2;
  const shortLen = fp.half[fp.shortAxisIdx] * 2;
  // Vertical wall-like prism: height >= 0.4m and elongated horizontally
  return fp.height >= 0.4 && longLen >= 0.3 && shortLen > 0.01 && longLen / shortLen >= 1.25;
}

function wallsTouchAtCorner(a, b) {
  const axisA = a.axes[a.longAxisIdx];
  const axisB = b.axes[b.longAxisIdx];
  const sinAng = Math.abs(cross2(axisA, axisB));
  if (sinAng < 0.25) return null; // parallel walls don't form a corner vertex
  const inter = lineIntersect2D(a.center, axisA, b.center, axisB);
  if (!inter) return null;
  const thickA = a.half[a.shortAxisIdx] * 2;
  const thickB = b.half[b.shortAxisIdx] * 2;
  const halfLenA = a.half[a.longAxisIdx];
  const halfLenB = b.half[b.longAxisIdx];
  const tA = Math.abs(dot2(sub2(inter, a.center), axisA));
  const tB = Math.abs(dot2(sub2(inter, b.center), axisB));
  const tolA = thickB * 0.9 + 0.16;
  const tolB = thickA * 0.9 + 0.16;
  if (Math.abs(tA - halfLenA) <= tolA && Math.abs(tB - halfLenB) <= tolB) {
    return inter;
  }
  return null;
}

/**
 * Analyze a given ordered set of wall footprints forming a simple polygon cycle
 * and classify into: rectangle (4 walls), orthogonal L-shape (6 walls), or explicit
 * diagnostic error / compiler WAIT boundary.
 */
function analyzeCycle(cycleFps) {
  const n = cycleFps.length;
  if (n < 4) return { valid: false, code: 'OPEN_WALL_LOOP' };

  // Check wall top elevation consistency
  const topYs = cycleFps.map(f => f.topY);
  const minTop = Math.min(...topYs), maxTop = Math.max(...topYs);
  if (maxTop - minTop > 0.85) {
    return { valid: false, code: 'WALL_TOP_ELEVATION_MISMATCH', detail: `deltaTopY=${(maxTop - minTop).toFixed(3)}` };
  }
  const eaveY = maxTop;

  // Compute centerline intersection corners around the cycle
  const centerVerts = [];
  for (let i = 0; i < n; i++) {
    const a = cycleFps[i], b = cycleFps[(i + 1) % n];
    const v = wallsTouchAtCorner(a, b);
    if (!v) return { valid: false, code: 'OPEN_WALL_LOOP' };
    centerVerts.push(v);
  }
  if (!isSimplePolygon(centerVerts)) {
    return { valid: false, code: 'SELF_INTERSECTING_LOOP' };
  }

  // Normalize to CCW winding
  let verts = centerVerts.map(v => [...v]);
  let fps = [...cycleFps];
  if (signedArea2D(verts) < 0) {
    verts.reverse();
    fps.reverse();
  }

  // Check orthogonality of consecutive edges
  const edgeDirs = [];
  for (let i = 0; i < n; i++) {
    const e = sub2(verts[(i + 1) % n], verts[i]);
    const l = len2(e);
    if (l <= 0.1) return { valid: false, code: 'DEGENERATE_WALL_EDGE' };
    edgeDirs.push(mul2(e, 1 / l));
  }
  const turns = [];
  let allOrtho = true;
  for (let i = 0; i < n; i++) {
    const dPrev = edgeDirs[(i + n - 1) % n];
    const dCurr = edgeDirs[i];
    const dp = dot2(dPrev, dCurr);
    const cr = cross2(dPrev, dCurr);
    if (Math.abs(dp) > 0.06) allOrtho = false; // > ~3.4 deg off right angle
    turns.push(cr > 0 ? 1 : -1);
  }

  if (!allOrtho) {
    return {
      valid: false,
      code: 'NON_ORTHOGONAL_OR_CONCAVE_WAIT_INPUT',
      detail: 'Arbitrary non-orthogonal polygon roof requires general 3D straight-skeleton wedge compiler',
    };
  }

  // Establish local frame from edge 0->1
  const uAxis = edgeDirs[0];
  const vAxis = [-uAxis[1], uAxis[0]]; // +90 deg CCW in XZ
  // Match bake.mjs yaw convention: axes(yaw) = [[cos y, -sin y], [sin y, cos y]]
  const yaw = Math.atan2(-uAxis[1], uAxis[0]);
  const axes = yawAxesXZ(yaw);
  const originRef = verts[0];

  // Compute outer wall envelope by projecting all wall corners into the loop's natural frame
  const localVerts = verts.map(p => toLocalXZ(p, originRef, axes));

  // Case 1: 4-wall rectangle (all 4 turns convex)
  if (n === 4 && turns.every(t => t > 0)) {
    let minU = Infinity, maxU = -Infinity, minV = Infinity, maxV = -Infinity;
    for (const fp of fps) {
      for (const c of fp.corners) {
        const [lu, lv] = toLocalXZ(c, originRef, axes);
        if (lu < minU) minU = lu;
        if (lu > maxU) maxU = lu;
        if (lv < minV) minV = lv;
        if (lv > maxV) maxV = lv;
      }
    }
    const spanX = maxU - minU;
    const spanZ = maxV - minV;
    const center = toWorldXZ([(minU + maxU) * 0.5, (minV + maxV) * 0.5], originRef, axes);
    const ridgeAxis = spanZ >= spanX ? 'z' : 'x';
    const eavePoly = [
      toWorldXZ([minU, minV], originRef, axes),
      toWorldXZ([maxU, minV], originRef, axes),
      toWorldXZ([maxU, maxV], originRef, axes),
      toWorldXZ([minU, maxV], originRef, axes),
    ];
    const ridgeSeg = ridgeAxis === 'z'
      ? [toWorldXZ([(minU + maxU) * 0.5, minV], originRef, axes), toWorldXZ([(minU + maxU) * 0.5, maxV], originRef, axes)]
      : [toWorldXZ([minU, (minV + maxV) * 0.5], originRef, axes), toWorldXZ([maxU, (minV + maxV) * 0.5], originRef, axes)];

    return Object.freeze({
      valid: true,
      footprintKind: 'rectangle',
      compilerBoundary: 'EXACT_PRISM_SUPPORTED',
      wallIds: Object.freeze(fps.map(f => f.id)),
      wallVersions: Object.freeze(Object.fromEntries(fps.map(f => [f.id, f.version]))),
      center: Object.freeze(center),
      yaw,
      spanX,
      spanZ,
      eaveY,
      defaultRidgeAxis: ridgeAxis,
      areaM2: spanX * spanZ,
      eavePolygon: Object.freeze(eavePoly.map(p => Object.freeze(p))),
      ridgeSegments: Object.freeze([Object.freeze(ridgeSeg.map(p => Object.freeze(p)))]),
      wingFootprints: Object.freeze([
        Object.freeze({ center: Object.freeze(center), yaw, spanX, spanZ, ridgeAxis }),
      ]),
    });
  }

  // Case 2: 6-wall orthogonal L-shape (5 convex + 1 reflex turn!)
  const reflexIdx = turns.reduce((acc, t, idx) => (t < 0 ? [...acc, idx] : acc), []);
  if (n === 6 && reflexIdx.length === 1) {
    const rIdx = reflexIdx[0];
    // Extract outer wall thickness expansion on each axis
    const avgThick = fps.reduce((s, f) => s + f.half[f.shortAxisIdx] * 2, 0) / fps.length;
    const halfT = avgThick * 0.5;
    const xs = [...new Set(localVerts.map(p => Math.round(p[0] * 1000) / 1000))].sort((a, b) => a - b);
    const zs = [...new Set(localVerts.map(p => Math.round(p[1] * 1000) / 1000))].sort((a, b) => a - b);
    if (xs.length !== 3 || zs.length !== 3) {
      return { valid: false, code: 'CONCAVE_OR_COMPLEX_POLYGON_WAIT_INPUT', detail: 'Non-L 6-gon' };
    }
    const rx = Math.round(localVerts[rIdx][0] * 1000) / 1000;
    const rz = Math.round(localVerts[rIdx][1] * 1000) / 1000;
    // Identify which of the 4 grid quadrants is the missing notch
    const qBoxes = [
      { u0: xs[0], u1: xs[1], v0: zs[0], v1: zs[1] },
      { u0: xs[1], u1: xs[2], v0: zs[0], v1: zs[1] },
      { u0: xs[0], u1: xs[1], v0: zs[1], v1: zs[2] },
      { u0: xs[1], u1: xs[2], v0: zs[1], v1: zs[2] },
    ];
    // Test each quadrant centroid against the L polygon using ray casting
    const pointInPoly = (pt, poly) => {
      let inside = false;
      for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
        const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
        if (((yi > pt[1]) !== (yj > pt[1])) && (pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi)) {
          inside = !inside;
        }
      }
      return inside;
    };
    const filled = qBoxes.map(q => pointInPoly([(q.u0 + q.u1) * 0.5, (q.v0 + q.v1) * 0.5], localVerts));
    if (filled.filter(Boolean).length !== 3) {
      return { valid: false, code: 'CONCAVE_OR_COMPLEX_POLYGON_WAIT_INPUT' };
    }
    // Split L into two real wings: Primary Wing (full span along X) + Secondary Wing (perpendicular leg along Z)
    const bottomFull = filled[0] && filled[1];
    const mainU0 = xs[0] - halfT, mainU1 = xs[2] + halfT;
    const mainV0 = (bottomFull ? zs[0] : zs[1]) - halfT;
    const mainV1 = (bottomFull ? zs[1] : zs[2]) + halfT;

    const leftLeg = bottomFull ? filled[2] : filled[0];
    const secU0 = (leftLeg ? xs[0] : xs[1]) - halfT;
    const secU1 = (leftLeg ? xs[1] : xs[2]) + halfT;
    // Secondary wing extends into main wing's ridge center so cross-gable ridges join cleanly!
    const mainCenterV = (mainV0 + mainV1) * 0.5;
    const secV0 = bottomFull ? mainCenterV : zs[0] - halfT;
    const secV1 = bottomFull ? zs[2] + halfT : mainCenterV;

    const wing1 = {
      center: Object.freeze(toWorldXZ([(mainU0 + mainU1) * 0.5, (mainV0 + mainV1) * 0.5], originRef, axes)),
      yaw,
      spanX: mainU1 - mainU0,
      spanZ: mainV1 - mainV0,
      ridgeAxis: 'x', // ridge runs along main wing length (X)
    };
    const wing2 = {
      center: Object.freeze(toWorldXZ([(secU0 + secU1) * 0.5, (secV0 + secV1) * 0.5], originRef, axes)),
      yaw,
      spanX: secU1 - secU0,
      spanZ: secV1 - secV0,
      ridgeAxis: 'z', // ridge runs along secondary wing length (Z), meeting wing1's ridge
    };
    const bbU0 = xs[0] - halfT, bbU1 = xs[2] + halfT;
    const bbV0 = zs[0] - halfT, bbV1 = zs[2] + halfT;
    const center = toWorldXZ([(bbU0 + bbU1) * 0.5, (bbV0 + bbV1) * 0.5], originRef, axes);

    const mainRidge = [
      toWorldXZ([mainU0, mainCenterV], originRef, axes),
      toWorldXZ([mainU1, mainCenterV], originRef, axes),
    ];
    const secCenterU = (secU0 + secU1) * 0.5;
    const secRidge = [
      toWorldXZ([secCenterU, secV0], originRef, axes),
      toWorldXZ([secCenterU, secV1], originRef, axes),
    ];

    return Object.freeze({
      valid: true,
      footprintKind: 'l_shape',
      compilerBoundary: 'CROSS_GABLE_PRISM_ONLY_DIAGONAL_VALLEY_MITER_WAIT',
      wallIds: Object.freeze(fps.map(f => f.id)),
      wallVersions: Object.freeze(Object.fromEntries(fps.map(f => [f.id, f.version]))),
      center: Object.freeze(center),
      yaw,
      spanX: bbU1 - bbU0,
      spanZ: bbV1 - bbV0,
      eaveY,
      defaultRidgeAxis: 'x',
      areaM2: polygonArea2D(verts),
      reflexCorner: Object.freeze(toWorldXZ([rx, rz], originRef, axes)),
      eavePolygon: Object.freeze(verts.map(p => Object.freeze(p))),
      ridgeSegments: Object.freeze([
        Object.freeze(mainRidge.map(p => Object.freeze(p))),
        Object.freeze(secRidge.map(p => Object.freeze(p))),
      ]),
      wingFootprints: Object.freeze([Object.freeze(wing1), Object.freeze(wing2)]),
    });
  }

  return {
    valid: false,
    code: 'CONCAVE_OR_COMPLEX_POLYGON_WAIT_INPUT',
    detail: `Unsupported orthogonal ${n}-gon with ${reflexIdx.length} reflex corners`,
  };
}

/**
 * C1: Detect closed wall loops directly from current authoritative board records.
 * Supports arbitrary rotated rectangles (4 walls) and orthogonal L-shapes (6 walls).
 * Never falls back to hardcoded house templates.
 */
export function detectClosedWallLoops(records, { revision, expectedRevision, wallIds = null } = {}) {
  if (expectedRevision !== undefined && revision !== expectedRevision) {
    throw new Error('ROOF_STALE_REVISION');
  }
  if (!Array.isArray(records)) throw new Error('ROOF_INVALID_RECORDS');

  const allFps = [];
  for (const rec of records) {
    if(['rawLog','stair'].includes(rec?.part?.meta?.construction))continue;
    const fp = extractPartFootprint(rec);
    if (!fp) continue;
    if (wallIds && !wallIds.includes(fp.id)) continue;
    if (isWallCandidate(fp)) allFps.push(fp);
  }
  if (allFps.length < 4) return Object.freeze([]);

  // Build adjacency graph between walls whose corners meet
  const adj = new Map(allFps.map(f => [f.id, []]));
  const byId = new Map(allFps.map(f => [f.id, f]));
  for (let i = 0; i < allFps.length; i++) {
    for (let j = i + 1; j < allFps.length; j++) {
      const a = allFps[i], b = allFps[j];
      if (Math.abs(a.topY - b.topY) > 0.85) continue;
      if (wallsTouchAtCorner(a, b)) {
        adj.get(a.id).push(b.id);
        adj.get(b.id).push(a.id);
      }
    }
  }

  // Find simple cycles of length 4 or 6 (deduplicated by sorted wall ID set)
  const seenSets = new Set();
  const loops = [];
  const ids = allFps.map(f => f.id).sort();

  function dfs(startId, currId, path, visited) {
    if (path.length > 6) return;
    for (const nextId of adj.get(currId)) {
      if (nextId === startId && (path.length === 4 || path.length === 6)) {
        const key = [...path].sort().join('|');
        if (!seenSets.has(key)) {
          seenSets.add(key);
          const analyzed = analyzeCycle(path.map(id => byId.get(id)));
          if (analyzed.valid) loops.push(analyzed);
        }
        continue;
      }
      if (nextId <= startId || visited.has(nextId)) continue;
      visited.add(nextId);
      path.push(nextId);
      dfs(startId, nextId, path, visited);
      path.pop();
      visited.delete(nextId);
    }
  }

  for (const id of ids) {
    const visited = new Set([id]);
    dfs(id, id, [id], visited);
  }

  // Prefer 6-wall L-shape or larger enclosed area deterministically
  loops.sort((a, b) => b.areaM2 - a.areaM2 || a.wallIds.join(',').localeCompare(b.wallIds.join(',')));
  return Object.freeze(loops);
}

/**
 * Diagnose why a specific subset of wallIds can or cannot form a supported closed roof loop.
 */
export function diagnoseWallLoop(records, wallIds) {
  if (!Array.isArray(records) || !Array.isArray(wallIds) || wallIds.length < 3) {
    return Object.freeze({ valid: false, code: 'OPEN_WALL_LOOP' });
  }
  const fps = wallIds.map(id => records.find(r => r.id === id)).map(extractPartFootprint);
  if (fps.some(f => !f)) return Object.freeze({ valid: false, code: 'MISSING_OR_INVALID_WALL' });
  if (fps.some(f => !isWallCandidate(f))) return Object.freeze({ valid: false, code: 'NON_WALL_PART_IN_LOOP' });
  if (fps.length < 4) return Object.freeze({ valid: false, code: 'OPEN_WALL_LOOP' });
  return Object.freeze(analyzeCycle(fps));
}

/**
 * Validate declarative roof metadata strictly.
 */
export function validateRoofConfig(roof) {
  if (!roof || typeof roof !== 'object' || Array.isArray(roof)) throw new Error('INVALID_ROOF_CONFIG');
  const allowed=new Set(['style','pitchDeg','overhangM','thicknessM','ridgeAxis','elevationOffsetM','gableInfill','footprintKind','spanX','spanZ','eaveY','wallIds','wingFootprints','autoFollow','compilerBoundary','originAnchor','cladding','domeRing','rafters']);
  if(Object.keys(roof).some(k=>!allowed.has(k)))throw Error('ROOF_UNKNOWN_FIELD');
  for(const k of ['gableInfill','autoFollow'])if(k in roof&&typeof roof[k]!=='boolean')throw Error('ROOF_INVALID_BOOLEAN');
  if('eaveY' in roof&&(!finite(roof.eaveY)||Math.abs(roof.eaveY)>10000))throw Error('ROOF_INVALID_EAVE');
  if('originAnchor' in roof&&(!Array.isArray(roof.originAnchor)||roof.originAnchor.length!==2||!roof.originAnchor.every(x=>finite(x)&&Math.abs(x)<=10000)))throw Error('ROOF_INVALID_ANCHOR');
  if('wallIds' in roof&&(!Array.isArray(roof.wallIds)||roof.wallIds.some(x=>typeof x!=='string'||!x)||new Set(roof.wallIds).size!==roof.wallIds.length))throw Error('ROOF_INVALID_WALL_IDS');
  if(roof.cladding!==undefined&&!['plain','craft'].includes(roof.cladding))throw Error('ROOF_INVALID_CLADDING');
  if(roof.rafters!==undefined&&!['exposed','underlay'].includes(roof.rafters))throw Error('RAFTERS_INVALID_RECIPE');
  const style = roof.style ?? 'gable';
  if (!ALLOWED_ROOF_STYLES.has(style)) throw new Error(`INVALID_ROOF_STYLE:${String(style)}`);
  const pitchDeg = style === 'flat' ? 0 : (roof.pitchDeg ?? 28);
  if (!finite(pitchDeg) || (style !== 'flat' && (pitchDeg < MIN_PITCH_DEG || pitchDeg > MAX_PITCH_DEG))) {
    throw new Error(`INVALID_ROOF_PITCH:${String(pitchDeg)}`);
  }
  const overhangM = roof.overhangM ?? 0.35;
  if (!finite(overhangM) || overhangM < 0 || overhangM > MAX_OVERHANG_M) {
    throw new Error(`INVALID_ROOF_OVERHANG:${String(overhangM)}`);
  }
  const thicknessM = roof.thicknessM ?? 0.16;
  if (!finite(thicknessM) || thicknessM < MIN_THICKNESS_M || thicknessM > MAX_THICKNESS_M) {
    throw new Error(`INVALID_ROOF_THICKNESS:${String(thicknessM)}`);
  }
  const ridgeAxis = roof.ridgeAxis ?? 'z';
  if (!ALLOWED_RIDGE_AXES.has(ridgeAxis)) throw new Error(`INVALID_RIDGE_AXIS:${String(ridgeAxis)}`);
  const elevationOffsetM = roof.elevationOffsetM ?? 0;
  if (!finite(elevationOffsetM) || Math.abs(elevationOffsetM) > 100) {
    throw new Error(`INVALID_ROOF_ELEVATION:${String(elevationOffsetM)}`);
  }
  const spanX = roof.spanX, spanZ = roof.spanZ;
  if (!finite(spanX) || !finite(spanZ) || spanX <= 0.2 || spanZ <= 0.2 || spanX > 200 || spanZ > 200) {
    throw new Error('INVALID_ROOF_SPAN');
  }
  const footprintKind = roof.footprintKind ?? 'rectangle';
  if (!['rectangle','l_shape','circle'].includes(footprintKind)) {
    throw new Error(`UNSUPPORTED_ROOF_FOOTPRINT:${String(footprintKind)}`);
  }
  const boundary=footprintKind==='circle'?'CLOSED_DOME_SHELL_SUPPORTED':footprintKind==='rectangle'?'EXACT_PRISM_SUPPORTED':'CROSS_GABLE_PRISM_ONLY_DIAGONAL_VALLEY_MITER_WAIT';
  if(roof.compilerBoundary!==undefined&&roof.compilerBoundary!==boundary)throw Error('ROOF_INVALID_BOUNDARY');
  if((style==='dome')!==(footprintKind==='circle'))throw Error('DOME_REQUIRES_CIRCULAR_WALL');
  let domeRing;
  if(style==='dome'){
    if(roof.wingFootprints!=null)throw Error('INVALID_DOME_WINGS');
    domeRing=validateDomeRing(roof.domeRing,spanX,spanZ,roof.wallIds?.length??0);
  }else if(roof.domeRing!==undefined)throw Error('UNEXPECTED_DOME_RING');
  if(roof.wingFootprints!=null){
    if(!Array.isArray(roof.wingFootprints)||roof.wingFootprints.length!==(footprintKind==='rectangle'?1:2))throw Error('ROOF_INVALID_WINGS');
    for(const w of roof.wingFootprints){
      if(!w||Object.keys(w).some(k=>!['center','yaw','spanX','spanZ','ridgeAxis'].includes(k))||!Array.isArray(w.center)||w.center.length!==2||!w.center.every(x=>finite(x)&&Math.abs(x)<=10000)||!finite(w.yaw)||![w.spanX,w.spanZ].every(x=>finite(x)&&x>.2&&x<=200)||!ALLOWED_RIDGE_AXES.has(w.ridgeAxis))throw Error('ROOF_INVALID_WING');
    }
  }
  return deepFreezeClone({
    ...(roof.cladding!==undefined?{cladding:roof.cladding}:{}),
    ...(roof.rafters!==undefined?{rafters:roof.rafters}:{}),
    ...(domeRing?{domeRing}:{}),
    style,
    pitchDeg,
    overhangM,
    thicknessM,
    ridgeAxis,
    elevationOffsetM,
    gableInfill: roof.gableInfill !== false,
    footprintKind,
    spanX,
    spanZ,
    eaveY: finite(roof.eaveY) ? roof.eaveY : 0,
    wallIds: Array.isArray(roof.wallIds) ? [...roof.wallIds] : [],
    wingFootprints: Array.isArray(roof.wingFootprints) ? roof.wingFootprints : null,
    autoFollow: roof.autoFollow !== false,
    compilerBoundary: roof.compilerBoundary ?? boundary,
  });
}

function validateRoofPrismPart(part) {
  if (!part || typeof part !== 'object') throw new Error('INVALID_ROOF_PRISM');
  if (!Object.prototype.hasOwnProperty.call(CITY_ROLE_SEM, part.role)) throw new Error(`UNKNOWN_ROLE:${part.role}`);
  if (!ALLOWED_LODS.has(part.lod)) throw new Error(`UNKNOWN_LOD:${part.lod}`);
  if (!Array.isArray(part.poly) || part.poly.length < 3 || part.poly.length > 4) throw new Error('INVALID_ROOF_POLY');
  if (!Array.isArray(part.z) || part.z.length !== 2 || !(part.z[1] > part.z[0])) throw new Error('INVALID_ROOF_Z');
  // Verify CCW positive area
  let area2 = 0;
  for (let i = 0; i < part.poly.length; i++) {
    const a = part.poly[i], b = part.poly[(i + 1) % part.poly.length];
    if (!finite(a[0]) || !finite(a[1])) throw new Error('NON_FINITE_ROOF_VERTEX');
    area2 += a[0] * b[1] - b[0] * a[1];
  }
  if (!(area2 > 1e-6)) throw new Error('DEGENERATE_OR_CW_ROOF_POLY');

  // Verify actual bakeSector produces finite non-degenerate Float32 triangles
  const baked = bakeSector([part], { owner: 'creative_roof_validate' });
  try {
    const pos = baked.geometry.getAttribute('position');
    const idx = baked.geometry.getIndex();
    if (!pos || !idx || idx.count < 24) throw new Error('DEGENERATE_ROOF_MESH');
    const arr = pos.array;
    for (let i = 0; i < arr.length; i++) {
      if (!Number.isFinite(arr[i])) throw new Error('NON_FINITE_ROOF_BUFFER');
    }
    const iarr = idx.array;
    let nonZero = 0;
    for (let t = 0; t < iarr.length; t += 3) {
      const i0 = iarr[t] * 3, i1 = iarr[t + 1] * 3, i2 = iarr[t + 2] * 3;
      const ux = arr[i1] - arr[i0], uy = arr[i1 + 1] - arr[i0 + 1], uz = arr[i1 + 2] - arr[i0 + 2];
      const vx = arr[i2] - arr[i0], vy = arr[i2 + 1] - arr[i0 + 1], vz = arr[i2 + 2] - arr[i0 + 2];
      if (Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx) > 0) nonZero++;
    }
    const minTris = part.poly.length === 3 ? 8 : 12;
    if (nonZero < minTris) throw new Error(`ROOF_DEGENERATE_TRIS:${nonZero}/${minTris}`);
    return deepFreezeClone(part);
  } finally {
    baked.geometry.dispose();
  }
}

/** Match the FOUR linked, upright rectangular timber wall sources in the
 * actual local roof frame. Never infer a host from a nearest bounding box.
 * Support coverage is exact to numerical tolerance, not proximity. This
 * deliberately declines mixed, stale, tilted, raised or floating roofs.
 */
export function planShedTimberClosure(parent, contextParts = []) {
  const r = parent?.meta?.roof;
  const wait = reason => ({ok:false, reason, pieces:[]});
  if (r?.style !== 'shed' || !r.gableInfill) return wait('NOT_REQUESTED');
  if (r.footprintKind !== 'rectangle' || r.wallIds?.length !== 4 ||
      new Set(r.wallIds).size !== 4) return wait('RECTANGULAR_HOSTS_REQUIRED');
  if (Math.abs(r.elevationOffsetM) > EPS) return wait('RAISED_ROOF_WAIT');
  const cfg = validateRoofConfig(r), rotate90 = cfg.ridgeAxis === 'x';
  const yaw = parent.yaw + (rotate90 ? Math.PI / 2 : 0), axes = yawAxesXZ(yaw);
  const hw = (rotate90 ? cfg.spanZ : cfg.spanX) / 2;
  const hl = (rotate90 ? cfg.spanX : cfg.spanZ) / 2;
  const y0 = parent.meta.baseY, tolerance = 2e-5;
  const m = Math.tan(cfg.pitchDeg * Math.PI / 180);
  const byId = new Map(contextParts.map(p => [p.id,p]));
  const walls = r.wallIds.map(id => byId.get(id));
  if (!walls.every(Boolean)) return wait('MISSING_LINKED_WALL');
  if (!walls.every(w => w.role === 'wood' && w.meta?.construction === 'logWall'))
    return wait('MIXED_OR_NON_TIMBER_HOST_WAIT');
  const slots = {};
  for (const w of walls) {
    let f;
    try { f = manualTiltFrame(w); }
    catch { return wait('INVALID_HOST_GEOMETRY'); }
    if (Math.abs(f.angleRad) > 1e-6 || Math.abs(f.topY - y0) > tolerance)
      return wait('HOST_TOP_OR_TILT_MISMATCH');
    if (w.meta.openings?.some(o=>o.v1>=f.dimensions.height-tolerance))
      return wait('HOST_TOP_OPENING_WAIT');
    // A real rectangle must align with either roof local axis; projected
    // AABB on nearly aligned but skew walls is not the true support.
    const axisX = [f.axis.x[0],f.axis.x[2]];
    const alongX = Math.abs(dot2(axisX,axes[0])), alongZ = Math.abs(dot2(axisX,axes[1]));
    if (Math.min(alongX,alongZ) > 1e-6 || Math.max(alongX,alongZ) < 1-1e-10)
      return wait('SKEW_HOST_WAIT');
    const points = f.corners.map(c => toLocalXZ([c[0],c[2]],parent.origin,axes));
    const x0 = Math.min(...points.map(p=>p[0])),x1 = Math.max(...points.map(p=>p[0]));
    const z0 = Math.min(...points.map(p=>p[1])),z1 = Math.max(...points.map(p=>p[1]));
    if (x0 < -hw-tolerance || x1 > hw+tolerance || z0 < -hl-tolerance || z1 > hl+tolerance)
      return wait('HOST_OUTSIDE_ROOF_ENVELOPE');
    const q = {wallId:w.id,color:w.color,x0,x1,z0,z1};
    const key = alongZ > alongX ? (x0+x1<0?'low':'high') : (z0+z1<0?'back':'front');
    if (slots[key]) return wait('AMBIGUOUS_LINKED_HOST');
    slots[key] = q;
  }
  const {low,high,back,front}=slots;
  if (!low || !high || !back || !front || high.x0 <= low.x1 + tolerance ||
      front.z0 <= back.z1 + tolerance) return wait('INVALID_CLOSED_HOST_LAYOUT');
  // Check actual support corner contacts and true outer envelope. Either
  // the low/high pair OR the two side walls may be the through-running logs.
  // Partition exactly along that pair's inward faces, allowing both slope
  // axes and inverted direction without inventing a bounding-box fill.
  const horizontal=[low,high],sides=[back,front],all=[...horizontal,...sides];
  const gap=(a0,a1,b0,b1)=>Math.max(a0,b0)-Math.min(a1,b1);
  if (horizontal.some(a=>sides.some(b=>gap(a.x0,a.x1,b.x0,b.x1)>tolerance ||
       gap(a.z0,a.z1,b.z0,b.z1)>tolerance)) ||
      Math.abs(Math.min(...all.map(p=>p.x0))+hw)>tolerance ||
      Math.abs(Math.max(...all.map(p=>p.x1))-hw)>tolerance ||
      Math.abs(Math.min(...all.map(p=>p.z0))+hl)>tolerance ||
      Math.abs(Math.max(...all.map(p=>p.z1))-hl)>tolerance)
    return wait('HOST_CONTACT_OR_ENVELOPE_MISMATCH');
  const highLowThrough=horizontal.every(a=>sides.every(b=>a.z0<=b.z0+tolerance&&a.z1>=b.z1-tolerance))&&
      sides.every(s=>s.x0>=low.x0-tolerance&&s.x1<=high.x1+tolerance);
  const sideThrough=sides.every(a=>horizontal.every(b=>a.x0<=b.x0+tolerance&&a.x1>=b.x1-tolerance))&&
      horizontal.every(h=>h.z0>=back.z0-tolerance&&h.z1<=front.z1+tolerance);
  if (!highLowThrough&&!sideThrough)return wait('STAGGERED_CORNER_SUPPORT_WAIT');
  const pieces = [];
  function add(name,w,x0,x1,z0=w.z0,z1=w.z1) {
    // Numerical equality at the low edge yields a triangle rather than a
    // duplicated vertex. All tops are the exact underside plane of shed_slab.
    x0=Math.max(-hw,x0);x1=Math.min(hw,x1);
    const a=Math.max(0,(x0+hw)*m),b=Math.max(0,(x1+hw)*m);
    if (x1-x0<=EPS || z1-z0<=EPS || b<=EPS)
      throw Error('SHED_INFILL_DEGENERATE_HOST');
    const poly=[[x0,y0],[x1,y0],[x1,y0+b],...(a>EPS?[[x0,y0+a]]:[])];
    pieces.push({name,wallId:w.wallId,color:w.color,poly,z:[z0,z1]});
  }
  if(highLowThrough){
    add('shed_high_end',high,high.x0,high.x1);
    add('shed_side_front',front,Math.max(front.x0,low.x1),Math.min(front.x1,high.x0));
    add('shed_side_back',back,Math.max(back.x0,low.x1),Math.min(back.x1,high.x0));
    add('shed_low_end',low,low.x0,low.x1);
  }else{
    add('shed_high_end',high,high.x0,high.x1,Math.max(high.z0,back.z1),Math.min(high.z1,front.z0));
    add('shed_side_front',front,front.x0,front.x1);
    add('shed_side_back',back,back.x0,back.x1);
    add('shed_low_end',low,low.x0,low.x1,Math.max(low.z0,back.z1),Math.min(low.z1,front.z0));
  }
  return {ok:true,reason:'EXACT_LINKED_TIMBER_HOSTS',pieces,yaw};
}

function buildSingleWingPrisms(parent, wing, cfg, wingPrefix, shedClosure) {
  const rotate90 = wing.ridgeAxis === 'x';
  const yaw = rotate90 ? wing.yaw + Math.PI / 2 : wing.yaw;
  const gableSpan = rotate90 ? wing.spanZ : wing.spanX;
  const ridgeLen = rotate90 ? wing.spanX : wing.spanZ;
  const origin = [...wing.center];
  const ov = cfg.overhangM;
  const t = cfg.thicknessM;
  const y0 = parent.meta.baseY;
  const hw = gableSpan * 0.5;
  const run = hw + ov;
  const hl = ridgeLen * 0.5 + ov;
  const children = [];

  const emit = (suffix, poly, zSpan, role = parent.role, color = parent.color) => {
    const childId = `${parent.id}/roof/${wingPrefix}${suffix}`;
    const minY = Math.min(...poly.map(p => p[1]));
    const maxY = Math.max(...poly.map(p => p[1]));
    const minX = Math.min(...poly.map(p => p[0]));
    const maxX = Math.max(...poly.map(p => p[0]));
    const part = validateRoofPrismPart({
      id: childId,
      role,
      color,
      lod: parent.lod,
      seedVal: parent.seedVal,
      origin,
      yaw,
      poly,
      z: zSpan,
      meta: {
        ...parent.meta,
        widthM: maxX - minX,
        height: maxY - minY,
        depthM: zSpan[1] - zSpan[0],
        baseY: minY,
        yawRad: yaw,
        origin,
      },
    });
    children.push({ sourceId: parent.id, childId, roofPart: `${wingPrefix}${suffix}`, part });
  };

  if (cfg.style === 'flat') {
    emit('flat_slab', [[-run, y0], [run, y0], [run, y0 + t], [-run, y0 + t]], [-hl, hl]);
    return children;
  }

  const theta = cfg.pitchDeg * Math.PI / 180;
  const tanT = Math.tan(theta);
  const tv = t / Math.cos(theta); // exact vertical thickness so perpendicular slab thickness == t

  if (cfg.style === 'shed') {
    const yLow = y0 - ov * tanT;
    const yHigh = y0 + (gableSpan + ov) * tanT;
    emit('shed_slab', [
      [-run, yLow],
      [run, yHigh],
      [run, yHigh + tv],
      [-run, yLow + tv],
    ], [-hl, hl]);
    if (shedClosure?.ok && !wingPrefix) {
      for (const p of shedClosure.pieces) {
        emit(p.name,p.poly,p.z,'wood',p.color);
        const c=children.at(-1);
        const vertices=c.part.poly, xs=vertices.map(q=>q[0]), ys=vertices.map(q=>q[1]);
        const x0=Math.min(...xs),x1=Math.max(...xs),a=Math.min(...ys),b=Math.max(...ys);
        c.shedHostId=p.wallId;
        c.timberShedInfill=true;
        c.part={...c.part,meta:{...c.part.meta,isSubpart:true,sourceId:parent.id,materialChildId:c.childId,
          grainAxis:'y',surfaceFinish:defaultSurfaceFinish('wood'),
          uvFrameSource:{poly:[[x0,a],[x1,a],[x1,b],[x0,b]],origin:c.part.origin,yaw:c.part.yaw,z:c.part.z,meta:{widthM:x1-x0}}}};
      }
    }
    return children;
  }

  // Gable (dual-slope): flush ridge at x=0 (zero V-gap, zero overlap) + optional real triangular gable ends
  const yEave = y0 - ov * tanT;
  const yRidge = y0 + hw * tanT;
  emit('slope_left', [
    [-run, yEave],
    [0, yRidge],
    [0, yRidge + tv],
    [-run, yEave + tv],
  ], [-hl, hl]);
  emit('slope_right', [
    [0, yRidge],
    [run, yEave],
    [run, yEave + tv],
    [0, yRidge + tv],
  ], [-hl, hl]);

  if (cfg.gableInfill && hw * tanT > 0.05) {
    const gThick = Math.min(0.16, ridgeLen * 0.25);
    const triPoly = [[-hw, y0], [hw, y0], [0, yRidge]];
    // Slightly darker/neutral wall-matched gable infill using parent material so it reads cleanly
    emit('gable_front', triPoly, [ridgeLen * 0.5 - gThick, ridgeLen * 0.5]);
    emit('gable_back', triPoly, [-ridgeLen * 0.5, -ridgeLen * 0.5 + gThick]);
  }
  return children;
}

/**
 * C2: Compile a canonical roof parent record into real bakeSector vector prisms.
 */
export function deriveRoofParts(parentPart, { maxChildren = 256, contextParts = [], shedClosure = planShedTimberClosure(parentPart,contextParts) } = {}) {
  const cfg = validateRoofConfig(parentPart.meta?.roof);
  if(cfg.style==='dome'){
    if(parentPart.role==='glass')throw Error('DOME_GLASS_UNSUPPORTED');
    if(maxChildren<1)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
    const childId=parentPart.id+'/roof/dome_shell';
    // Private derived geometry only. Authored state remains the canonical
    // parent + compact ring; no custom mesh data in saves or second ledger.
    const part={...parentPart,id:childId,domeShellFaces:domeShellFaces(cfg,parentPart.meta.baseY),meta:{...parentPart.meta,isSubpart:true,sourceId:parentPart.id,materialChildId:childId}};
    const craft=cfg.cladding==='craft'&&parentPart.role==='tile'?domeCeramicChildren(parentPart,cfg,maxChildren-1):{children:[]};
    return [{sourceId:parentPart.id,childId,roofPart:'dome_shell',part:craft.children.length?timberDomeBed(part):part},...craft.children];
  }
  const wings = cfg.wingFootprints && cfg.wingFootprints.length > 0
    ? cfg.wingFootprints
    : [{ center: parentPart.origin, yaw: parentPart.yaw, spanX: cfg.spanX, spanZ: cfg.spanZ, ridgeAxis: cfg.ridgeAxis }];

  const out = [];
  for (let i = 0; i < wings.length; i++) {
    const w = wings[i];
    // For single rectangular roofs, honour the canonical parent's live origin, yaw, and meta dimensions
    // so moving/rotating/resizing the roof directly moves the compiled prisms identically!
    const effectiveWing = wings.length === 1
      ? {
          center: parentPart.origin,
          yaw: parentPart.yaw,
          spanX: cfg.spanX,
          spanZ: cfg.spanZ,
          ridgeAxis: cfg.ridgeAxis,
        }
      : {
          ...w,
          // Apply any delta if the L-roof parent was moved from its original center
          center: [
            w.center[0] + (parentPart.origin[0] - (parentPart.meta.roof.originAnchor?.[0] ?? parentPart.origin[0])),
            w.center[1] + (parentPart.origin[1] - (parentPart.meta.roof.originAnchor?.[1] ?? parentPart.origin[1])),
          ],
        };
    const prefix = wings.length === 1 ? '' : `wing${i}_`;
    out.push(...buildSingleWingPrisms(parentPart, effectiveWing, cfg, prefix, shedClosure));
  }
  if (out.length > maxChildren) throw new Error('CREATIVE_PARENT_CHILD_BUDGET');
  if(cfg.cladding==='craft'&&cfg.footprintKind==='rectangle'&&['tile','wood'].includes(parentPart.role)&&cfg.style!=='flat'){
    const craft=shingleChildren(parentPart,out,maxChildren);
    if(craft.children.length){
      // Preserve exact structural prisms; their visible substrate has no
      // competing procedural brick seams beneath the actual individual tiles.
      for(const c of out)if(['slope_left','slope_right','shed_slab'].includes(c.roofPart))c.part={...c.part,color:darkCraftBedColor(c.part.color),meta:{...c.part.meta,isSubpart:true,sourceId:parentPart.id,materialChildId:c.childId}};
      out.push(...craft.children);
    }
  }
  return out;
}

/**
 * Build a canonical ManualPartTransactionPort creation spec for a roof derived from a real closed wall loop.
 */
export function buildRoofSpecFromLoop(loop, {
  id = 'corner/屋顶 1',
  role = 'tile',
  color = 0xdc6041,
  style = 'gable',
  pitchDeg = 28,
  overhangM = 0.35,
  thicknessM = 0.16,
  ridgeAxis = null,
  elevationOffsetM = 0,
  gableInfill = true,
  autoFollow = true,
  cladding,rafters,
} = {}) {
  if (!loop || !loop.valid) throw new Error('ROOF_INVALID_WALL_LOOP');
  if(style==='dome'&&role==='glass')throw Error('DOME_GLASS_UNSUPPORTED');
  const effRidgeAxis = ridgeAxis ?? loop.defaultRidgeAxis ?? 'z';
  const cfg = validateRoofConfig({
    ...(style==='dome'?{cladding:cladding??'plain'}:cladding!==undefined?{cladding}:{}),
    ...(loop.domeRing?{domeRing:loop.domeRing}:{}),
    ...(rafters!==undefined?{rafters}:{}),
    style,
    pitchDeg,
    overhangM,
    thicknessM,
    ridgeAxis: effRidgeAxis,
    elevationOffsetM,
    gableInfill,
    footprintKind: loop.footprintKind,
    spanX: loop.spanX,
    spanZ: loop.spanZ,
    eaveY: loop.eaveY,
    wallIds: loop.wallIds,
    wingFootprints: loop.wingFootprints,
    autoFollow,
    compilerBoundary: loop.compilerBoundary,
  });

  const theta = cfg.style === 'flat' ? 0 : cfg.pitchDeg * Math.PI / 180;
  const gableSpan = cfg.ridgeAxis === 'x' ? cfg.spanZ : cfg.spanX;
  const ridgeRise = cfg.style === 'flat' ? 0 : (cfg.style === 'shed' ? gableSpan * Math.tan(theta) : (gableSpan * 0.5) * Math.tan(theta));
  const totalHeight = cfg.style==='dome'?domeHeight(cfg):Math.max(cfg.thicknessM, ridgeRise + cfg.thicknessM / Math.max(0.2, Math.cos(theta)));

  return {
    id,
    origin: [...loop.center],
    baseY: loop.eaveY + cfg.elevationOffsetM,
    widthM: cfg.spanX + cfg.overhangM * 2,
    height: totalHeight,
    depthM: cfg.spanZ + cfg.overhangM * 2,
    yawRad: loop.yaw,
    role,
    color,
    construction: 'roof',
    roof: {
      ...cfg,
      originAnchor: [...loop.center],
    },
  };
}

/**
 * C2: Single-ledger atomic preview for editing roof parameters (pitchDeg, overhangM,
 * thicknessM, style, ridgeAxis, elevationOffsetM, gableInfill, autoFollow).
 */
export function previewRoofParamEdit(board, roofId, patch, opts = {}) {
  return board.previewControlledEdit(roofId, {
    ...opts,
    op: 'edit_roof',
    transform: part => {
      if (!part.meta?.roof) throw new Error('PART_IS_NOT_ROOF');
      const prev = part.meta.roof;
      const nextCfg = validateRoofConfig({ ...prev, ...patch });
      const eaveY = finite(prev.eaveY) ? prev.eaveY : (part.meta.baseY - (prev.elevationOffsetM ?? 0));
      const newBaseY = eaveY + nextCfg.elevationOffsetM;
      const theta = nextCfg.style === 'flat' ? 0 : nextCfg.pitchDeg * Math.PI / 180;
      const gableSpan = nextCfg.ridgeAxis === 'x' ? nextCfg.spanZ : nextCfg.spanX;
      const ridgeRise = nextCfg.style === 'flat' ? 0 : (nextCfg.style === 'shed' ? gableSpan * Math.tan(theta) : (gableSpan * 0.5) * Math.tan(theta));
      const totalHeight = nextCfg.style==='dome'?domeHeight(nextCfg):Math.max(nextCfg.thicknessM, ridgeRise + nextCfg.thicknessM / Math.max(0.2, Math.cos(theta)));
      const w = nextCfg.spanX + nextCfg.overhangM * 2;
      const d = nextCfg.spanZ + nextCfg.overhangM * 2;
      const hw = w * 0.5, hd = d * 0.5;
      return {
        ...part,
        poly: [[-hw, newBaseY], [hw, newBaseY], [hw, newBaseY + totalHeight], [-hw, newBaseY + totalHeight]],
        z: [-hd, hd],
        meta: {
          ...part.meta,
          widthM: w,
          height: totalHeight,
          depthM: d,
          baseY: newBaseY,
          roof: {
            ...nextCfg,
            eaveY,
            originAnchor: prev.originAnchor ? [...prev.originAnchor] : [...part.origin],
          },
        },
      };
    },
  });
}

/**
 * C3: Local update of a single bound roof after one of its source walls changed.
 * Never mutates unrelated parts; never overwrites player's style/pitch/overhang/material;
 * fails gracefully if the wall loop was opened or autoFollow is disabled.
 */
export function previewSyncRoofToWalls(board, roofId, { force = false, ...opts } = {}) {
  const rec = board.get(roofId);
  const roof = rec.part.meta?.roof;
  if (!roof) return { ok: false, reason: 'PART_IS_NOT_ROOF', draft: null };
  if (!force && roof.autoFollow === false) return { ok: false, reason: 'AUTO_FOLLOW_DISABLED', draft: null };
  if (!Array.isArray(roof.wallIds) || roof.wallIds.length < 4) return { ok: false, reason: 'NO_BOUND_WALLS', draft: null };

  const loops = (roof.style==='dome'?detectDomeWallLoops:detectClosedWallLoops)(board.list(), {
    revision: board.revision,
    expectedRevision: opts.expectedRevision ?? board.revision,
    wallIds: roof.wallIds,
  });
  if (!loops.length) {
    return { ok: false, reason: 'WALL_LOOP_NO_LONGER_CLOSED', draft: null };
  }
  const loop = loops[0];
  const nextSpec = buildRoofSpecFromLoop(loop, {
    id: roofId,
    role: rec.part.role,
    color: rec.part.color,
    style: roof.style,
    pitchDeg: roof.pitchDeg,
    overhangM: roof.overhangM,
    thicknessM: roof.thicknessM,
    ridgeAxis: roof.ridgeAxis,
    elevationOffsetM: roof.elevationOffsetM,
    gableInfill: roof.gableInfill,
    autoFollow: roof.autoFollow,
    cladding: roof.cladding,rafters:roof.rafters,
  });
  const hw = nextSpec.widthM * 0.5, hd = nextSpec.depthM * 0.5;
  const draft = board.previewControlledEdit(roofId, {
    expectedRevision: opts.expectedRevision ?? board.revision,
    expectedVersion: opts.expectedVersion ?? rec.version,
    op: 'sync_roof_to_walls',
    transform: part => ({
      ...part,
      origin: [...nextSpec.origin],
      yaw: nextSpec.yawRad,
      poly: [[-hw, nextSpec.baseY], [hw, nextSpec.baseY], [hw, nextSpec.baseY + nextSpec.height], [-hw, nextSpec.baseY + nextSpec.height]],
      z: [-hd, hd],
      meta: {
        ...part.meta,
        widthM: nextSpec.widthM,
        height: nextSpec.height,
        depthM: nextSpec.depthM,
        baseY: nextSpec.baseY,
        yawRad: nextSpec.yawRad,
        origin: [...nextSpec.origin],
        roof: nextSpec.roof,
      },
    }),
  });
  return { ok: true, reason: 'OK', loop, draft };
}
