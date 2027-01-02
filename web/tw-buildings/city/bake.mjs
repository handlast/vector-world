// City geometry baker & shared instanced prop templates.
// Reuses the exact polygon-extrusion, world-meter UV basis, and dynamic index-range toggling
// architecture of ../finish/bake.mjs so toggling LOD/geo never re-uploads vertex buffers.
import * as THREE from 'three';
import {bakeWallLogSegment} from './wall_log_geometry.mjs';
import { bakeRawLog } from './raw_log.mjs';
import {clipConvexFaces} from './convex_plane_clip.mjs';
import { unit } from '../finish/rng.mjs';
import { CITY_ROLE_SEM, CITY_SEM, urbanAlbedoFor, buildingKey } from './palette.mjs';
import {
  isCanonicalManualPart,
  isTrueSubpartChild,
  resolveAnchorMode,
  resolvePartLocalFrame,
  localVertexUV, localFaceBasis,
  defaultGrainAxis,
  stableSubpartSeed,
  surfaceFinishOf,
  encodeSurfaceMode,
  isEndGrainFace,
} from './material_local.mjs';

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const LONG_AXIS = new Set([CITY_SEM.METAL, CITY_SEM.WOOD_ACCENT, CITY_SEM.BARK]);

function faceBasis(n, sem, pts) {
  let U, V;
  if (Math.abs(n[1]) > 0.9) { U = [1, 0, 0]; V = [0, 0, 1]; }
  else {
    const h = Math.hypot(n[0], n[2]);
    U = [n[2] / h, 0, -n[0] / h];
    V = cross(n, U);
    if (V[1] < 0) V = V.map(x => -x);
  }
  if (LONG_AXIS.has(sem)) {
    const ext = (D) => {
      let lo = 1e9, hi = -1e9;
      for (const p of pts) { const d = dot(p, D); lo = Math.min(lo, d); hi = Math.max(hi, d); }
      return hi - lo;
    };
    if (ext(V) > ext(U) * 1.05) { const t = U; U = V; V = t.map(x => -x); }
  }
  return [U, V];
}

