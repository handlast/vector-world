// Deterministic hashing / noise. Same seed + same key => same value on every machine.
export function hash32(str) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  h ^= h >>> 16; h = Math.imul(h, 0x85ebca6b); h ^= h >>> 13; h = Math.imul(h, 0xc2b2ae35); h ^= h >>> 16;
  return h >>> 0;
}
export const unit = (...k) => hash32(k.join('|')) / 4294967296;
export function mulberry32(a) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const lat = (seed, x, y) => hash32(seed + ':' + x + ':' + y) / 4294967296;
export function value2(seed, x, y) {
  const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi;
  const u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy);
  const a = lat(seed, xi, yi), b = lat(seed, xi + 1, yi), c = lat(seed, xi, yi + 1), d = lat(seed, xi + 1, yi + 1);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}
export function fbm2(seed, x, y, oct = 4) {
  let s = 0, a = .5, f = 1, w = 0;
  for (let i = 0; i < oct; i++) { s += a * value2(seed, x * f, y * f); w += a; a *= .5; f *= 2.03; }
  return s / w;
}
export async function sha256Hex(bytes) {
  const d = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(d), x => x.toString(16).padStart(2, '0')).join('');
}
