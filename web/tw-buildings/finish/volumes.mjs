// CPU bakes from the SAME triangles that are drawn (plus low-poly proxies of the real foliage blobs).
// Run once per preset / per scene change - never per frame. Each bake reports its own wall time.
import * as THREE from 'three';

let ICO = null;
function icoTris() {   // 80 triangles, unit sphere
  if (!ICO) { const g = new THREE.IcosahedronGeometry(1, 1); ICO = g.attributes.position.array; }
  return ICO;
}
export function proxyTriangles(casters) {
  const base = icoTris(), pos = [];
  for (const c of casters) for (let i = 0; i < base.length; i += 3) pos.push(c.c[0] + base[i] * c.r * c.s[0], c.c[1] + base[i + 1] * c.r * c.s[1], c.c[2] + base[i + 2] * c.r * c.s[2]);
  return pos;   // flat, 9 floats per triangle
}
function flatTris(pos, idx) {
  const out = new Float32Array(idx.length * 3);
  for (let i = 0; i < idx.length; i++) { out[3 * i] = pos[3 * idx[i]]; out[3 * i + 1] = pos[3 * idx[i] + 1]; out[3 * i + 2] = pos[3 * idx[i] + 2]; }
  return out;
}

export function bakeSunDepth(tris, L, S = 1024) {
  const t0 = performance.now();
  const Lv = new THREE.Vector3(...L).normalize(), U = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), Lv).normalize(), V = new THREE.Vector3().crossVectors(Lv, U);
  const n = tris.length / 3, q = new Float32Array(n * 3), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  for (let i = 0; i < n; i++) {
    const x = tris[3 * i], y = tris[3 * i + 1], z = tris[3 * i + 2];
    const a = x * U.x + y * U.y + z * U.z, b = x * V.x + y * V.y + z * V.z, c = x * Lv.x + y * Lv.y + z * Lv.z;
    q[3 * i] = a; q[3 * i + 1] = b; q[3 * i + 2] = c;
    lo[0] = Math.min(lo[0], a); hi[0] = Math.max(hi[0], a); lo[1] = Math.min(lo[1], b); hi[1] = Math.max(hi[1], b); lo[2] = Math.min(lo[2], c); hi[2] = Math.max(hi[2], c);
  }
  for (let i = 0; i < 3; i++) { lo[i] -= .2; hi[i] += .2; }
  // square footprint keeps texels isotropic
  const sx = hi[0] - lo[0], sy = hi[1] - lo[1], sm = Math.max(sx, sy); hi[0] = lo[0] + sm; hi[1] = lo[1] + sm;
  const scale = [1 / sm, 1 / sm, 1 / (hi[2] - lo[2])];
  const d = new Float32Array(S * S);
  const cr = (a, b, c, h) => (b[0] - a[0]) * (h - a[1]) - (b[1] - a[1]) * (c - a[0]);
  for (let t = 0; t < n; t += 3) {
    const P = [0, 1, 2].map(k => { const o = 3 * (t + k); return [(q[o] - lo[0]) * scale[0] * S, (q[o + 1] - lo[1]) * scale[1] * S, (q[o + 2] - lo[2]) * scale[2]]; });
    const [a, b, c] = P, A = cr(a, b, c[0], c[1]);
    if (Math.abs(A) < 1e-9) continue;
    const x0 = Math.max(0, Math.floor(Math.min(a[0], b[0], c[0]))), x1 = Math.min(S - 1, Math.ceil(Math.max(a[0], b[0], c[0])));
    const y0 = Math.max(0, Math.floor(Math.min(a[1], b[1], c[1]))), y1 = Math.min(S - 1, Math.ceil(Math.max(a[1], b[1], c[1])));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const u = cr(b, c, x + .5, y + .5) / A, v = cr(c, a, x + .5, y + .5) / A, w = 1 - u - v;
      if (u >= -1e-4 && v >= -1e-4 && w >= -1e-4) { const z = u * a[2] + v * b[2] + w * c[2]; if (z > d[y * S + x]) d[y * S + x] = z; }
    }
  }
  const tex = new THREE.DataTexture(d, S, S, THREE.RedFormat, THREE.FloatType);
  tex.minFilter = tex.magFilter = THREE.NearestFilter; tex.needsUpdate = true;
  return { tex, U, V, L: Lv, min: new THREE.Vector3(...lo), scale: new THREE.Vector3(...scale), texelWorld: sm / S, rangeZ: hi[2] - lo[2], ms: performance.now() - t0, bytes: d.byteLength, S };
}

