// Urban architectural semantic materials & calibrated linear albedos.
// Reuses hexToLinear and reflectance-ceiling discipline from ../finish/palette.mjs.
import { hexToLinear } from '../finish/palette.mjs';

export const CITY_SEM = {
  CONCRETE: 0,
  CLADDING: 1,
  METAL: 2,
  GLASS: 3,
  SPANDREL: 4,
  ASPHALT: 5,
  SIDEWALK: 6,
  TACTILE: 7,
  PAINT: 8,
  AWNING: 9,
  SIGN_EMIS: 10,
  LAMP_EMIS: 11,
  ROOF_MEMBRANE: 12,
  WOOD_ACCENT: 13,
  BARK: 14,
  VEHICLE_BODY: 15,
};

export const CITY_ROLE_SEM = {
  concrete: CITY_SEM.CONCRETE,
  precast: CITY_SEM.CONCRETE,
  parapet: CITY_SEM.CONCRETE,
  cladding: CITY_SEM.CLADDING,
  tile: CITY_SEM.CLADDING,
  stone: CITY_SEM.CLADDING,
  metal: CITY_SEM.METAL,
  mullion: CITY_SEM.METAL,
  railing: CITY_SEM.METAL,
  hvac: CITY_SEM.METAL,
  frame: CITY_SEM.METAL,
  glass: CITY_SEM.GLASS,
  storefront: CITY_SEM.GLASS,
  spandrel: CITY_SEM.SPANDREL,
  asphalt: CITY_SEM.ASPHALT,
  sidewalk: CITY_SEM.SIDEWALK,
  curb: CITY_SEM.SIDEWALK,
  tactile: CITY_SEM.TACTILE,
  paint: CITY_SEM.PAINT,
  awning: CITY_SEM.AWNING,
  sign: CITY_SEM.SIGN_EMIS,
  beacon: CITY_SEM.LAMP_EMIS,
  lamp: CITY_SEM.LAMP_EMIS,
  vending_face: CITY_SEM.SIGN_EMIS,
  roof: CITY_SEM.ROOF_MEMBRANE,
  wood: CITY_SEM.WOOD_ACCENT,
  bark: CITY_SEM.BARK,
  vehicle: CITY_SEM.VEHICLE_BODY,
};

const lum = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];

const SAT = {
  concrete: 0.78, precast: 0.80, parapet: 0.78,
  cladding: 0.88, tile: 0.90, stone: 0.84,
  metal: 0.65, mullion: 0.60, railing: 0.65, hvac: 0.60, frame: 0.68,
  glass: 0.86, storefront: 0.86, spandrel: 0.82,
  asphalt: 0.60, sidewalk: 0.72, curb: 0.74, tactile: 0.96, paint: 0.90,
  awning: 0.92, sign: 0.98, beacon: 1.0, lamp: 1.0, vending_face: 0.96,
  roof: 0.72, wood: 0.90, bark: 0.85, vehicle: 0.92,
};

const KEY_PULL = {
  concrete: 0.08, precast: 0.08, parapet: 0.10,
  cladding: 0.06, tile: 0.06, stone: 0.08,
  metal: 0.08, mullion: 0.06, railing: 0.06, hvac: 0.05, frame: 0.08,
  glass: 0.04, storefront: 0.04, spandrel: 0.06,
  asphalt: 0.0, sidewalk: 0.02, curb: 0.02, tactile: 0.0, paint: 0.0,
  awning: 0.04, sign: 0.0, beacon: 0.0, lamp: 0.0, vending_face: 0.0,
  roof: 0.06, wood: 0.06, bark: 0.0, vehicle: 0.0,
};

const GAIN = {
  concrete: 0.76, precast: 0.78, parapet: 0.74,
  cladding: 0.80, tile: 0.80, stone: 0.78,
  metal: 0.74, mullion: 0.70, railing: 0.72, hvac: 0.74, frame: 0.72,
  glass: 0.72, storefront: 0.74, spandrel: 0.68,
  asphalt: 0.56, sidewalk: 0.72, curb: 0.70, tactile: 0.88, paint: 0.88,
  awning: 0.82, sign: 0.92, beacon: 1.0, lamp: 1.0, vending_face: 0.90,
  roof: 0.68, wood: 0.80, bark: 0.74, vehicle: 0.84,
};

export function isEmissiveRole(role) {
  const s = CITY_ROLE_SEM[role];
  return s === CITY_SEM.SIGN_EMIS || s === CITY_SEM.LAMP_EMIS;
}

