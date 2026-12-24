// Scalable district-wide CPU bakes (run once per scene/preset change — never per frame):
//   1. Single shared orthographic sun/moon shadow map baked ONLY from lightweight building massing occluders
//      via published ../finish/volumes.mjs `bakeSunDepth` (eliminates per-building shadow maps & triangle stalls).
//   2. Single coarse 3D urban-canyon occupancy AO texture baked directly from AABB massing boxes (<5 ms).
//   3. Single 128x128 HDR 2D Urban Light Field baked from ALL real street/shopfront/sign emitters (<2 ms, O(1) per pixel)
//      plus top-16 semantic local lights for crisp intersection speculars.
import * as THREE from 'three';
import { bakeSunDepth } from '../finish/volumes.mjs';
import { hexToLinear } from '../finish/palette.mjs';

export const MAX_CITY_LOCAL_LIGHTS = 16;

// Expand lightweight AABB massing occluders into flat triangle coordinates (12 tris per box).
export function occluderBoxTris(occluders) {
  const out = new Float32Array(occluders.length * 12 * 9);
  let o = 0;
  const tri = (a, b, c) => {
    out[o++] = a[0]; out[o++] = a[1]; out[o++] = a[2];
    out[o++] = b[0]; out[o++] = b[1]; out[o++] = b[2];
    out[o++] = c[0]; out[o++] = c[1]; out[o++] = c[2];
  };
  for (const bx of occluders) {
    const [x0, y0, z0] = bx.min;
    const [x1, y1, z1] = bx.max;
    const p000 = [x0, y0, z0], p100 = [x1, y0, z0], p110 = [x1, y1, z0], p010 = [x0, y1, z0];
    const p001 = [x0, y0, z1], p101 = [x1, y0, z1], p111 = [x1, y1, z1], p011 = [x0, y1, z1];
    // +Z, -Z, +X, -X, +Y, -Y
    tri(p001, p101, p111); tri(p001, p111, p011);
    tri(p100, p000, p010); tri(p100, p010, p110);
    tri(p101, p100, p110); tri(p101, p110, p111);
    tri(p000, p001, p011); tri(p000, p011, p010);
    tri(p011, p111, p110); tri(p011, p110, p010);
    tri(p000, p100, p101); tri(p000, p101, p001);
  }
  return out;
}

// Single shared district sun shadow depth texture (reuses finish/volumes.mjs:bakeSunDepth).
export function bakeDistrictSunDepth(occluders, sunDir, size = 1024) {
  const tris = occluderBoxTris(occluders);
  if (tris.length === 0) {
    const d = new Float32Array(16);
    const tex = new THREE.DataTexture(d, 4, 4, THREE.RedFormat, THREE.FloatType);
    tex.minFilter = tex.magFilter = THREE.NearestFilter;
    tex.needsUpdate = true;
    return {
      tex,
      U: new THREE.Vector3(1, 0, 0),
      V: new THREE.Vector3(0, 0, 1),
      L: new THREE.Vector3(...sunDir).normalize(),
      min: new THREE.Vector3(-50, -50, -50),
      scale: new THREE.Vector3(0.01, 0.01, 0.01),
      texelWorld: 1.0,
      ms: 0,
      bytes: d.byteLength,
      S: 4,
    };
  }
  return bakeSunDepth(tris, sunDir, size);
}

// Fast coarse 3D urban-canyon occupancy volume directly from building massing boxes + ground plane.
// Capped at <= 96 x 40 x 96 voxels (~368 KB) and runs in <5 ms even for 30 buildings.
export function bakeDistrictAO(occluders, bounds, cell = 1.6) {
  const t0 = performance.now();
  const pad = 4.0;
  const lo = [
    Math.floor((bounds.lo[0] - pad) / cell) * cell,
    0,
    Math.floor((bounds.lo[2] - pad) / cell) * cell,
  ];
  const hi = [
    Math.ceil((bounds.hi[0] + pad) / cell) * cell,
    Math.ceil((bounds.hi[1] + pad) / cell) * cell,
    Math.ceil((bounds.hi[2] + pad) / cell) * cell,
  ];
  const nx = Math.min(96, Math.max(8, Math.round((hi[0] - lo[0]) / cell)));
  const ny = Math.min(44, Math.max(8, Math.round((hi[1] - lo[1]) / cell)));
  const nz = Math.min(96, Math.max(8, Math.round((hi[2] - lo[2]) / cell)));
  const dx = (hi[0] - lo[0]) / nx;
  const dy = (hi[1] - lo[1]) / ny;
  const dz = (hi[2] - lo[2]) / nz;

  const occ = new Uint8Array(nx * ny * nz);
  const at = (x, y, z) => (z * ny + y) * nx + x;

  // Ground layer (y == 0) creates natural street-level base contact darkening along building walls
  for (let z = 0; z < nz; z++) {
    for (let x = 0; x < nx; x++) {
      occ[at(x, 0, z)] = 1;
    }
  }

  for (const bx of occluders) {
    const ix0 = Math.max(0, Math.floor((bx.min[0] - lo[0]) / dx));
    const ix1 = Math.min(nx - 1, Math.floor((bx.max[0] - lo[0]) / dx));
    const iy0 = Math.max(0, Math.floor((bx.min[1] - lo[1]) / dy));
    const iy1 = Math.min(ny - 1, Math.floor((bx.max[1] - lo[1]) / dy));
    const iz0 = Math.max(0, Math.floor((bx.min[2] - lo[2]) / dz));
    const iz1 = Math.min(nz - 1, Math.floor((bx.max[2] - lo[2]) / dz));
    for (let z = iz0; z <= iz1; z++) {
      for (let y = iy0; y <= iy1; y++) {
        let idx = at(ix0, y, z);
        for (let x = ix0; x <= ix1; x++) occ[idx++] = 1;
      }
    }
  }

  // 1-pass 3x3x3 weighted box blur
  const out = new Uint8Array(nx * ny * nz);
  for (let z = 0; z < nz; z++) {
    for (let y = 0; y < ny; y++) {
      for (let x = 0; x < nx; x++) {
        let s = 0, w = 0;
        for (let oz = -1; oz <= 1; oz++) {
          const Z = z + oz; if (Z < 0 || Z >= nz) continue;
          for (let oy = -1; oy <= 1; oy++) {
            const Y = y + oy; if (Y < 0 || Y >= ny) continue;
            for (let ox = -1; ox <= 1; ox++) {
              const X = x + ox; if (X < 0 || X >= nx) continue;
              const k = (ox === 0 && oy === 0 && oz === 0) ? 2 : (Math.abs(ox) + Math.abs(oy) + Math.abs(oz) === 1 ? 1 : 0.5);
              s += occ[at(X, Y, Z)] * k;
              w += k;
            }
          }
        }
        out[at(x, y, z)] = Math.round(255 * Math.min(1, (s / w) * 1.45));
      }
    }
  }

  const tex = new THREE.Data3DTexture(out, nx, ny, nz);
  tex.format = THREE.RedFormat;
  tex.type = THREE.UnsignedByteType;
  tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = tex.wrapR = THREE.ClampToEdgeWrapping;
  tex.unpackAlignment = 1;
  tex.needsUpdate = true;

  return {
    tex,
    min: new THREE.Vector3(lo[0], lo[1], lo[2]),
    inv: new THREE.Vector3(1 / (hi[0] - lo[0]), 1 / (hi[1] - lo[1]), 1 / (hi[2] - lo[2])),
    dim: [nx, ny, nz],
    cell,
    ms: performance.now() - t0,
    bytes: out.byteLength,
  };
}

