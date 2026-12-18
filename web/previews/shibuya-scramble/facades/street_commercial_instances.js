// Per-building instance configs for the reusable `street-commercial` template.
// Building-specific signage, entrance anchors, roof profiles, and material/proportion
// overrides live strictly here — never hardcoded in the shared shader.

import {buildStreetCommercialProfile} from "./street_commercial_template.js";

export const EKIMAE_MAIN_SOURCE_KEY = "shibuya2025:-57.64:33.12";
export const NISHIMURA_CORNER_SOURCE_KEY = "shibuya2025:-55.62:-38.55";

/**
 * Shoelace area (m²) of a building's outer footprint ring.
 * Used to distinguish the main Ekimae block (Part idx=9, 962.0 m²) from the adjacent
 * 3-story sliver (Part idx=10, 59.1 m²) that shares the same `source_key`.
 */
export function computeRingAreaM2(rings) {
  const outer = Array.isArray(rings) ? rings[0] : null;
  if (!Array.isArray(outer) || outer.length < 3) return 0;
  let sum = 0;
  for (let i = 0; i < outer.length; i += 1) {
    const [x1, z1] = outer[i];
    const [x2, z2] = outer[(i + 1) % outer.length];
    sum += x1 * z2 - x2 * z1;
  }
  return Math.abs(sum) * 0.5;
}

export const STREET_COMMERCIAL_INSTANCES = Object.freeze([
  // 1. 渋谷駅前ビル 主楼 (Part idx=9 only; excludes adjacent sliver Part idx=10)
  // Public references (URLs only, no photos committed):
  // - OSM way/60739635 (9F RC, 1961), PLATEAU height 35.1m
  // - L'Occitane SHIBUYA TOKYO 1F–3F podium & 2024 renewal:
  //   https://prtimes.jp/main/html/rd/p/000000467.000011965.html
  //   https://www.e-architect.com/tokyo/loccitane-shibuya-in-suginami-city-japan
  // - 4F–9F office tower profile: https://www.chintai-jimusho.com/building/46177/
  Object.freeze({
    id: "ekimae-main-part9",
    name: "渋谷駅前ビル（主楼 Part idx=9）",
    source_key: EKIMAE_MAIN_SOURCE_KEY,
    role: "pilot",
    partFilter: Object.freeze({
      minAreaM2: 200, // Part idx=9 is 962.0 m²; adjacent Part idx=10 is 59.1 m² -> excluded
    }),
    accuracyNote: "轮廓与顶高 35.1m 来自 PLATEAU；1F–3F 裙房高 11.5m、上部 4F–9F 层高与窗带比例按公开街景与调研稿 EK-W1-GLZ-01/EK-W1-WIN-01 标为近似。",
    params: Object.freeze({
      // 1F–3F warm sunlit retail podium (L'Occitane 1F–3F glass bays)
      podiumHeight: 11.5,          // APPROXIMATE (survey EK-W1-GLZ-01: 10.5–12.5m)
      podiumPitch: 3.83,           // APPROXIMATE (3 retail levels)
      podiumBay: 3.55,             // APPROXIMATE wide panoramic retail glazing bays
      podiumGlassRatio: 0.80,
      podiumGlassHeightRatio: 0.76,
      podiumWall: 42,              // ceramic_2
      podiumGlass: 99,             // cafe_warm_interior
      podiumColor: 0xd8bd82,       // warm ochre-sand podium frame/spandrel
      podiumGlassTint: 0x6f5732,   // warm lit retail/café interior glazing
      // Clear podium-to-office divider cornice
      dividerHeight: 0.70,         // APPROXIMATE strong horizontal cornice belt
      dividerColor: 0x4f4942,
      trim: 24,                    // structural_steel
      // 4F–9F cooler light-gray RC office window bands (6 levels)
      upperPitch: 3.85,            // APPROXIMATE ((35.1 - 11.5) / 6 ≈ 3.93m incl. parapet)
      upperBay: 2.55,
      windowWidthRatio: 0.64,
      windowHeightRatio: 0.54,
      wall: 2,                     // concrete_panel
      glass: 8,                    // curtain_glass_a
      roof: 5,                     // roof_concrete
      color: 0xaeb4b8,             // cooler 1961 light-gray RC wall
      accent: 0x767d82,
      // Ekimae-specific NE corner flagship entrance, 1F fascia band, and roof parapet
      entryAnchor: Object.freeze({
        worldPos: Object.freeze([-46.68, 16.05]), // midpoint of EKIMAE-W1-CORNER-NE chamfer
        widthM: 6.4,               // APPROXIMATE
        heightM: 3.9,              // APPROXIMATE
        color: 0xf2cd74,
        materialId: 23,            // lit_storefront
        frontNormalXZ: Object.freeze([0.79, -0.61]),
        normalThreshold: 0.55,
      }),
      signageBand: Object.freeze({
        yRange: Object.freeze([3.65, 4.35]), // APPROXIMATE 1F–2F retail lintel fascia
        color: 0xdca83b,
        materialId: 67,            // acrylic_lightbox
        frontNormalXZ: Object.freeze([0.78, -0.62]),
        normalThreshold: 0.20,
      }),
      roofProfile: Object.freeze({
        parapetHeight: 1.25,       // APPROXIMATE 9F roof parapet crown
        capColor: 0x7c8389,
      }),
    }),
  }),

  // 2. Validation building (config-only reuse after freezing template; ZERO shader edits)
  // 渋谷西村總本店（西村ビル）＋大盛堂書店 沿街商办合块 (Part idx=16, 宇田川町22-1/22-2)
  // Aspect ratio contrast: squat wide 6F block (31.4 × 33.8 m, h=24.1m, H/W≈0.77) vs.
  // tall 9F Ekimae corner tower (h=35.1m, corner H/W≈1.42).
  // Public references (URLs only, no photos committed):
  // - OSM way/136690966 (6F), PLATEAU height 24.1m
  // - 渋谷道玄坂公式サイト (1F 渋谷西村フルーツ / 2F フルーツパーラー / 4F クリニック / 5F 事務所):
  //   https://shibuyadogenzaka.com/?p=504
  // - オフィスナビ 渋谷西村總本店（西村）ビル: https://www.office-navi.jp/building/02048697/
  // - 大盛堂書店 店舗情報: https://taiseido.co.jp/information.html
  Object.freeze({
    id: "nishimura-taiseido-part16",
    name: "渋谷西村・大盛堂沿街商办楼（宇田川町22-1/22-2，Part idx=16）",
    source_key: NISHIMURA_CORNER_SOURCE_KEY,
    role: "validation",
    partFilter: Object.freeze({
      minAreaM2: 200, // Part idx=16 is 662.0 m²
    }),
    accuracyNote: "轮廓与顶高 24.1m 来自 PLATEAU；1F–2F 商业裙房高 7.6m、3F–6F 上部窗带节奏与入口位置按公开商户楼层资料标为近似。",
    params: Object.freeze({
      // 1F–2F darker-framed wide-bay retail/parlor podium (shorter 2-story podium)
      podiumHeight: 7.6,           // APPROXIMATE (1F–2F retail & fruits parlor)
      podiumPitch: 3.80,           // APPROXIMATE (2 retail levels)
      podiumBay: 4.50,             // wider street-facing storefront bays
      podiumGlassRatio: 0.76,
      podiumGlassHeightRatio: 0.74,
      podiumWall: 24,              // structural_steel (darker anodized retail frame)
      podiumGlass: 23,             // lit_storefront
      podiumColor: 0x564e48,       // dark bronze-charcoal podium mullions/spandrels
      podiumGlassTint: 0x4b5c62,   // cooler bright storefront display glazing
      // Crisp lower divider cornice
      dividerHeight: 0.58,         // APPROXIMATE
      dividerColor: 0x3a3430,
      trim: 27,                    // aluminum_a
      // 3F–6F warm stone-beige upper office/clinic bands (4 levels, wider bays)
      upperPitch: 4.02,            // APPROXIMATE ((24.1 - 7.6) / 4 ≈ 4.12m incl. parapet)
      upperBay: 3.35,              // notably wider office bays than Ekimae (2.55m)
      windowWidthRatio: 0.72,      // wider horizontal ribbon-like window opening
      windowHeightRatio: 0.58,
      wall: 42,                    // ceramic_2
      glass: 9,                    // curtain_glass_b
      roof: 5,                     // roof_concrete
      color: 0xc5b8a4,             // warm limestone/ceramic upper body
      accent: 0x8f8272,
      // Building-2-specific SE Scramble/Center-gai corner entrance, burgundy fascia & low parapet
      entryAnchor: Object.freeze({
        worldPos: Object.freeze([-44.5, -24.5]), // SE Scramble / Center-gai corner
        widthM: 8.4,               // APPROXIMATE
        heightM: 3.7,              // APPROXIMATE
        color: 0xe6d4b3,
        materialId: 23,            // lit_storefront
        frontNormalXZ: Object.freeze([0.55, 0.83]),
        normalThreshold: 0.25,
      }),
      signageBand: Object.freeze({
        yRange: Object.freeze([3.50, 4.18]), // APPROXIMATE 1F–2F signboard lintel
        color: 0xb24a3c,           // deep crimson-terracotta commercial fascia
        materialId: 67,            // acrylic_lightbox
        frontNormalXZ: Object.freeze([0.58, 0.81]),
        normalThreshold: 0.15,
      }),
      roofProfile: Object.freeze({
        parapetHeight: 0.85,       // APPROXIMATE lower flat roof parapet
        capColor: 0x998e7e,
      }),
    }),
  }),
]);