// Bake an array of real 3D vector parts (e.g., one spatial city block or the streetscape) into ONE indexed
// THREE.BufferGeometry with two LOD index tiers ('macro' and 'detail').
export function bakeSector(parts, { keyColors = null, owner = 'sector', legacyManualUv = false, smoothWallLogs = true, craftPlanes = null } = {}) {
  const key = keyColors ? buildingKey(keyColors) : [1, 1, 1];
  const pos = [], nor = [], col = [], uv = [], sem = [];
  const logFaces=parts.some(p=>p.meta?.wallLog)?[]:null;
  const lists = { macro: [], detail: [] };
  const ranges = [];
  let vcount = 0;
  const aabb = { lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9] };

  for (const p of parts) {
    const tier = p.lod === 'detail' ? 'detail' : 'macro';
    const list = lists[tier];
    const s = CITY_ROLE_SEM[p.role];
    if (s === undefined) throw new Error(`unmapped urban role "${p.role}" in ${p.id}`);
    const co = Math.cos(p.yaw), si = Math.sin(p.yaw), [ox, oz] = p.origin;
    const v = (a, z) => [ox + co * a[0] + si * z, a[1], oz - si * a[0] + co * z];
    const n = p.poly.length;
    const A = p.poly.map(u => v(u, p.z[0]));
    const B = p.poly.map(u => v(u, p.z[1]));
    const LA = p.poly.map(u => [u[0], u[1], p.z[0]]);
    const LB = p.poly.map(u => [u[0], u[1], p.z[1]]);
    const alb = urbanAlbedoFor(p.role, p.color, key);
    const manual = !legacyManualUv && isCanonicalManualPart(p);
    const isSubpart = manual && isTrueSubpartChild(p);
    const anchorMode = manual ? resolveAnchorMode(p) : 'world';
    const localFrame = manual && anchorMode === 'local' ? resolvePartLocalFrame(p) : null;
    const grainAxis = manual ? defaultGrainAxis(p, isSubpart) : 'x';
    // World anchoring changes the phase, never which physical faces cut the fibres.
    const wood = manual && p.role === 'wood' && (p.room === undefined || p.room === 0);
    const axes = localFrame ?? (wood ? resolvePartLocalFrame(p) : null);
    const seed01 = isSubpart
      ? stableSubpartSeed(p.meta?.sourceId ?? p.id.split('/derived/')[0], p.meta?.materialChildId ?? p.id, p.role)
      : (p.seedVal !== null && p.seedVal !== undefined ? p.seedVal : unit(p.id));
    const emis = p.emis ?? 0;
    const room = (p.room !== undefined && p.room !== 0)
      ? p.room
      : (manual
          ? encodeSurfaceMode({
              role: p.role,
              finish: surfaceFinishOf(p),
              isSubpart,
              worldAnchor: anchorMode === 'world',
              construction: p.meta?.construction ?? 'solid',
            })
          : 0);
    const start = list.length;

    if(p.meta?.construction==='rawLog'){
      const wallLog=!!p.meta.wallLog,raw=wallLog?bakeWallLogSegment(p,{smoothSides:smoothWallLogs}):bakeRawLog(p), base=vcount;
      // A raw log always has two true endgrain surfaces and no false board seams.
      const rawRoom=encodeSurfaceMode({role:p.role,finish:surfaceFinishOf(p),construction:'rawLog',...(wallLog?{isSubpart:true}:{})});
      for(const v of raw.vertices){
        pos.push(...v.pos);nor.push(...v.nor);
        logFaces?.push(wallLog?(v.cap?2:v.slice?3:1):0);
        // The bark-facing mantle is darker than the fresh cut, with the same
        // shared cel material and true endgrain sample still driving detail.
        const tone=v.cap?[1.14,1.10,1.06]:wallLog?(v.slice?[1.04,1.01,.95]:[.89,.82,.73]):[.75,.67,.61];
        col.push(...alb.map((x,j)=>Math.min(1,x*tone[j])));uv.push(...v.uv);
        sem.push(s,seed01,emis,rawRoom|(v.cap?64:0));
        for(let j=0;j<3;j++){aabb.lo[j]=Math.min(aabb.lo[j],v.pos[j]);aabb.hi[j]=Math.max(aabb.hi[j],v.pos[j]);}
        vcount++;
      }
      for(const i of raw.indices)list.push(base+i);
      ranges.push({id:p.id,tier,start,end:list.length,sem:s});
      continue;
    }

    const face = (pts, localPts, faceKind) => {
      const [a, b, c] = pts;
      const e = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
      const f = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      const nn = cross(e, f), len = Math.hypot(nn[0], nn[1], nn[2]);
      if (len < 1e-8) return;
      const nv = [nn[0] / len, nn[1] / len, nn[2] / len];
      const [U, V] = localFrame ? [null, null] :
        wood ? localFaceBasis(nv, axes, {grainAxis}) : faceBasis(nv, s, pts);
      const faceRoom = wood && isEndGrainFace(faceKind, grainAxis) ? room | 64 : room;
      const base = vcount;
      for (let pi = 0; pi < pts.length; pi++) {
        const pt = pts[pi];
        pos.push(pt[0], pt[1], pt[2]);
        logFaces?.push(0);
        nor.push(nv[0], nv[1], nv[2]);
        col.push(alb[0], alb[1], alb[2]);
        if (localFrame) {
          const lp = localPts[pi];
          const [lu, lv] = localVertexUV(lp[0], lp[1], lp[2], faceKind, localFrame, { grainAxis });
          uv.push(lu, lv);
        } else {
          uv.push(dot(pt, U), dot(pt, V));
        }
        sem.push(s, seed01, emis, faceRoom);
        for (let i = 0; i < 3; i++) {
          if (pt[i] < aabb.lo[i]) aabb.lo[i] = pt[i];
          if (pt[i] > aabb.hi[i]) aabb.hi[i] = pt[i];
        }
        vcount++;
      }
      for (let i = 1; i < pts.length - 1; i++) {
        list.push(base, base + i, base + i + 1);
      }
    };

    // Bounded derived roof shell, compiled from a validated authored ring.
    // Existing indexed material/LOD/owner/UV path consumes the exact faces;
    // the canonical parent bounds MUST NOT be rendered as a box.
    if(p.ceilingFaces){
      if(p.meta?.construction!=='ceiling'||!p.meta?.isSubpart||!Array.isArray(p.ceilingFaces)||p.ceilingFaces.length>40)throw Error('INVALID_DERIVED_CEILING');
      for(const tri of p.ceilingFaces){
        if(!Array.isArray(tri)||tri.length!==3||tri.some(q=>!Array.isArray(q)||q.length!==3||!q.every(Number.isFinite)))throw Error('INVALID_DERIVED_CEILING_TRI');
        const flat=tri.every(q=>q[1]===tri[0][1]),dx=Math.max(...tri.map(q=>q[0]))-Math.min(...tri.map(q=>q[0])),dz=Math.max(...tri.map(q=>q[2]))-Math.min(...tri.map(q=>q[2]));
        face(tri.map(q=>v(q,q[2])),tri,flat?'horiz':dx>=dz?'cap':'vert');
      }
      ranges.push({id:p.id,tier,start,end:list.length,sem:s});continue;
    }
    if(p.stoneFloorFaces){
      if(p.meta?.construction!=='stoneFloor'||!p.meta?.isSubpart||!Array.isArray(p.stoneFloorFaces)||p.stoneFloorFaces.length>96||p.stoneFloorFaces.length<12)throw Error('INVALID_DERIVED_STONE_FLOOR');
      for(const tri of p.stoneFloorFaces){
        if(!Array.isArray(tri)||tri.length!==3||tri.some(q=>!Array.isArray(q)||q.length!==3||!q.every(Number.isFinite)))throw Error('INVALID_DERIVED_STONE_FLOOR_TRI');
        const flat=tri.every(q=>q[1]===tri[0][1]),dx=Math.max(...tri.map(q=>q[0]))-Math.min(...tri.map(q=>q[0])),dz=Math.max(...tri.map(q=>q[2]))-Math.min(...tri.map(q=>q[2]));
        face(tri.map(q=>v(q,q[2])),tri,flat?'horiz':dx>=dz?'cap':'vert');
      }
      ranges.push({id:p.id,tier,start,end:list.length,sem:s});continue;
    }
    if(p.roundFloorFaces){
      if(p.meta?.construction!=='roundFloor'||!p.meta?.isSubpart||!Array.isArray(p.roundFloorFaces)||p.roundFloorFaces.length>252)throw Error('INVALID_DERIVED_ROUND_FLOOR');
      for(const tri of p.roundFloorFaces){
        if(!Array.isArray(tri)||tri.length!==3||tri.some(q=>!Array.isArray(q)||q.length!==3||!q.every(Number.isFinite)))throw Error('INVALID_DERIVED_ROUND_FLOOR_TRI');
        // Legacy continuous floor keeps its exact face mapping. The bounded
        // clipped surface children retain longitudinal wood grain on long
        // sides and end grain only on sides normal to local x.
        const flat=tri.every(q=>q[1]===tri[0][1]);
        const dx=Math.max(...tri.map(q=>q[0]))-Math.min(...tri.map(q=>q[0]));
        const dz=Math.max(...tri.map(q=>q[2]))-Math.min(...tri.map(q=>q[2]));
        const kind=flat?'horiz':p.meta.uvFrameSource&&dx>=dz?'cap':'vert';
        face(tri.map(q=>v(q,q[2])),tri,kind);
      }
      ranges.push({id:p.id,tier,start,end:list.length,sem:s});
      continue;
    }
    if(p.domeShellFaces){
      if(p.meta?.roof?.style!=='dome'||!p.meta?.isSubpart||!Array.isArray(p.domeShellFaces)||p.domeShellFaces.length>4096)throw Error('INVALID_DERIVED_DOME');
      for(const tri of p.domeShellFaces){
        if(!Array.isArray(tri)||tri.length!==3||tri.some(q=>!Array.isArray(q)||q.length!==3||!q.every(Number.isFinite)))throw Error('INVALID_DERIVED_DOME_TRI');
        face(tri.map(q=>v(q,q[2])),tri,'horiz');
      }
      ranges.push({id:p.id,tier,start,end:list.length,sem:s});
      continue;
    }

    const clipPlane=craftPlanes?.get(p.id);
    const localFaces=clipPlane?[{points:[...LA].reverse(),kind:'cap'},{points:LB,kind:'cap'}]:null;
    if(!clipPlane){face([...A].reverse(), [...LA].reverse(), 'cap');face(B, LB, 'cap');}
    for (let i = 0; i < n; i++) {
      const k = (i + 1) % n;
      let sideKind = 'vert';
      if (axes) {
        const ex = p.poly[k][0] - p.poly[i][0], ey = p.poly[k][1] - p.poly[i][1];
        const deu = Math.abs(ex * axes.u2[0] + ey * axes.u2[1]);
        const dev = Math.abs(ex * axes.v2[0] + ey * axes.v2[1]);
        sideKind = deu >= dev ? 'horiz' : 'vert';
      }
      if(localFaces)localFaces.push({points:[LA[i], LA[k], LB[k], LB[i]],kind:sideKind});
      else face([A[i], A[k], B[k], B[i]], [LA[i], LA[k], LB[k], LB[i]], sideKind);
    }
    if(localFaces)for(const f of clipConvexFaces(localFaces,clipPlane))face(f.points.map(q=>v(q,q[2])),f.points,f.kind);
    ranges.push({ id: p.id, tier, start, end: list.length, sem: s });
  }

  const total = lists.macro.length + lists.detail.length;
  const index = new Uint32Array(total);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  if(logFaces)geometry.setAttribute('aLogSurface',new THREE.Uint8BufferAttribute(logFaces,1));
  geometry.setAttribute('aCol', new THREE.Float32BufferAttribute(col, 3));
  geometry.setAttribute('aUv', new THREE.Float32BufferAttribute(uv, 2));
  geometry.setAttribute('aSem', new THREE.Float32BufferAttribute(sem, 4));
  const idx = new THREE.BufferAttribute(index, 1);
  idx.setUsage(THREE.DynamicDrawUsage);
  geometry.setIndex(idx);

  if (vcount > 0) {
    geometry.boundingBox = new THREE.Box3(new THREE.Vector3(...aabb.lo), new THREE.Vector3(...aabb.hi));
    geometry.boundingSphere = geometry.boundingBox.getBoundingSphere(new THREE.Sphere());
  } else {
    aabb.lo = [0, 0, 0]; aabb.hi = [0, 0, 0];
    geometry.boundingBox = new THREE.Box3(new THREE.Vector3(), new THREE.Vector3());
    geometry.boundingSphere = new THREE.Sphere();
  }

  const state = { compact: [], count: 0, sig: '' };
  function apply({ macro = true, detail = true } = {}) {
    const sig = `${macro ? 1 : 0}${detail ? 1 : 0}`;
    if (state.sig === sig) return false;
    let o = 0;
    const compact = [];
    for (const t of ['macro', 'detail']) {
      if ((t === 'macro' && !macro) || (t === 'detail' && !detail)) continue;
      const arr = lists[t];
      const base = o;
      index.set(arr, o);
      o += arr.length;
      for (const r of ranges) {
        if (r.tier === t) compact.push({ id: r.id, start: base + r.start, end: base + r.end });
      }
    }
    state.compact = compact;
    state.count = o;
    state.sig = sig;
    idx.needsUpdate = true;
    geometry.setDrawRange(0, o);
    return true;
  }

  apply({ macro: true, detail: true });

  const memberAt = (hit) => {
    const i = hit.faceIndex * 3;
    return state.compact.find(r => r.start <= i && i < r.end)?.id ?? null;
  };
  const tris = (opts = { macro: true, detail: true }) =>
    (opts.macro ? lists.macro.length / 3 : 0) + (opts.detail ? lists.detail.length / 3 : 0);

  return {
    owner,
    geometry,
    apply,
    memberAt,
    ranges,
    lists,
    aabb,
    center: aabb.lo.map((v, i) => (v + aabb.hi[i]) * 0.5),
    tris,
    vertexBytes: (pos.length + nor.length + col.length + uv.length + sem.length) * 4 + (logFaces?.length??0),
    indexBytes: total * 4,
  };
}