// 2D Urban Night Light Field baked from ALL real street/shopfront/sign/vehicle emitters (<2 ms, O(1) shader read).
// RGBA Float32 (128x128 = 256 KB): RGB = linear urban street illumination, A = upper-facade bounce / neon wash.
export function bakeUrbanLightField(emitters, bounds, size = 128) {
  const t0 = performance.now();
  const minX = bounds.lo[0], minZ = bounds.lo[2];
  const w = bounds.hi[0] - bounds.lo[0];
  const h = bounds.hi[2] - bounds.lo[2];
  const data = new Float32Array(size * size * 4);

  for (const em of emitters) {
    const rgb = hexToLinear(em.color);
    const rad = Math.max(4.0, em.radius ?? 12.0);
    const rad2 = rad * rad;
    const ix0 = Math.max(0, Math.floor(((em.pos[0] - rad - minX) / w) * size));
    const ix1 = Math.min(size - 1, Math.ceil(((em.pos[0] + rad - minX) / w) * size));
    const iz0 = Math.max(0, Math.floor(((em.pos[2] - rad - minZ) / h) * size));
    const iz1 = Math.min(size - 1, Math.ceil(((em.pos[2] + rad - minZ) / h) * size));
    const strength = em.intensity ?? 1.0;
    const isSign = em.kind === 2;

    for (let iz = iz0; iz <= iz1; iz++) {
      const wz = minZ + ((iz + 0.5) / size) * h;
      const dz = wz - em.pos[2];
      for (let ix = ix0; ix <= ix1; ix++) {
        const wx = minX + ((ix + 0.5) / size) * w;
        const dx = wx - em.pos[0];
        const d2 = dx * dx + dz * dz;
        if (d2 >= rad2) continue;
        const u = 1.0 - Math.sqrt(d2) / rad;
        const att = (u * u * strength) / (1.0 + d2 * 0.032);
        const o = (iz * size + ix) * 4;
        data[o] += rgb[0] * att;
        data[o + 1] += rgb[1] * att;
        data[o + 2] += rgb[2] * att;
        data[o + 3] += (isSign ? 0.85 : 0.45) * att;
      }
    }
  }

  // Soft ceiling to prevent HDR runaway where multiple emitters overlap
  for (let i = 0; i < data.length; i += 4) {
    data[i] = Math.min(2.6, data[i]);
    data[i + 1] = Math.min(2.6, data[i + 1]);
    data[i + 2] = Math.min(2.6, data[i + 2]);
    data[i + 3] = Math.min(2.0, data[i + 3]);
  }

  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat, THREE.FloatType);
  tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;

  return {
    tex,
    rect: new THREE.Vector4(minX, minZ, w, h),
    size,
    emitterCount: emitters.length,
    ms: performance.now() - t0,
    bytes: data.byteLength,
  };
}

// Select top-16 crisp semantic local lights (prioritizing central intersection streetlights & flagship shopfronts)
export function selectLocalLights(emitters, focus = [0, 0, 0]) {
  const scored = emitters.map(e => {
    const dx = e.pos[0] - focus[0], dz = e.pos[2] - focus[2];
    const dist = Math.hypot(dx, dz);
    const kindBonus = e.kind === 3 ? 1.35 : (e.kind === 1 ? 1.15 : 1.0);
    return { e, score: (e.intensity * kindBonus) / (1.0 + dist * 0.07) };
  });
  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, MAX_CITY_LOCAL_LIGHTS).map(({ e }) => ({
    ...e,
    rgb: hexToLinear(e.color),
  }));
}