function matchesPartFilter(building, partFilter, partIndex) {
  if (!partFilter) return true;
  if (Number.isInteger(partFilter.partIndex) && partIndex !== partFilter.partIndex) {
    return false;
  }
  const area = computeRingAreaM2(building?.rings);
  if (Number.isFinite(partFilter.minAreaM2) && area < partFilter.minAreaM2) {
    return false;
  }
  if (Number.isFinite(partFilter.maxAreaM2) && area > partFilter.maxAreaM2) {
    return false;
  }
  return true;
}

/**
 * Resolves a building part to its configured `street-commercial` instance profile,
 * or returns `null` when the part is excluded or not registered.
 */
export function resolveStreetCommercialInstance(building, partIndex = -1) {
  if (!building || !building.source_key) return null;
  const entry = STREET_COMMERCIAL_INSTANCES.find(
    (item) => item.source_key === building.source_key && matchesPartFilter(building, item.partFilter, partIndex),
  );
  return entry ? buildStreetCommercialProfile(entry) : null;
}

/**
 * Returns true when a building part shares a `street-commercial` instance's `source_key`
 * (such as the 59.1 m² adjacent sliver Part idx=10) but is intentionally excluded by `partFilter`,
 * preventing fallback to legacy `facadeProfileFor(source_key)` cross-contamination.
 */
export function isExcludedStreetCommercialPart(building, partIndex = -1) {
  if (!building || !building.source_key) return false;
  const hasSameKey = STREET_COMMERCIAL_INSTANCES.some((item) => item.source_key === building.source_key);
  if (!hasSameKey) return false;
  return resolveStreetCommercialInstance(building, partIndex) === null;
}
