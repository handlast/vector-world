// Bakes composed members (+ finishing members) into ONE indexed mesh with the attributes the finish shader needs.
// Triangles and winding replicate form/mesh.mjs `bake`, so the picked triangle -> member mapping stays exact.
import * as THREE from 'three';
import { ROLE_SEM, SEM, albedoFor, houseKey } from './palette.mjs';
import { unit } from './rng.mjs';

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const SWAP = new Set([SEM.WOOD, SEM.TRIM, SEM.RAIL, SEM.METAL]);   // grain / long-axis aligned materials
const CAT_ORDER = ['base', 'geo', 'props'];

function faceBasis(n, sem, pts) {
  let U, V;
  if (Math.abs(n[1]) > .9) { U = [1, 0, 0]; V = [0, 0, 1]; }
  else { const h = Math.hypot(n[0], n[2]); U = [n[2] / h, 0, -n[0] / h]; V = cross(n, U); if (V[1] < 0) V = V.map(x => -x); }
  if (SWAP.has(sem)) {
    const ext = (D) => { let lo = 1e9, hi = -1e9; for (const p of pts) { const d = dot(p, D); lo = Math.min(lo, d); hi = Math.max(hi, d); } return hi - lo; };
    if (ext(V) > ext(U) * 1.05) { const t = U; U = V; V = t.map(x => -x); }
  }
  return [U, V];
}

export function bakeFinish(parts, { owner }) {
  const key = houseKey(parts.filter(p => !p.finish));
  const pos = [], nor = [], col = [], uv = [], sem = [];
  const lists = { base: [], geo: [], props: [] }, ranges = [], tris = [];
  let vcount = 0;
  const aabb = { lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9] };
  for (const p of parts) {
    const cat = p.cat ?? (p.finish ? 'props' : 'base'), list = lists[cat];
    const s = ROLE_SEM[p.role];
    if (s === undefined) throw Error('unmapped role ' + p.role + ' in ' + p.id);
    const co = Math.cos(p.yaw), si = Math.sin(p.yaw), [ox, oz] = p.origin;
    const v = (a, z) => [ox + co * a[0] + si * z, a[1], oz - si * a[0] + co * z], n = p.poly.length;
    const A = p.poly.map(u => v(u, p.z[0])), B = p.poly.map(u => v(u, p.z[1]));
    const alb = albedoFor(p.role, p.color, key), seed01 = unit(p.id);
    const start = list.length;
    const face = (pts) => {
      const [a, b, c] = pts, e = b.map((x, i) => x - a[i]), f = c.map((x, i) => x - a[i]), nn = cross(e, f), len = Math.hypot(...nn);
      if (len < 1e-8) throw Error('degenerate ' + p.id);
      const nv = nn.map(x => x / len), [U, V] = faceBasis(nv, s, pts), base = vcount;
      for (const pt of pts) {
        pos.push(...pt); nor.push(...nv); col.push(...alb); uv.push(dot(pt, U), dot(pt, V)); sem.push(s, seed01, 0, 0);
        for (let i = 0; i < 3; i++) { aabb.lo[i] = Math.min(aabb.lo[i], pt[i]); aabb.hi[i] = Math.max(aabb.hi[i], pt[i]); }
        vcount++;
      }
      for (let i = 1; i < pts.length - 1; i++) { list.push(base, base + i, base + i + 1); tris.push(base, base + i, base + i + 1); }
    };
    face([...A].reverse()); face(B);
    for (let i = 0; i < n; i++) { const k = (i + 1) % n; face([A[i], A[k], B[k], B[i]]); }
    ranges.push({ id: p.id, cat, start, end: list.length, sem: s });
  }
  const total = lists.base.length + lists.geo.length + lists.props.length;
  const index = new Uint32Array(total);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  geometry.setAttribute('aCol', new THREE.Float32BufferAttribute(col, 3));
  geometry.setAttribute('aUv', new THREE.Float32BufferAttribute(uv, 2));
  geometry.setAttribute('aSem', new THREE.Float32BufferAttribute(sem, 4));
  const idx = new THREE.BufferAttribute(index, 1); idx.setUsage(THREE.DynamicDrawUsage); geometry.setIndex(idx);
  geometry.boundingBox = new THREE.Box3(new THREE.Vector3(...aabb.lo), new THREE.Vector3(...aabb.hi));
  geometry.boundingSphere = geometry.boundingBox.getBoundingSphere(new THREE.Sphere());

  const state = { compact: [], count: 0, on: null };
  // Which categories are drawn. Only the index buffer changes; vertices are never re-uploaded.
  function apply(on) {
    const sig = CAT_ORDER.map(c => on[c] ? 1 : 0).join('');
    if (state.on === sig) return false;
    let o = 0; const compact = [];
    for (const c of CAT_ORDER) {
      if (!on[c]) continue;
      const base = o; index.set(lists[c], o); o += lists[c].length;
      for (const r of ranges) if (r.cat === c) compact.push({ id: r.id, start: base + r.start, end: base + r.end });
    }
    state.compact = compact; state.count = o; state.on = sig;
    idx.needsUpdate = true; geometry.setDrawRange(0, o);
    return true;
  }
  const memberAt = (hit) => { const i = hit.faceIndex * 3; return state.compact.find(r => r.start <= i && i < r.end)?.id ?? null; };
  const tri = (cats) => CAT_ORDER.filter(c => cats[c]).reduce((s, c) => s + lists[c].length / 3, 0);
  return { geometry, apply, memberAt, ranges, lists, aabb, tris: tri, pos: new Float32Array(pos), allIndex: Uint32Array.from(tris), key, vertexBytes: (pos.length + nor.length + col.length + uv.length + sem.length) * 4, indexBytes: total * 4 };
}
