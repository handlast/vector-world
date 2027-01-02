/**
 * Real per-subpart local geometric bevel generator for Vector World Creative Corner.
 *
 * Strictly replaces any aggregate world-AABB reconstruction with per-child local-frame
 * chamfering derived directly from bakeCreativeParts() / deriveCreativeParts() output:
 * - Never merges separate parts, bricks, fence rails, or rotated walls into one box.
 * - Transforms each opaque rectangular child into its own local (u, v, z) frame, bevels
 *   only exposed edges (honoring edgeMode & protectedEdges), and transforms back to world.
 * - Passes glass, non-box/curved, degenerate, and too-thin subparts through untouched.
 * - Inherits exact aCol, metric aUv, and aSem (including wood end-grain bit 64) per face.
 * - Rebuilds 1-to-1 faceIndex -> childAt() / memberAt() mapping, faceRanges, and
 *   material groups (0 = opaque, 1 = glass) whenever glass is present.
 * - Zero bevel (bevelMeters === 0) is a byte-exact bypass of the original bake.
 */
import * as THREE from 'three';

const EPS = 1e-6;
const AREA_EPS = 1e-10;
const VALID_EDGE_MODES = new Set(['exposed_3d_edges', 'vertical_only']);
const VALID_PROTECTED = new Set(['top_horizontal', 'bottom_horizontal', 'none']);

const sub3 = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add3 = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale3 = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross3 = (a, b) => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const len3 = (a) => Math.hypot(a[0], a[1], a[2]);
const norm3 = (a) => {
  const l = len3(a);
  return l > 1e-12 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 0];
};

function readVec3(attr, i) {
  return [attr.getX(i), attr.getY(i), attr.getZ(i)];
}
function readVec4(attr, i) {
  return [attr.getX(i), attr.getY(i), attr.getZ(i), attr.getW(i)];
}
function readVec2(attr, i) {
  return [attr.getX(i), attr.getY(i)];
}

/**
 * Extract the exact local orthonormal box frame for one real child part,
 * matching web/tw-buildings/city/bake.mjs transform:
 *   world(lx, ly, lz) = [ox + cos*lx + sin*lz, ly, oz - sin*lx + cos*lz]
 */
function extractChildLocalFrame(part) {
  if (!part || !Array.isArray(part.poly) || part.poly.length !== 4) return null;
  if (!Array.isArray(part.z) || part.z.length !== 2) return null;
  if (!Array.isArray(part.origin) || part.origin.length !== 2) return null;
  if (!Number.isFinite(part.yaw)) return null;

  const [p0, p1, p2, p3] = part.poly;
  for (const pt of [p0, p1, p2, p3]) {
    if (!Array.isArray(pt) || pt.length < 2 || !Number.isFinite(pt[0]) || !Number.isFinite(pt[1])) {
      return null;
    }
  }
  const z0 = part.z[0];
  const z1 = part.z[1];
  if (!Number.isFinite(z0) || !Number.isFinite(z1)) return null;

  const d = z1 - z0;
  if (!(d > 1e-5)) return null;

  // Check parallelogram/rectangle in local XY
  const ex = [p1[0] - p0[0], p1[1] - p0[1]];
  const ey = [p3[0] - p0[0], p3[1] - p0[1]];
  const exOpp = [p2[0] - p3[0], p2[1] - p3[1]];
  const eyOpp = [p2[0] - p1[0], p2[1] - p1[1]];
  const w = Math.hypot(ex[0], ex[1]);
  const h = Math.hypot(ey[0], ey[1]);
  if (!(w > 1e-5) || !(h > 1e-5)) return null;

  // Ensure opposite sides match (true rectangle, not trapezoid/polygon)
  if (Math.hypot(ex[0] - exOpp[0], ex[1] - exOpp[1]) > 1e-4) return null;
  if (Math.hypot(ey[0] - eyOpp[0], ey[1] - eyOpp[1]) > 1e-4) return null;

  const ux = [ex[0] / w, ex[1] / w];
  const vy = [ey[0] / h, ey[1] / h];
  const orthoErr = Math.abs(ux[0] * vy[0] + ux[1] * vy[1]);
  if (orthoErr > 1e-3) return null;

  // Center in local (lx, ly, lz)
  const cx = (p0[0] + p1[0] + p2[0] + p3[0]) * 0.25;
  const cy = (p0[1] + p1[1] + p2[1] + p3[1]) * 0.25;
  const cz = (z0 + z1) * 0.5;

  const co = Math.cos(part.yaw);
  const si = Math.sin(part.yaw);
  const [ox, oz] = part.origin;

  const toWorldPoint = (lu, lv, lz) => {
    const lx = cx + lu * ux[0] + lv * vy[0];
    const ly = cy + lu * ux[1] + lv * vy[1];
    const lzAbs = cz + lz;
    return [ox + co * lx + si * lzAbs, ly, oz - si * lx + co * lzAbs];
  };

  const toWorldDir = ([du, dv, dz]) => {
    const lx = du * ux[0] + dv * vy[0];
    const ly = du * ux[1] + dv * vy[1];
    return norm3([co * lx + si * dz, ly, -si * lx + co * dz]);
  };

  const worldCenter = toWorldPoint(0, 0, 0);
  const toLocalDir = (wn) => {
    // Inverse yaw around Y:
    // lx =  co*wx - si*wz
    // ly =  wy
    // lz =  si*wx + co*wz
    const lx = co * wn[0] - si * wn[2];
    const ly = wn[1];
    const lz = si * wn[0] + co * wn[2];
    return [lx * ux[0] + ly * ux[1], lx * vy[0] + ly * vy[1], lz];
  };

  const toLocalPoint = (wp) => {
    const dx = wp[0] - worldCenter[0];
    const dy = wp[1] - worldCenter[1];
    const dz = wp[2] - worldCenter[2];
    return toLocalDir([dx, dy, dz]);
  };

  return {
    hx: w * 0.5,
    hy: h * 0.5,
    hz: d * 0.5,
    w,
    h,
    d,
    worldCenter,
    toWorldPoint,
    toWorldDir,
    toLocalPoint,
    toLocalDir,
  };
}

