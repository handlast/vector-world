// Unified Tokyo urban district coordinate system & 30-building 4-block subdivision.
// Single world-meter coordinate frame (Y up, road surface y=0, sidewalk top y=0.16).
// Lots are ordered outward from the central intersection so count=1 / 10 / 30 slices are
// strictly nested from the same camera viewpoint.
import { hash32, mulberry32 } from '../finish/rng.mjs';
import { checkArt } from './art.mjs';

export const ROAD_Y = 0.0;
export const SIDEWALK_H = 0.16;

// Continuous Tokyo intersection dimensions (world meters)
export const DISTRICT = {
  // Main 4-lane avenue along Z axis (left-hand Tokyo traffic)
  aveRoadHalfW: 7.0,     // 14m roadway (-7..+7)
  aveWalkW: 4.0,         // 4m sidewalks (-11..-7 and +7..+11)
  aveOuterX: 11.0,

  // Cross 2-lane commercial street along X axis
  crossRoadHalfW: 5.5,   // 11m roadway (-5.5..+5.5)
  crossWalkW: 3.5,       // 3.5m sidewalks (-9..-5.5 and +5.5..+9)
  crossOuterZ: 9.0,

  // Outer perimeter streets framing the 4 city blocks (continuous grid, no rural island)
  blockOuterX: 54.0,
  blockOuterZ: 48.0,
  outerStreetW: 9.0,
  extendReach: 130.0,
};

export const ARCHETYPES = ['department', 'curtain_wall', 'office', 'shopfront', 'mansion'];

// Parametric lot templates across 4 urban blocks (NE, NW, SE, SW): 30 contiguous lots total.
// Coordinates are exact world-meter footprints inside each block's sidewalk boundary, with
// realistic Tokyo seismic alleys (0.8m–1.4m gaps) between adjacent buildings.
// `frontYaw`: 0 -> +Z, Math.PI -> -Z, Math.PI/2 -> +X, -Math.PI/2 -> -X
// (matches prism local +z = [sin(yaw), 0, cos(yaw)] facing outward toward the street!)
const FACE = {
  POS_Z: 0,
  NEG_Z: Math.PI,
  POS_X: Math.PI * 0.5,
  NEG_X: -Math.PI * 0.5,
};

