/**
 * Standardized 8-tier 2x geometric voxel scale ladder (0.02 m -> 2.56 m).
 * Mirrors `engine/voxel_scale_tiers.py` exactly so backend and frontend share
 * one consistent octree-aligned scale progression from character micro-pixels
 * (T0: 2 cm) to standard building blocks (T6: 1.28 m) and mega slabs (T7: 2.56 m).
 */

export const VOXEL_SCALE_TIERS = Object.freeze([
  Object.freeze({ tier: 0, name: "micro_pixel", size: 0.02 }),
  Object.freeze({ tier: 1, name: "actor_fine",  size: 0.04 }),
  Object.freeze({ tier: 2, name: "actor_std",   size: 0.08 }),
  Object.freeze({ tier: 3, name: "prop_fine",   size: 0.16 }),
  Object.freeze({ tier: 4, name: "prop_std",    size: 0.32 }),
  Object.freeze({ tier: 5, name: "arch_fine",   size: 0.64 }),
  Object.freeze({ tier: 6, name: "arch_std",    size: 1.28 }),
  Object.freeze({ tier: 7, name: "mega_block",  size: 2.56 }),
]);

export const MIN_VOXEL_TIER = 0;
export const MAX_VOXEL_TIER = VOXEL_SCALE_TIERS.length - 1;

function clampTier(tier) {
  return Math.max(MIN_VOXEL_TIER, Math.min(MAX_VOXEL_TIER, Math.trunc(Number(tier) || 0)));
}

export function tierSize(tier) {
  return VOXEL_SCALE_TIERS[clampTier(tier)].size;
}

export function nearestTier(sizeMeters) {
  const s = Math.max(1e-4, Number(sizeMeters) || 0.02);
  const raw = Math.round(Math.log2(s / VOXEL_SCALE_TIERS[0].size));
  return Math.max(MIN_VOXEL_TIER, Math.min(MAX_VOXEL_TIER, raw));
}

export function pickSteppedSize(randomUnit, minTier = 1, maxTier = 4) {
  const lo = clampTier(minTier);
  const hi = Math.max(lo, clampTier(maxTier));
  const span = hi - lo + 1;
  const u = Math.max(0, Math.min(1 - Number.EPSILON, Number(randomUnit) || 0));
  return VOXEL_SCALE_TIERS[lo + Math.floor(u * span)].size;
}