/**
 * Group original triangle indices by childId using the baked geometry's real memberAt().
 */
function groupTrianglesByChild(baked) {
  const geom = baked.geometry;
  const idx = geom.index;
  const totalTris = Math.floor(geom.drawRange.count / 3);
  const byChild = new Map();
  const childOrder = [];
  const childMeta = new Map();

  for (let t = 0; t < totalTris; t++) {
    const child = baked.childAt({ faceIndex: t });
    const cid = child ? child.childId : `__orphan_${t}`;
    if (!byChild.has(cid)) {
      byChild.set(cid, []);
      childOrder.push(cid);
      childMeta.set(cid, child);
    }
    byChild.get(cid).push(t);
  }
  return { byChild, childOrder, childMeta, totalTris, idx };
}

/**
 * Extract per-face attribute snapshots (col, sem, and UV affine sampler) from one child's
 * original baked triangles so beveled faces inherit exact colors, wood end-grain bit 64,
 * and metric local UVs.
 */
function buildChildFaceSamplers(baked, triList, frame) {
  const geom = baked.geometry;
  const idx = geom.index;
  const pos = geom.attributes.position;
  const nor = geom.attributes.normal;
  const col = geom.attributes.aCol;
  const uv = geom.attributes.aUv;
  const sem = geom.attributes.aSem;

  const samples = [];
  for (const t of triList) {
    const i0 = idx.getX(t * 3);
    const i1 = idx.getX(t * 3 + 1);
    const i2 = idx.getX(t * 3 + 2);
    const wn = norm3(readVec3(nor, i0));
    const ln = frame ? frame.toLocalDir(wn) : wn;
    const p0 = readVec3(pos, i0);
    const p1 = readVec3(pos, i1);
    const p2 = readVec3(pos, i2);
    const lp0 = frame ? frame.toLocalPoint(p0) : p0;
    const lp1 = frame ? frame.toLocalPoint(p1) : p1;
    const lp2 = frame ? frame.toLocalPoint(p2) : p2;
    const uv0 = readVec2(uv, i0);
    const uv1 = readVec2(uv, i1);
    const uv2 = readVec2(uv, i2);
    const e1 = sub3(lp1, lp0);
    const e2 = sub3(lp2, lp0);
    const e11 = dot3(e1, e1);
    const e12 = dot3(e1, e2);
    const e22 = dot3(e2, e2);
    const det = e11 * e22 - e12 * e12;
    const du1 = uv1[0] - uv0[0];
    const du2 = uv2[0] - uv0[0];
    const dv1 = uv1[1] - uv0[1];
    const dv2 = uv2[1] - uv0[1];
    const sampleUV = (lp) => {
      if (Math.abs(det) < 1e-12) return uv0;
      const d = sub3(lp, lp0);
      const r1 = dot3(d, e1);
      const r2 = dot3(d, e2);
      const alpha = (e22 * r1 - e12 * r2) / det;
      const beta = (e11 * r2 - e12 * r1) / det;
      return [uv0[0] + alpha * du1 + beta * du2, uv0[1] + alpha * dv1 + beta * dv2];
    };
    samples.push({
      ln,
      col: readVec3(col, i0),
      sem: readVec4(sem, i0),
      sampleUV,
    });
  }

  return (localNormal) => {
    let best = samples[0];
    let bestDot = -2;
    for (const s of samples) {
      const d = dot3(localNormal, s.ln);
      if (d > bestDot) {
        bestDot = d;
        best = s;
      }
    }
    return best;
  };
}