// 3D occupancy of the real geometry (cell metres), 1 pass box blur. Sampled 5x per pixel along the normal.
export function bakeAO(tris, casters, bounds, cell = .2, pad = 1.5) {
  const t0 = performance.now();
  const lo = bounds.lo.map(v => Math.floor((v - pad) / cell) * cell), hi = bounds.hi.map(v => Math.ceil((v + pad) / cell) * cell);
  const dim = lo.map((l, i) => Math.round((hi[i] - l) / cell));
  const [nx, ny, nz] = dim, occ = new Float32Array(nx * ny * nz);
  const at = (x, y, z) => (z * ny + y) * nx + x;
  const mark = (px, py, pz) => {
    const x = Math.floor((px - lo[0]) / cell), y = Math.floor((py - lo[1]) / cell), z = Math.floor((pz - lo[2]) / cell);
    if (x >= 0 && y >= 0 && z >= 0 && x < nx && y < ny && z < nz) occ[at(x, y, z)] = 1;
  };
  const n = tris.length / 9, step = cell * .45;
  for (let t = 0; t < n; t++) {
    const o = t * 9, A = [tris[o], tris[o + 1], tris[o + 2]], B = [tris[o + 3], tris[o + 4], tris[o + 5]], C = [tris[o + 6], tris[o + 7], tris[o + 8]];
    const L = Math.max(Math.hypot(B[0] - A[0], B[1] - A[1], B[2] - A[2]), Math.hypot(C[0] - A[0], C[1] - A[1], C[2] - A[2]), Math.hypot(C[0] - B[0], C[1] - B[1], C[2] - B[2]));
    const m = Math.max(1, Math.ceil(L / step));
    for (let i = 0; i <= m; i++) for (let j = 0; j <= m - i; j++) { const u = i / m, v = j / m, w = 1 - u - v; mark(A[0] * w + B[0] * u + C[0] * v, A[1] * w + B[1] * u + C[1] * v, A[2] * w + B[2] * u + C[2] * v); }
  }
  for (const c of casters) {   // soft-volume foliage: fill the ellipsoid
    const rx = c.r * c.s[0], ry = c.r * c.s[1], rz = c.r * c.s[2];
    for (let x = c.c[0] - rx; x <= c.c[0] + rx; x += cell * .5) for (let y = c.c[1] - ry; y <= c.c[1] + ry; y += cell * .5) for (let z = c.c[2] - rz; z <= c.c[2] + rz; z += cell * .5) {
      const a = (x - c.c[0]) / rx, b = (y - c.c[1]) / ry, d = (z - c.c[2]) / rz; if (a * a + b * b + d * d <= 1) mark(x, y, z);
    }
  }
  const out = new Uint8Array(nx * ny * nz);
  for (let z = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) {
    let s = 0, w = 0;
    for (let dz = -1; dz <= 1; dz++) for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const X = x + dx, Y = y + dy, Z = z + dz; if (X < 0 || Y < 0 || Z < 0 || X >= nx || Y >= ny || Z >= nz) continue;
      const k = (dx === 0 && dy === 0 && dz === 0) ? 2 : (Math.abs(dx) + Math.abs(dy) + Math.abs(dz) === 1 ? 1 : .5);
      s += occ[at(X, Y, Z)] * k; w += k;
    }
    out[at(x, y, z)] = Math.round(255 * Math.min(1, s / w * 1.6));
  }
  const tex = new THREE.Data3DTexture(out, nx, ny, nz);
  tex.format = THREE.RedFormat; tex.type = THREE.UnsignedByteType; tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = tex.wrapR = THREE.ClampToEdgeWrapping; tex.unpackAlignment = 1; tex.needsUpdate = true;
  return { tex, min: new THREE.Vector3(...lo), inv: new THREE.Vector3(1 / (nx * cell), 1 / (ny * cell), 1 / (nz * cell)), dim, cell, ms: performance.now() - t0, bytes: out.byteLength };
}

export function landTexture(land) {
  const t = new THREE.DataTexture(land.data, land.w, land.h, THREE.RGBAFormat, THREE.UnsignedByteType);
  t.minFilter = t.magFilter = THREE.LinearFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true;
  return t;
}
export { flatTris };
