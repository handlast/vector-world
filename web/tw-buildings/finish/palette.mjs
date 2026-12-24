// Role -> material semantic. Roles come from the real composed members (layout.mjs `role`),
// never from guessing a colour. Semantic ids mirror the GLSL constants in shaders.mjs.
export const SEM = {
  PLASTER: 0, STONE: 1, WOOD: 2, TILE: 3, TRIM: 4, SHUTTER: 5, METAL: 6, EARTH: 7, PAVE: 8,
  WATER: 9, DRESSED: 10, CAP: 11, RAIL: 12, LANTERN: 13,
};
// Roles of layout.mjs + the extra finishing roles added by geometry.mjs / env.mjs.
export const ROLE_SEM = {
  plaster: SEM.PLASTER, stone: SEM.STONE, wood: SEM.WOOD, roof: SEM.TILE, tile: SEM.TILE, trim: SEM.TRIM,
  fascia: SEM.TRIM, shutter: SEM.SHUTTER, shutterRail: SEM.RAIL, metal: SEM.METAL, earth: SEM.EARTH,
  pave: SEM.PAVE, water: SEM.WATER, sill: SEM.DRESSED, base: SEM.DRESSED, cap: SEM.CAP, lantern: SEM.LANTERN,
  post: SEM.WOOD, step: SEM.PAVE,
};
// Finishing roles need a colour; the base colour table lives in layout.mjs (`pal`) and is untouched.
export const EXTRA_COLOR = { tile: 0xa85942, fascia: 0x5d4636, metal: 0x454d52, lantern: 0xffcf86, post: 0x72503a, step: 0x9b9080 };

const toLin = (c) => Math.pow(c / 255, 2.2);
export function hexToLinear(hex) { return [toLin((hex >> 16) & 255), toLin((hex >> 8) & 255), toLin(hex & 255)]; }
const lum = (c) => .2126 * c[0] + .7152 * c[1] + .0722 * c[2];

// Palette lock: every role albedo is the REAL part colour pulled gently toward a shared house key tint
// (mean of the actual wall/trim colours in this building) and calibrated to physical linear reflectance
// ceilings so warm sunlit surfaces retain chroma under filmic tone mapping instead of bleaching white.
const SAT = { plaster: .92, stone: .86, wood: .92, roof: .98, tile: .98, trim: .90, fascia: .92, shutter: .86, shutterRail: .84, metal: .55, earth: .96, pave: .82, water: 1, sill: .88, base: .85, cap: .98, lantern: 1, post: .90, step: .84 };
const KEY = { plaster: .05, stone: .10, wood: .10, roof: .05, tile: .05, trim: .10, fascia: .12, shutter: .07, shutterRail: .08, metal: .12, earth: .04, pave: .10, water: 0, sill: .07, base: .10, cap: .05, lantern: 0, post: .10, step: .10 };
const GAIN = { plaster: .82, stone: .78, wood: .86, roof: .84, tile: .84, trim: .82, fascia: .84, shutter: .84, shutterRail: .82, metal: .72, earth: .78, pave: .66, water: 1.0, sill: .76, base: .78, cap: .84, lantern: 1.0, post: .86, step: .74 };

export function houseKey(parts) {
  let acc = [0, 0, 0], n = 0;
  for (const p of parts) if (p.role === 'plaster' || p.role === 'trim' || p.role === 'stone' || p.role === 'wood') { const c = hexToLinear(p.color); acc = acc.map((v, i) => v + c[i]); n++; }
  const m = acc.map(v => v / Math.max(1, n)), y = lum(m) || .2;
  return m.map(v => v / y);   // unit-luminance chromaticity of the house
}
export function albedoFor(role, hex, key) {
  const c = hexToLinear(hex), y = lum(c), s = SAT[role] ?? .9, k = KEY[role] ?? .08, g = GAIN[role] ?? .82;
  let o = c.map(v => y + (v - y) * s);
  o = o.map((v, i) => (v * (1 - k) + key[i] * y * k) * g);
  return o.map(v => Math.min(.72, Math.max(.012, v)));
}