/**
 * Generate a local chamfered box in [-hx,hx] x [-hy,hy] x [-hz,hz] with exact outward
 * winding and per-axis bevel amounts (bx, byTop, byBot, bz).
 * Returns array of faces: { verts: [[u,v,z], ...], localNormal: [nx,ny,nz] }
 */
function buildLocalChamferedBoxFaces(hx, hy, hz, bx, byTop, byBot, bz) {
  const faces = [];

  const pushFace = (rawVerts, desiredNormal) => {
    if (rawVerts.length < 3) return;
    // Filter consecutive duplicate vertices (happens when a bevel axis is 0)
    const verts = [];
    for (const v of rawVerts) {
      const prev = verts[verts.length - 1];
      if (!prev || len3(sub3(v, prev)) > 1e-7) verts.push(v);
    }
    if (verts.length >= 2 && len3(sub3(verts[0], verts[verts.length - 1])) <= 1e-7) {
      verts.pop();
    }
    if (verts.length < 3) return;

    const e1 = sub3(verts[1], verts[0]);
    const e2 = sub3(verts[2], verts[0]);
    const nn = cross3(e1, e2);
    const l = len3(nn);
    if (l < AREA_EPS) return;
    const oriented = dot3(nn, desiredNormal) < 0 ? [verts[0], ...verts.slice(1).reverse()] : verts;
    const nOut = norm3(desiredNormal);
    faces.push({ verts: oriented, localNormal: nOut });
  };

  const ix = hx - bx;
  const iz = hz - bz;
  const iyTop = hy - byTop;
  const iyBot = -hy + byBot;

  // 6 inset main faces flush on ±hx, ±hy, ±hz
  // +X face (x = +hx)
  pushFace([[hx, iyBot, -iz], [hx, iyBot, iz], [hx, iyTop, iz], [hx, iyTop, -iz]], [1, 0, 0]);
  // -X face (x = -hx)
  pushFace([[-hx, iyBot, iz], [-hx, iyBot, -iz], [-hx, iyTop, -iz], [-hx, iyTop, iz]], [-1, 0, 0]);
  // +Y face (y = +hy)
  pushFace([[-ix, hy, -iz], [ix, hy, -iz], [ix, hy, iz], [-ix, hy, iz]], [0, 1, 0]);
  // -Y face (y = -hy)
  pushFace([[-ix, -hy, iz], [ix, -hy, iz], [ix, -hy, -iz], [-ix, -hy, -iz]], [0, -1, 0]);
  // +Z face (z = +hz)
  pushFace([[-ix, iyBot, hz], [ix, iyBot, hz], [ix, iyTop, hz], [-ix, iyTop, hz]], [0, 0, 1]);
  // -Z face (z = -hz)
  pushFace([[ix, iyBot, -hz], [-ix, iyBot, -hz], [-ix, iyTop, -hz], [ix, iyTop, -hz]], [0, 0, -1]);

  // 4 vertical edges (±X, ±Z)
  if (bx > 0 && bz > 0) {
    pushFace([[hx, iyBot, iz], [ix, iyBot, hz], [ix, iyTop, hz], [hx, iyTop, iz]], [1, 0, 1]);
    pushFace([[ix, iyBot, -hz], [hx, iyBot, -iz], [hx, iyTop, -iz], [ix, iyTop, -hz]], [1, 0, -1]);
    pushFace([[-ix, iyBot, hz], [-hx, iyBot, iz], [-hx, iyTop, iz], [-ix, iyTop, hz]], [-1, 0, 1]);
    pushFace([[-hx, iyBot, -iz], [-ix, iyBot, -hz], [-ix, iyTop, -hz], [-hx, iyTop, -iz]], [-1, 0, -1]);
  }

  // 4 top horizontal edges (+Y)
  if (byTop > 0) {
    if (bx > 0) {
      pushFace([[hx, iyTop, -iz], [hx, iyTop, iz], [ix, hy, iz], [ix, hy, -iz]], [1, 1, 0]);
      pushFace([[-hx, iyTop, iz], [-hx, iyTop, -iz], [-ix, hy, -iz], [-ix, hy, iz]], [-1, 1, 0]);
    }
    if (bz > 0) {
      pushFace([[-ix, iyTop, hz], [ix, iyTop, hz], [ix, hy, iz], [-ix, hy, iz]], [0, 1, 1]);
      pushFace([[ix, iyTop, -hz], [-ix, iyTop, -hz], [-ix, hy, -iz], [ix, hy, -iz]], [0, 1, -1]);
    }
  }

  // 4 bottom horizontal edges (-Y)
  if (byBot > 0) {
    if (bx > 0) {
      pushFace([[hx, iyBot, iz], [hx, iyBot, -iz], [ix, -hy, -iz], [ix, -hy, iz]], [1, -1, 0]);
      pushFace([[-hx, iyBot, -iz], [-hx, iyBot, iz], [-ix, -hy, iz], [-ix, -hy, -iz]], [-1, -1, 0]);
    }
    if (bz > 0) {
      pushFace([[ix, iyBot, hz], [-ix, iyBot, hz], [-ix, -hy, iz], [ix, -hy, iz]], [0, -1, 1]);
      pushFace([[-ix, iyBot, -hz], [ix, iyBot, -hz], [ix, -hy, -iz], [-ix, -hy, -iz]], [0, -1, -1]);
    }
  }

  // 4 top corners
  if (bx > 0 && bz > 0 && byTop > 0) {
    pushFace([[hx, iyTop, iz], [ix, iyTop, hz], [ix, hy, iz]], [1, 1, 1]);
    pushFace([[ix, iyTop, -hz], [hx, iyTop, -iz], [ix, hy, -iz]], [1, 1, -1]);
    pushFace([[-ix, iyTop, hz], [-hx, iyTop, iz], [-ix, hy, iz]], [-1, 1, 1]);
    pushFace([[-hx, iyTop, -iz], [-ix, iyTop, -hz], [-ix, hy, -iz]], [-1, 1, -1]);
  }

  // 4 bottom corners
  if (bx > 0 && bz > 0 && byBot > 0) {
    pushFace([[ix, iyBot, hz], [hx, iyBot, iz], [ix, -hy, iz]], [1, -1, 1]);
    pushFace([[hx, iyBot, -iz], [ix, iyBot, -hz], [ix, -hy, -iz]], [1, -1, -1]);
    pushFace([[-hx, iyBot, iz], [-ix, iyBot, hz], [-ix, -hy, iz]], [-1, -1, 1]);
    pushFace([[-ix, iyBot, -hz], [-hx, iyBot, -iz], [-ix, -hy, -iz]], [-1, -1, -1]);
  }

  return faces;
}