// ---- SHARED INSTANCED PROP TEMPLATE BUILDERS ----
function boxDef(role, color, x0, x1, y0, y1, z0, z1, emis = 0, tintable = 0) {
  return {
    id: `tpl/${role}`,
    role,
    color,
    origin: [0, 0],
    yaw: 0,
    poly: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
    z: [z0, z1],
    lod: 'macro',
    emis,
    room: tintable,
    seedVal: 0.5,
  };
}

// Convert template vector boxes into an InstancedBufferGeometry shared by all instances of that prop type.
export function buildInstancedPropGeometry(templateParts, instances) {
  const base = bakeSector(templateParts, { owner: 'template' });
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', base.geometry.getAttribute('position'));
  g.setAttribute('normal', base.geometry.getAttribute('normal'));
  g.setAttribute('aCol', base.geometry.getAttribute('aCol'));
  g.setAttribute('aUv', base.geometry.getAttribute('aUv'));
  g.setAttribute('aSem', base.geometry.getAttribute('aSem'));
  g.setIndex(base.geometry.getIndex());

  const n = instances.length;
  // Stride 12 floats per instance: iA(x,y,z,yaw), iB(sx,sy,sz,seed), iC(tr,tg,tb,emisMult)
  const data = new Float32Array(n * 12);
  for (let i = 0; i < n; i++) {
    const it = instances[i];
    const o = i * 12;
    data[o] = it.pos[0];
    data[o + 1] = it.pos[1];
    data[o + 2] = it.pos[2];
    data[o + 3] = it.yaw ?? 0;
    const sc = it.scale ?? [1, 1, 1];
    data[o + 4] = sc[0];
    data[o + 5] = sc[1];
    data[o + 6] = sc[2];
    data[o + 7] = it.seed ?? 0.5;
    if (it.color !== undefined) {
      const lin = urbanAlbedoFor('vehicle', it.color);
      data[o + 8] = lin[0]; data[o + 9] = lin[1]; data[o + 10] = lin[2];
    } else {
      data[o + 8] = 1; data[o + 9] = 1; data[o + 10] = 1;
    }
    data[o + 11] = it.emisMult ?? 1.0;
  }
  const buf = new THREE.InstancedInterleavedBuffer(data, 12, 1);
  g.setAttribute('iA', new THREE.InterleavedBufferAttribute(buf, 4, 0));
  g.setAttribute('iB', new THREE.InterleavedBufferAttribute(buf, 4, 4));
  g.setAttribute('iC', new THREE.InterleavedBufferAttribute(buf, 4, 8));
  g.instanceCount = n;

  return {
    geometry: g,
    instanceCount: n,
    trisPerInstance: base.lists.macro.length / 3,
    bytes: base.vertexBytes + base.indexBytes + data.byteLength,
  };
}