export function buildingKey(hexColors) {
  let acc = [0, 0, 0], n = 0;
  for (const hex of hexColors) {
    const c = hexToLinear(hex);
    acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2];
    n++;
  }
  if (!n) return [1, 1, 1];
  const m = acc.map(v => v / n);
  const y = lum(m) || 0.2;
  return m.map(v => v / y);
}

export function urbanAlbedoFor(role, hex, key = [1, 1, 1]) {
  const c = hexToLinear(hex);
  const y = lum(c);
  const s = SAT[role] ?? 0.85;
  const k = KEY_PULL[role] ?? 0.06;
  const g = GAIN[role] ?? 0.78;
  const maxC = isEmissiveRole(role) ? 0.96 : 0.74;
  let o = c.map(v => y + (v - y) * s);
  o = o.map((v, i) => (v * (1 - k) + key[i] * y * k) * g);
  return o.map(v => Math.min(maxC, Math.max(0.012, v)));
}

// Curated modern Tokyo district palettes (concrete, ceramic tiles, anodized aluminum, glazing, restrained neon accents)
export const TOKYO_PALETTES = {
  office: [
    { wall: 0xc2c7cc, spandrel: 0x2c3642, metal: 0x3b434d, glass: 0x324b60, lobby: 0x8e9296, roof: 0x676d72, sign: 0x62b8e8 },
    { wall: 0xd0ccc4, spandrel: 0x353b42, metal: 0x45494e, glass: 0x364d5e, lobby: 0x7e7a74, roof: 0x6b6f73, sign: 0xeeb868 },
    { wall: 0xaab2ba, spandrel: 0x26313d, metal: 0x2e363f, glass: 0x2d4458, lobby: 0x6b727a, roof: 0x5f666d, sign: 0x78cde0 },
  ],
  curtain_wall: [
    { wall: 0x283645, spandrel: 0x1d2936, metal: 0x6d7885, glass: 0x2f5370, lobby: 0x48525e, roof: 0x525b64, sign: 0x5ec8f2 },
    { wall: 0x2d333b, spandrel: 0x20262e, metal: 0x8a929c, glass: 0x364f63, lobby: 0x555c66, roof: 0x545960, sign: 0x7ce0d8 },
    { wall: 0x343138, spandrel: 0x24222b, metal: 0x7c746e, glass: 0x3c4d5e, lobby: 0x5c5854, roof: 0x585c62, sign: 0xf0be78 },
  ],
  mansion: [
    { wall: 0xd6cfc4, spandrel: 0x9b9288, metal: 0x45494f, glass: 0x394b58, lobby: 0x7a6554, roof: 0x6b6f72, sign: 0xf2c98a },
    { wall: 0xc9b8a8, spandrel: 0x8d7d70, metal: 0x3f434a, glass: 0x3c4b56, lobby: 0x6e5b4d, roof: 0x666a6e, sign: 0xeab97d },
    { wall: 0xc6c8c4, spandrel: 0x7e8386, metal: 0x4b5158, glass: 0x374c5c, lobby: 0x7a7066, roof: 0x64686d, sign: 0xf4cf94 },
  ],
  shopfront: [
    { wall: 0xc8c2b8, spandrel: 0x4b4744, metal: 0x353940, glass: 0x3a4e5c, lobby: 0x564e48, roof: 0x64686b, sign: 0xf06b4e, awning: 0x9e342d },
    { wall: 0xbac0c4, spandrel: 0x3a4048, metal: 0x30363e, glass: 0x354d5e, lobby: 0x484d54, roof: 0x5f6468, sign: 0x46c4d8, awning: 0x28546e },
    { wall: 0xd1c7b4, spandrel: 0x544a40, metal: 0x3b3836, glass: 0x3d4d58, lobby: 0x62564a, roof: 0x686b6e, sign: 0xf2b144, awning: 0x3b5c42 },
  ],
  department: [
    { wall: 0xd4cfc7, spandrel: 0x2d343e, metal: 0x4a4642, glass: 0x324c60, lobby: 0x948b80, roof: 0x63676c, sign: 0xf27a54 },
    { wall: 0xc2c6cc, spandrel: 0x27313d, metal: 0x3d444e, glass: 0x2f4d66, lobby: 0x767c84, roof: 0x5d636a, sign: 0x4ec4e8 },
  ],
};

export const TOKYO_SIGN_ACCENTS = [
  0xf26444, // vermilion izakaya / Shibuya red-orange
  0x48c8e6, // Tokyo cyan-blue signage
  0xf4bc4e, // warm amber / gold fascia
  0xe8648c, // restrained sakura-magenta accent
  0x64d6a8, // pharmacy / konbini mint-teal
  0xebedf0, // crisp backlit white box sign
];