// Block definitions:
// NW: x in [-54, -11], z in [-48, -9]  (8 lots)
// NE: x in [+11, +54], z in [-48, -9]  (8 lots)
// SW: x in [-54, -11], z in [+9, +48]  (7 lots)
// SE: x in [+11, +54], z in [+9, +48]  (7 lots)
const RAW_LOTS = [
  // ---- Priority 1..10: Central Shibuya/Ginza-style intersection & immediate avenue frontage ----
  // 0: Hero NW intersection corner (framed dead-center by hero camera from +X,+Z looking toward -X,-Z!)
  { id: 'nw_01', block: 'NW', priority: 1, x0: -28.0, x1: -11.4, z0: -25.0, z1: -9.4, frontYaw: FACE.POS_X, cornerYaw: FACE.POS_Z, rolePool: ['department', 'curtain_wall'], zone: 'corner' },
  // 1: NE intersection corner
  { id: 'ne_01', block: 'NE', priority: 2, x0: 11.4, x1: 27.6, z0: -24.5, z1: -9.4, frontYaw: FACE.NEG_X, cornerYaw: FACE.POS_Z, rolePool: ['curtain_wall', 'department', 'office'], zone: 'corner' },
  // 2: SW intersection corner
  { id: 'sw_01', block: 'SW', priority: 3, x0: -27.5, x1: -11.4, z0: 9.4, z1: 24.8, frontYaw: FACE.POS_X, cornerYaw: FACE.NEG_Z, rolePool: ['curtain_wall', 'office', 'department'], zone: 'corner' },
  // 3: SE intersection corner
  { id: 'se_01', block: 'SE', priority: 4, x0: 11.4, x1: 26.8, z0: 9.4, z1: 23.6, frontYaw: FACE.NEG_X, cornerYaw: FACE.NEG_Z, rolePool: ['office', 'curtain_wall'], zone: 'corner' },

  // 4: NW avenue frontage north of corner (office / curtain wall)
  { id: 'nw_02', block: 'NW', priority: 5, x0: -26.5, x1: -11.4, z0: -38.8, z1: -26.2, frontYaw: FACE.POS_X, cornerYaw: null, rolePool: ['office', 'curtain_wall'], zone: 'avenue' },
  // 5: NW cross-street frontage west of corner (iconic narrow Tokyo shopfront / zakkyo-biru)
  { id: 'nw_03', block: 'NW', priority: 6, x0: -37.2, x1: -29.2, z0: -22.2, z1: -9.4, frontYaw: FACE.POS_Z, cornerYaw: null, rolePool: ['shopfront'], zone: 'commercial' },
  // 6: NE avenue frontage north of corner
  { id: 'ne_02', block: 'NE', priority: 7, x0: 11.4, x1: 26.8, z0: -38.2, z1: -25.7, frontYaw: FACE.NEG_X, cornerYaw: null, rolePool: ['office', 'curtain_wall'], zone: 'avenue' },
  // 7: NE cross-street frontage east of corner (shopfront)
  { id: 'ne_03', block: 'NE', priority: 8, x0: 28.8, x1: 37.6, z0: -22.0, z1: -9.4, frontYaw: FACE.POS_Z, cornerYaw: null, rolePool: ['shopfront'], zone: 'commercial' },
  // 8: NW side-street residential mansion visible behind corner
  { id: 'nw_04', block: 'NW', priority: 9, x0: -49.6, x1: -38.4, z0: -23.5, z1: -9.4, frontYaw: FACE.POS_Z, cornerYaw: null, rolePool: ['mansion'], zone: 'residential' },
  // 9: SW cross-street shopfront
  { id: 'sw_02', block: 'SW', priority: 10, x0: -37.4, x1: -28.7, z0: 9.4, z1: 22.0, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['shopfront'], zone: 'commercial' },

  // ---- Priority 11..20: Mid-corridor density along avenue & cross street ----
  { id: 'ne_04', block: 'NE', priority: 11, x0: 38.8, x1: 50.8, z0: -23.0, z1: -9.4, frontYaw: FACE.POS_Z, cornerYaw: null, rolePool: ['mansion', 'office'], zone: 'residential' },
  { id: 'nw_05', block: 'NW', priority: 12, x0: -25.8, x1: -11.4, z0: -47.6, z1: -40.0, frontYaw: FACE.POS_X, cornerYaw: FACE.NEG_Z, rolePool: ['shopfront', 'office'], zone: 'avenue' },
  { id: 'ne_05', block: 'NE', priority: 13, x0: 11.4, x1: 25.4, z0: -47.6, z1: -39.4, frontYaw: FACE.NEG_X, cornerYaw: FACE.NEG_Z, rolePool: ['shopfront', 'office'], zone: 'avenue' },
  { id: 'sw_03', block: 'SW', priority: 14, x0: -26.2, x1: -11.4, z0: 26.0, z1: 38.2, frontYaw: FACE.POS_X, cornerYaw: null, rolePool: ['office', 'curtain_wall'], zone: 'avenue' },
  { id: 'se_02', block: 'SE', priority: 15, x0: 11.4, x1: 25.8, z0: 24.8, z1: 37.6, frontYaw: FACE.NEG_X, cornerYaw: null, rolePool: ['shopfront', 'office'], zone: 'avenue' },
  { id: 'se_03', block: 'SE', priority: 16, x0: 28.0, x1: 37.2, z0: 9.4, z1: 22.4, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['shopfront'], zone: 'commercial' },
  { id: 'nw_06', block: 'NW', priority: 17, x0: -38.8, x1: -29.0, z0: -37.2, z1: -26.0, frontYaw: FACE.POS_Z, cornerYaw: null, rolePool: ['mansion', 'office'], zone: 'inner' },
  { id: 'ne_06', block: 'NE', priority: 18, x0: 28.8, x1: 39.2, z0: -37.0, z1: -25.6, frontYaw: FACE.POS_Z, cornerYaw: null, rolePool: ['mansion', 'curtain_wall'], zone: 'inner' },
  { id: 'sw_04', block: 'SW', priority: 19, x0: -50.2, x1: -38.6, z0: 9.4, z1: 23.2, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['mansion', 'department'], zone: 'residential' },
  { id: 'se_04', block: 'SE', priority: 20, x0: 38.4, x1: 51.0, z0: 9.4, z1: 23.4, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['mansion', 'office'], zone: 'residential' },

  // ---- Priority 21..30: Deep block skyline & outer urban ring ----
  { id: 'nw_07', block: 'NW', priority: 21, x0: -52.6, x1: -40.2, z0: -38.0, z1: -25.0, frontYaw: FACE.NEG_X, cornerYaw: null, rolePool: ['office', 'mansion'], zone: 'outer' },
  { id: 'nw_08', block: 'NW', priority: 22, x0: -49.5, x1: -28.0, z0: -47.6, z1: -39.0, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['mansion', 'office', 'department'], zone: 'outer' },
  { id: 'ne_07', block: 'NE', priority: 23, x0: 40.4, x1: 52.8, z0: -38.0, z1: -24.8, frontYaw: FACE.POS_X, cornerYaw: null, rolePool: ['office', 'mansion'], zone: 'outer' },
  { id: 'ne_08', block: 'NE', priority: 24, x0: 28.0, x1: 49.4, z0: -47.6, z1: -39.2, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['department', 'mansion', 'office'], zone: 'outer' },
  { id: 'sw_05', block: 'SW', priority: 25, x0: -25.6, x1: -11.4, z0: 39.4, z1: 47.6, frontYaw: FACE.POS_X, cornerYaw: FACE.POS_Z, rolePool: ['shopfront', 'mansion'], zone: 'avenue' },
  { id: 'sw_06', block: 'SW', priority: 26, x0: -39.0, x1: -28.7, z0: 25.8, z1: 37.8, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['mansion', 'office'], zone: 'inner' },
  { id: 'sw_07', block: 'SW', priority: 27, x0: -52.4, x1: -40.2, z0: 25.0, z1: 46.8, frontYaw: FACE.NEG_X, cornerYaw: FACE.POS_Z, rolePool: ['curtain_wall', 'mansion', 'office'], zone: 'outer' },
  { id: 'se_05', block: 'SE', priority: 28, x0: 11.4, x1: 25.6, z0: 38.8, z1: 47.6, frontYaw: FACE.NEG_X, cornerYaw: FACE.POS_Z, rolePool: ['shopfront', 'office'], zone: 'avenue' },
  { id: 'se_06', block: 'SE', priority: 29, x0: 28.0, x1: 39.6, z0: 24.8, z1: 38.2, frontYaw: FACE.NEG_Z, cornerYaw: null, rolePool: ['mansion', 'curtain_wall'], zone: 'inner' },
  { id: 'se_07', block: 'SE', priority: 30, x0: 40.8, x1: 52.8, z0: 25.0, z1: 46.8, frontYaw: FACE.POS_X, cornerYaw: FACE.POS_Z, rolePool: ['office', 'mansion', 'department'], zone: 'outer' },
];