// Reusable architectural & streetscape prop templates (100% real 3D vector boxes)
export const PROP_TEMPLATES = {
  streetlight: [
    boxDef('metal', 0x2e343b, -0.14, 0.14, 0.0, 0.75, -0.14, 0.14),          // base plinth
    boxDef('metal', 0x384048, -0.07, 0.07, 0.75, 6.65, -0.07, 0.07),         // tall pole
    boxDef('metal', 0x384048, -0.05, 0.05, 6.45, 6.60, 0.0, 1.95),           // outreach arm (+Z)
    boxDef('metal', 0x2a3038, -0.18, 0.18, 6.38, 6.56, 1.55, 2.25),          // luminaire hood
    boxDef('lamp', 0xffe4be, -0.14, 0.14, 6.32, 6.40, 1.62, 2.18, 1.0),      // glowing LED head
  ],
  signal: [
    boxDef('metal', 0x454c54, -0.10, 0.10, 0.0, 5.55, -0.10, 0.10),          // pole
    boxDef('metal', 0x454c54, -0.06, 0.06, 5.15, 5.29, 0.0, 2.45),           // signal arm
    boxDef('frame', 0x20242a, -0.58, 0.58, 4.92, 5.38, 1.85, 2.15),          // horizontal Tokyo signal box
    boxDef('lamp', 0x48e084, -0.44, -0.22, 5.04, 5.26, 2.13, 2.19, 1.0),     // green/blue-green lens
    boxDef('lamp', 0xf2b038, -0.11, 0.11, 5.04, 5.26, 2.13, 2.19, 0.35),     // amber lens
    boxDef('lamp', 0xf03d32, 0.22, 0.44, 5.04, 5.26, 2.13, 2.19, 0.95),      // red lens
  ],
  vehicle: [
    // Lower chassis & body (tintable via instance color iC.rgb!)
    boxDef('vehicle', 0xffffff, -0.88, 0.88, 0.26, 0.88, -2.18, 2.18, 0, 1),
    // Upper cabin roof (tintable)
    boxDef('vehicle', 0xffffff, -0.76, 0.76, 0.88, 1.44, -1.15, 0.85, 0, 1),
    // Dark cabin glass band
    boxDef('spandrel', 0x1d2936, -0.79, 0.79, 0.90, 1.36, -1.08, 0.78),
    // 4 wheels
    boxDef('metal', 0x1e2126, -0.92, -0.72, 0.0, 0.54, 0.95, 1.52),
    boxDef('metal', 0x1e2126, 0.72, 0.92, 0.0, 0.54, 0.95, 1.52),
    boxDef('metal', 0x1e2126, -0.92, -0.72, 0.0, 0.54, -1.52, -0.95),
    boxDef('metal', 0x1e2126, 0.72, 0.92, 0.0, 0.54, -1.52, -0.95),
    // Glowing white headlights (+Z front)
    boxDef('lamp', 0xfff2d8, -0.76, -0.44, 0.46, 0.66, 2.16, 2.22, 1.0),
    boxDef('lamp', 0xfff2d8, 0.44, 0.76, 0.46, 0.66, 2.16, 2.22, 1.0),
    // Glowing red taillights (-Z rear)
    boxDef('lamp', 0xf23026, -0.78, -0.42, 0.48, 0.68, -2.22, -2.16, 1.0),
    boxDef('lamp', 0xf23026, 0.42, 0.78, 0.48, 0.68, -2.22, -2.16, 1.0),
    // Subtle illuminated Tokyo taxi roof lantern
    boxDef('lamp', 0xffd27a, -0.18, 0.18, 1.44, 1.58, -0.22, 0.14, 0.7),
  ],
  vending: [
    boxDef('vehicle', 0xffffff, -0.58, 0.58, 0.0, 1.88, -0.36, 0.36, 0, 1),  // vending body (tinted red/blue/white)
    boxDef('vending_face', 0xe8f4ff, -0.48, 0.48, 0.78, 1.72, 0.34, 0.39, 1.0), // illuminated drink showcase
    boxDef('metal', 0x262c34, -0.44, 0.44, 0.22, 0.52, 0.33, 0.38),          // dispense slot
  ],
  bollard: [
    boxDef('metal', 0xcfd4da, -0.06, 0.06, 0.0, 0.86, -0.06, 0.06),
    boxDef('metal', 0x2c323a, -0.07, 0.07, 0.74, 0.82, -0.07, 0.07),
  ],
  treeTrunk: [
    boxDef('bark', 0x544538, -0.16, 0.16, 0.0, 2.95, -0.16, 0.16),
    boxDef('bark', 0x544538, -0.10, 0.10, 2.45, 3.65, -0.32, 0.32),
    boxDef('bark', 0x544538, -0.32, 0.32, 2.55, 3.55, -0.10, 0.10),
  ],
  acUnit: [
    boxDef('hvac', 0xc2c6ca, -0.38, 0.38, 0.0, 0.56, -0.16, 0.16),
    boxDef('metal', 0x353b42, -0.22, 0.14, 0.08, 0.48, 0.15, 0.18),          // fan grille
  ],
  hvacUnit: [
    boxDef('hvac', 0x8c949c, -0.68, 0.68, 0.0, 0.96, -0.52, 0.52),
    boxDef('metal', 0x394148, -0.48, 0.48, 0.96, 1.12, -0.38, 0.38),         // top fan shroud
  ],
  beacon: [
    boxDef('beacon', 0xff2a20, -0.16, 0.16, -0.16, 0.16, -0.16, 0.16, 1.0),
  ],
};