// A bonded brick must retain its full XY footprint through the recessed
// mortar depth. Chamfer only the exposed front/back rims, not the longitudinal
// XY corners; central rectangle remains fully sealed by the real joints.
function brickFaceChamfer(hx,hy,hz,b){
  const faces=[];
  const inn=[[-hx+b,-hy+b],[hx-b,-hy+b],[hx-b,hy-b],[-hx+b,hy-b]];
  const outer=[[-hx,-hy],[hx,-hy],[hx,hy],[-hx,hy]];
  const ring=(p,z)=>p.map(q=>[...q,z]);
  const a=ring(inn,-hz),c=ring(outer,-hz+b),d=ring(outer,hz-b),e=ring(inn,hz);
  function face(v,desired){
    const n=norm3(cross3(sub3(v[1],v[0]),sub3(v[2],v[0])));
    faces.push({verts:dot3(n,desired)<0?[v[0],...v.slice(1).reverse()]:v,localNormal:dot3(n,desired)<0?scale3(n,-1):n});
  }
  face(a,[0,0,-1]);face(e,[0,0,1]);
  const normals=[[0,-1,0],[1,0,0],[0,1,0],[-1,0,0]];
  for(let i=0;i<4;i++){const j=(i+1)%4,n=normals[i];
    face([a[i],a[j],c[j],c[i]],add3(n,[0,0,-1]));
    face([c[i],c[j],d[j],d[i]],n);
    face([d[i],d[j],e[j],e[i]],add3(n,[0,0,1]));
  }
  return faces;
}