export const MAX_BUILDINGS = RAW_LOTS.length; // 30

// Build deterministic district plan for `seed` and active building `count` (1..30).
// Classify the full plan once per seed, then slice; all 5 archetypes are present at count 10 and above.
export function checkDistrictArt(art, seed, count) {
  checkArt(art);
  if (art !== 'stock' && (!Number.isSafeInteger(seed) || !Number.isInteger(count) || count < 1 || count > MAX_BUILDINGS))
    throw new RangeError('terrace needs a safe integer seed and 1..30 lots');
}

export function planDistrict(seed = 11, count = 30, art = 'stock') {
  checkDistrictArt(art, seed, count);
  const clamped = Math.max(1, Math.min(MAX_BUILDINGS, Math.round(count)));
  const rnd = mulberry32(hash32(`tokyo-district:${seed}`));
  const sorted = [...RAW_LOTS].sort((a, b) => a.priority - b.priority);

  // Assign archetypes deterministically from each lot's urban zoning pool
  const assigned = sorted.map((raw, idx) => {
    const pool = raw.rolePool;
    const pick = pool[Math.floor(rnd() * pool.length)];
    // Subtle seeded footprint inset (0..0.45m) so different seeds also shift building silhouettes
    const insetX = (rnd() * 0.45);
    const insetZ = (rnd() * 0.45);
    const x0 = raw.x0 + (raw.frontYaw === FACE.NEG_X ? 0 : insetX);
    const x1 = raw.x1 - (raw.frontYaw === FACE.POS_X ? 0 : insetX);
    const z0 = raw.z0 + (raw.frontYaw === FACE.NEG_Z ? 0 : insetZ);
    const z1 = raw.z1 - (raw.frontYaw === FACE.POS_Z ? 0 : insetZ);

    const cx = (x0 + x1) * 0.5;
    const cz = (z0 + z1) * 0.5;
    const worldW = x1 - x0;
    const worldD = z1 - z0;
    // Local frame aligned with frontYaw: local +Z is street-facing front, local X is frontage width
    const rot90 = Math.abs(Math.sin(raw.frontYaw)) > 0.5;
    const frontageW = rot90 ? worldD : worldW;
    const lotDepth = rot90 ? worldW : worldD;

    return {
      ...(art === 'stock' ? {} : { art }),
      index: idx,
      id: raw.id,
      block: raw.block,
      priority: raw.priority,
      zone: raw.zone,
      archetype: pick,
      cx,
      cz,
      baseY: SIDEWALK_H,
      x0, x1, z0, z1,
      worldW,
      worldD,
      frontageW,
      lotDepth,
      frontYaw: raw.frontYaw,
      cornerYaw: raw.cornerYaw,
      seed: hash32(`lot:${seed}:${raw.id}:${idx}`),
    };
  });

  // Guarantee all 5 archetypes are present in the first 10 lots (and thus in 10 & 30 counts)
  {
    const windowN = Math.min(assigned.length, 10);
    const present = new Set(assigned.slice(0, windowN).map(l => l.archetype));
    const missing = ARCHETYPES.filter(a => !present.has(a));
    for (const arch of missing) {
      // Prefer replacing a lot whose pool allows it, else a duplicate in the first windowN
      let target = assigned.slice(0, windowN).find((l, i) => {
        const pool = sorted[i].rolePool;
        return pool.includes(arch) && assigned.slice(0, windowN).filter(x => x.archetype === l.archetype).length > 1;
      });
      if (!target) {
        target = assigned.slice(0, windowN).find(l => assigned.slice(0, windowN).filter(x => x.archetype === l.archetype).length > 1);
      }
      if (target) target.archetype = arch;
    }
  }

  const activeLots = assigned.slice(0, clamped);
  const blockIds = ['NW', 'NE', 'SW', 'SE'];
  const bounds = {
    lo: [-DISTRICT.blockOuterX - DISTRICT.outerStreetW, 0, -DISTRICT.blockOuterZ - DISTRICT.outerStreetW],
    hi: [DISTRICT.blockOuterX + DISTRICT.outerStreetW, 68, DISTRICT.blockOuterZ + DISTRICT.outerStreetW],
  };

  const archetypeCounts = {};
  for (const a of ARCHETYPES) archetypeCounts[a] = 0;
  for (const l of activeLots) archetypeCounts[l.archetype] = (archetypeCounts[l.archetype] ?? 0) + 1;

  return {
    seed,
    ...(art === 'stock' ? {} : { art }),
    count: clamped,
    maxCount: MAX_BUILDINGS,
    lots: activeLots,
    allLotsCount: assigned.length,
    blockIds,
    bounds,
    archetypeCounts,
  };
}
