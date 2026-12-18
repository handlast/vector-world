/**
 * Deterministic, dependency-free procedural noise core (Integer Hash, 1D/2D/3D Value Noise,
 * multi-octave fBm, and 3D Curl-like turbulence drift).
 *
 * Drives non-repetitive volumetric collapse dust plumes, graded 3D debris dispersion,
 * organic WebAudio timbre variation, and subtle viewmodel micro-cadence (zero aim drift).
 */

function mix32(h) {
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return (h ^ (h >>> 16)) >>> 0;
}

export function hash1(n, seed = 0) {
  const h = mix32(Math.imul(n | 0, 374761393) + Math.imul(seed | 0, 668265263));
  return (h & 0x00ffffff) / 0x00ffffff;
}

export function hash2(ix, iy, seed = 0) {
  const h = mix32(
    Math.imul(ix | 0, 374761393)
    + Math.imul(iy | 0, 668265263)
    + Math.imul(seed | 0, 1597334677),
  );
  return (h & 0x00ffffff) / 0x00ffffff;
}

export function hash3(ix, iy, iz, seed = 0) {
  const h = mix32(
    Math.imul(ix | 0, 374761393)
    + Math.imul(iy | 0, 668265263)
    + Math.imul(iz | 0, 2147483647)
    + Math.imul(seed | 0, 1597334677),
  );
  return (h & 0x00ffffff) / 0x00ffffff;
}

function fade(t) {
  return t * t * t * (t * (t * 6 - 15) + 10);
}

export function valueNoise1D(t, seed = 0) {
  const i = Math.floor(t);
  const f = fade(t - i);
  const a = hash1(i, seed) * 2 - 1;
  const b = hash1(i + 1, seed) * 2 - 1;
  return a + (b - a) * f;
}

export function valueNoise2D(x, y, seed = 0) {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const ux = fade(x - ix);
  const uy = fade(y - iy);
  const a = hash2(ix, iy, seed);
  const b = hash2(ix + 1, iy, seed);
  const c = hash2(ix, iy + 1, seed);
  const d = hash2(ix + 1, iy + 1, seed);
  const ab = a + (b - a) * ux;
  const cd = c + (d - c) * ux;
  return (ab + (cd - ab) * uy) * 2 - 1;
}

export function fbm2D(x, y, { octaves = 3, lacunarity = 2.04, gain = 0.5, seed = 0 } = {}) {
  let sum = 0;
  let amp = 1;
  let norm = 0;
  let fx = x;
  let fy = y;
  for (let o = 0; o < octaves; o += 1) {
    sum += valueNoise2D(fx, fy, seed + o * 1013) * amp;
    norm += amp;
    fx *= lacunarity;
    fy *= lacunarity;
    amp *= gain;
  }
  return Math.max(-1, Math.min(1, sum / Math.max(1e-6, norm)));
}

/**
 * Lightweight 3D pseudo-curl turbulence drift vector for rising dust plumes.
 * Returns [dx, dy, dz] in [-1, 1] with upward buoyancy bias.
 */
export function curlDrift3D(x, y, z, t, seed = 0) {
  const sx = x * 0.35 + t * 0.65;
  const sy = y * 0.35 - t * 0.45;
  const sz = z * 0.35 + t * 0.55;
  const dx = fbm2D(sy, sz, { octaves: 2, seed: seed + 13 });
  const dz = fbm2D(sx, sy, { octaves: 2, seed: seed + 37 });
  const dy = 0.35 + 0.65 * Math.abs(fbm2D(sx, sz, { octaves: 2, seed: seed + 71 }));
  return [dx, dy, dz];
}

/** Deterministic organic multiplier in [1 - spread, 1 + spread] for audio/VFX variation. */
export function organicJitter(index, spread = 0.06, seed = 0) {
  return 1 + (hash1(index, seed) * 2 - 1) * spread;
}