/**
 * Apply real per-subpart local geometric bevel to a bakeCreativeParts() result.
 *
 * @param {object} baked - Output of bakeCreativeParts()
 * @param {object} options
 * @param {number} [options.bevelMeters=0] - Chamfer size in meters (0 = byte-exact bypass)
 * @param {string} [options.edgeMode='exposed_3d_edges'] - 'exposed_3d_edges' | 'vertical_only'
 * @param {string} [options.protectedEdges='none'] - 'none' | 'top_horizontal' | 'bottom_horizontal'
 * @param {string} [options.role] - If explicitly 'glass', rejects opaque beveling of pure glass
 * @param {boolean} [options.strictThickness=false] - If true, throw when bevel > 0.25 * minDim on any beveled child; if false, pass thin children through safely
 */
export function applyRealBevelToCreativeBake(baked, {
  bevelMeters = 0,
  edgeMode = 'exposed_3d_edges',
  protectedEdges = 'none',
  role,
  strictThickness = false,
} = {}) {
  const t0 = performance.now();

  if (!baked || typeof baked !== 'object' || !baked.geometry) {
    throw new TypeError('Invalid baked input: expected bakeCreativeParts() result with geometry');
  }
  const srcGeom = baked.geometry;
  if (!srcGeom.attributes || !srcGeom.attributes.position || !srcGeom.index) {
    throw new TypeError('Invalid baked geometry: missing position attribute or index buffer');
  }
  if (!Number.isFinite(bevelMeters)) {
    throw new RangeError(`bevelMeters must be finite, got ${bevelMeters}`);
  }
  if (bevelMeters < 0) {
    throw new RangeError(`bevelMeters must be non-negative, got ${bevelMeters}`);
  }
  if (!VALID_EDGE_MODES.has(edgeMode)) {
    throw new RangeError(`Unknown edgeMode: ${edgeMode}`);
  }
  if (!VALID_PROTECTED.has(protectedEdges)) {
    throw new RangeError(`Unknown protectedEdges: ${protectedEdges}`);
  }

  // Zero bevel is always a byte-exact bypass (even for glass)
  if (bevelMeters === 0) {
    return baked;
  }

  if (role === 'glass') {
    throw new Error('Cannot apply opaque geometric bevel when role is glass');
  }
  if (typeof baked.childAt !== 'function' || typeof baked.memberAt !== 'function') {
    throw new TypeError('Invalid baked input: missing childAt()/memberAt() ownership functions');
  }

  const { byChild, childOrder, childMeta, totalTris, idx } = groupTrianglesByChild(baked);
  const srcPos = srcGeom.attributes.position;
  const srcNor = srcGeom.attributes.normal;
  const srcCol = srcGeom.attributes.aCol;
  const srcUv = srcGeom.attributes.aUv;
  const srcSem = srcGeom.attributes.aSem;
  const srcLogFace=srcGeom.attributes.aLogSurface;

  const outPos = [];
  const outNor = [];
  const outCol = [];
  const outUv = [];
  const outSem = [];
  const outLogFace=srcLogFace?[]:null;
  const outIdx = [];
  const faceToChild = [];
  const faceToGroup = [];
  const faceRanges = [];

  let vCount = 0;
  let beveledChildren = 0;
  let passthroughChildren = 0;
  let glassPassthrough = 0;
  let thinPassthrough = 0;
  let nonBoxPassthrough = 0;
  const aabb = { lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9] };

  const recordPoint = (p) => {
    for (let k = 0; k < 3; k++) {
      if (p[k] < aabb.lo[k]) aabb.lo[k] = p[k];
      if (p[k] > aabb.hi[k]) aabb.hi[k] = p[k];
    }
  };

  const emitPassthrough = (child, triList, group, mode) => {
    const startTri = Math.floor(outIdx.length / 3);
    for (const t of triList) {
      const i0 = idx.getX(t * 3);
      const i1 = idx.getX(t * 3 + 1);
      const i2 = idx.getX(t * 3 + 2);
      const base = vCount;
      for (const vi of [i0, i1, i2]) {
        const p = readVec3(srcPos, vi);
        const n = readVec3(srcNor, vi);
        const c = readVec3(srcCol, vi);
        const u = readVec2(srcUv, vi);
        const s = readVec4(srcSem, vi);
        outPos.push(p[0], p[1], p[2]);
        outNor.push(n[0], n[1], n[2]);
        outCol.push(c[0], c[1], c[2]);
        outUv.push(u[0], u[1]);
        outSem.push(s[0], s[1], s[2], s[3]);
        outLogFace?.push(srcLogFace.getX(vi));
        recordPoint(p);
        vCount++;
      }
      outIdx.push(base, base + 1, base + 2);
      faceToChild.push(child);
      faceToGroup.push(group);
    }
    const triCount = Math.floor(outIdx.length / 3) - startTri;
    faceRanges.push({
      sourceId: child?.sourceId ?? null,
      childId: child?.childId ?? null,
      role: child?.part?.role ?? null,
      startTri,
      triCount,
      group,
      mode,
    });
    passthroughChildren++;
    if (mode === 'passthrough_glass') glassPassthrough++;
    else if (mode === 'passthrough_thin') thinPassthrough++;
    else if (mode === 'passthrough_nonbox') nonBoxPassthrough++;
  };

  for (const cid of childOrder) {
    const child = childMeta.get(cid);
    const triList = byChild.get(cid);
    const isGlass = child?.part?.role === 'glass';

    // Glass subparts ALWAYS pass through untouched in group 1 (even if caller passed role='wood')
    if (isGlass) {
      emitPassthrough(child, triList, 1, 'passthrough_glass');
      continue;
    }

    // This recipe's source rectangle is only an edit envelope.
    const frame = (child?.ceilingPart||child?.doorLeaf||child?.masonryMortar||child?.stoneMortar||child?.floorBase||child?.floorPlank||child?.floorTile||child?.floorStone||child?.logWallPart||child?.part?.meta?.construction==='rawLog'||child?.part?.meta?.roof||child?.part?.meta?.openings?.length)?null:extractChildLocalFrame(child?.part);
    if (!frame) {
      emitPassthrough(child, triList, 0, 'passthrough_nonbox');
      continue;
    }

    const minDim = Math.min(frame.w, frame.h, frame.d);
    if (bevelMeters > minDim * 0.25 + EPS) {
      if (strictThickness) {
        throw new RangeError(
          `bevelMeters (${bevelMeters}) exceeds safe max (${(minDim * 0.25).toFixed(4)}) for child ${cid}`,
        );
      }
      emitPassthrough(child, triList, 0, 'passthrough_thin');
      continue;
    }

    const bx = bevelMeters;
    const bz = bevelMeters;
    const doVertOnly = edgeMode === 'vertical_only';
    const byTop = doVertOnly || protectedEdges === 'top_horizontal' ? 0 : bevelMeters;
    const byBot = doVertOnly || protectedEdges === 'bottom_horizontal' ? 0 : bevelMeters;

    const faces = child?.masonryBrick?brickFaceChamfer(frame.hx,frame.hy,frame.hz,bevelMeters):buildLocalChamferedBoxFaces(frame.hx, frame.hy, frame.hz, bx, byTop, byBot, bz);
    const sampleFace = buildChildFaceSamplers(baked, triList, frame);
    const startTri = Math.floor(outIdx.length / 3);

    for (const f of faces) {
      const worldVerts = f.verts.map(([u, v, z]) => frame.toWorldPoint(u, v, z));
      const wn = frame.toWorldDir(f.localNormal);
      const sampler = sampleFace(f.localNormal);
      const base = vCount;
      for (let i = 0; i < f.verts.length; i++) {
        const wp = worldVerts[i];
        const lp = f.verts[i];
        const uvPt = sampler.sampleUV(lp);
        outPos.push(wp[0], wp[1], wp[2]);
        outNor.push(wn[0], wn[1], wn[2]);
        outCol.push(sampler.col[0], sampler.col[1], sampler.col[2]);
        outUv.push(uvPt[0], uvPt[1]);
        outSem.push(sampler.sem[0], sampler.sem[1], sampler.sem[2], sampler.sem[3]);
        outLogFace?.push(0);
        recordPoint(wp);
        vCount++;
      }
      for (let i = 1; i < f.verts.length - 1; i++) {
        outIdx.push(base, base + i, base + i + 1);
        faceToChild.push(child);
        faceToGroup.push(0);
      }
    }

    const triCount = Math.floor(outIdx.length / 3) - startTri;
    faceRanges.push({
      sourceId: child.sourceId,
      childId: child.childId,
      role: child.part.role,
      startTri,
      triCount,
      group: 0,
      mode: 'beveled',
    });
    beveledChildren++;
  }

  // Build output BufferGeometry with exact 6 buffers + color alias
  const geometry = new THREE.BufferGeometry();
  const posArr = new Float32Array(outPos);
  const norArr = new Float32Array(outNor);
  const colArr = new Float32Array(outCol);
  const uvArr = new Float32Array(outUv);
  const semArr = new Float32Array(outSem);
  const idxArr = vCount > 65535 ? new Uint32Array(outIdx) : new Uint16Array(outIdx);

  geometry.setAttribute('position', new THREE.BufferAttribute(posArr, 3));
  geometry.setAttribute('normal', new THREE.BufferAttribute(norArr, 3));
  geometry.setAttribute('aCol', new THREE.BufferAttribute(colArr, 3));
  geometry.setAttribute('aUv', new THREE.BufferAttribute(uvArr, 2));
  geometry.setAttribute('aSem', new THREE.BufferAttribute(semArr, 4));
  if(outLogFace)geometry.setAttribute('aLogSurface',new THREE.Uint8BufferAttribute(outLogFace,1));
  geometry.setAttribute('color', geometry.attributes.aCol);
  geometry.setIndex(new THREE.BufferAttribute(idxArr, 1));
  geometry.setDrawRange(0, idxArr.length);

  // Preserve exact material groups whenever glass is present
  const hasGlass = glassPassthrough > 0 || baked.hasGlass;
  if (hasGlass) {
    geometry.clearGroups();
    let start = 0;
    let last = -1;
    for (let t = 0; t < faceToGroup.length; t++) {
      const g = faceToGroup[t];
      if (g !== last) {
        if (last !== -1) geometry.addGroup(start, t * 3 - start, last);
        start = t * 3;
        last = g;
      }
    }
    if (last !== -1) geometry.addGroup(start, faceToGroup.length * 3 - start, last);
  }

  geometry.boundingBox = new THREE.Box3(
    new THREE.Vector3(aabb.lo[0], aabb.lo[1], aabb.lo[2]),
    new THREE.Vector3(aabb.hi[0], aabb.hi[1], aabb.hi[2]),
  );
  geometry.boundingSphere = new THREE.Sphere();
  geometry.boundingBox.getBoundingSphere(geometry.boundingSphere);

  const childAt = (hit) => {
    const fi = hit?.faceIndex;
    if (!Number.isInteger(fi) || fi < 0 || fi >= faceToChild.length) return null;
    return faceToChild[fi] ?? null;
  };
  const memberAt = (hit) => childAt(hit)?.sourceId ?? null;
  const elapsedMs = Number((performance.now() - t0).toFixed(3));

  return {
    ...baked,
    geometry,
    memberAt,
    childAt,
    hasGlass,
    faceRanges,
    tris: () => faceToChild.length,
    bevelStats: {
      bevelMeters,
      edgeMode,
      protectedEdges,
      totalChildren: childOrder.length,
      beveledChildren,
      passthroughChildren,
      glassPassthrough,
      thinPassthrough,
      nonBoxPassthrough,
      originalTris: totalTris,
      beveledTris: faceToChild.length,
      elapsedMs,
    },
  };
}
