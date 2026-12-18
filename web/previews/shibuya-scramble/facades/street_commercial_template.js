// Reusable "retail podium + office window band" (商铺裙房＋办公窗带) facade template.
// Extends existing `street-commercial` (style = 2) with configurable podium, divider,
// upper office window rhythm, material slots, and optional per-building instance overlays
// (entrance anchor, signage fascia band, roof parapet) without hardcoding any building
// into the shared shader.

export const STREET_COMMERCIAL_STYLE_ID = 2;

export const STREET_COMMERCIAL_TEMPLATE_DEFAULTS = Object.freeze({
  style: STREET_COMMERCIAL_STYLE_ID,
  // Existing 128-material registry slots (engine/shibuya_materials_128.py)
  wall: 2,             // concrete_panel (upper office body)
  trim: 24,            // structural_steel (mullions & divider trim)
  glass: 8,            // curtain_glass_a (upper office glazing)
  roof: 5,             // roof_concrete
  podiumWall: 42,      // ceramic_2 (lower retail frame/spandrel)
  podiumGlass: 99,     // cafe_warm_interior (lower retail storefront glass)
  // Upper office tower geometry rhythm (metres / ratios)
  pitch: 3.85,         // upper floor-to-floor height (m)
  bay: 2.6,            // upper window module width (m)
  base: 11.2,          // podium height alias kept in sync with podiumHeight
  podiumHeight: 11.2,  // retail podium height (m)
  podiumPitch: 3.75,   // retail podium floor height (m)
  podiumBay: 3.6,      // retail storefront bay width (m)
  podiumGlassRatio: 0.78,       // horizontal glazing ratio within podiumBay
  podiumGlassHeightRatio: 0.74, // vertical glazing ratio within podiumPitch
  dividerHeight: 0.62,          // horizontal cornice/divider belt thickness (m)
  upperPitch: 3.85,             // upper office floor-to-floor height (m)
  upperBay: 2.6,                // upper office bay width (m)
  windowWidthRatio: 0.64,       // office window width / upperBay
  windowHeightRatio: 0.56,      // office window height / upperPitch
  // Palette
  color: 0xaab0b4,              // upper office wall tint
  accent: 0x6f777d,             // upper trim / reveal accent
  podiumColor: 0xcab082,        // lower retail podium frame/spandrel tint
  podiumGlassTint: 0x5c4b34,    // warm/cool interior storefront glazing tint
  dividerColor: 0x57524b,       // podium-to-office divider belt tint
  // Optional per-building instance overlays (null by default in template)
  entryAnchor: null,
  signageBand: null,
  roofProfile: Object.freeze({
    parapetHeight: 1.0,
    capColor: 0x858b90,
  }),
});

const MATERIAL_SLOT_FIELDS = Object.freeze([
  "wall",
  "trim",
  "glass",
  "roof",
  "podiumWall",
  "podiumGlass",
]);

function assertMaterialId(id, fieldName) {
  if (!Number.isInteger(id) || id < 0 || id >= 128) {
    throw new RangeError(`Invalid material slot for ${fieldName}: ${id} (expected integer 0..127)`);
  }
}

function assertPositive(value, fieldName) {
  if (!Number.isFinite(value) || value <= 0) {
    throw new RangeError(`Expected positive finite number for ${fieldName}, got ${value}`);
  }
}

function assertRatio(value, fieldName, min = 0.15, max = 0.96) {
  if (!Number.isFinite(value) || value < min || value > max) {
    throw new RangeError(`Expected ratio in [${min}, ${max}] for ${fieldName}, got ${value}`);
  }
}

function normalizeVec2(vec, fallback = [0, 1]) {
  const [x, z] = Array.isArray(vec) && vec.length === 2 ? vec : fallback;
  const len = Math.hypot(x, z);
  return len > 1e-5 ? [x / len, z / len] : fallback;
}

export function validateStreetCommercialConfig(config) {
  for (const field of MATERIAL_SLOT_FIELDS) {
    assertMaterialId(config[field], field);
  }
  assertPositive(config.podiumHeight, "podiumHeight");
  assertPositive(config.podiumPitch, "podiumPitch");
  assertPositive(config.podiumBay, "podiumBay");
  assertPositive(config.dividerHeight, "dividerHeight");
  assertPositive(config.upperPitch, "upperPitch");
  assertPositive(config.upperBay, "upperBay");
  assertRatio(config.podiumGlassRatio, "podiumGlassRatio");
  assertRatio(config.podiumGlassHeightRatio, "podiumGlassHeightRatio");
  assertRatio(config.windowWidthRatio, "windowWidthRatio");
  assertRatio(config.windowHeightRatio, "windowHeightRatio");

  if (config.entryAnchor) {
    assertPositive(config.entryAnchor.widthM, "entryAnchor.widthM");
    assertPositive(config.entryAnchor.heightM, "entryAnchor.heightM");
    assertMaterialId(config.entryAnchor.materialId, "entryAnchor.materialId");
    if (!Array.isArray(config.entryAnchor.worldPos) || config.entryAnchor.worldPos.length !== 2) {
      throw new TypeError("entryAnchor.worldPos must be [x, z]");
    }
  }
  if (config.signageBand) {
    const [y0, y1] = config.signageBand.yRange || [];
    if (!Number.isFinite(y0) || !Number.isFinite(y1) || y1 <= y0) {
      throw new RangeError("signageBand.yRange must be [y0, y1] with y1 > y0");
    }
    assertMaterialId(config.signageBand.materialId, "signageBand.materialId");
  }
  if (config.roofProfile) {
    assertPositive(config.roofProfile.parapetHeight, "roofProfile.parapetHeight");
  }
}

/**
 * Merges a per-building instance config onto the frozen `street-commercial` template
 * and returns a profile object compatible with `facadeShaderMaterial`.
 */
export function buildStreetCommercialProfile(instanceConfig = {}) {
  const params = instanceConfig.params || instanceConfig;
  const podiumHeight = params.podiumHeight ?? STREET_COMMERCIAL_TEMPLATE_DEFAULTS.podiumHeight;
  const upperPitch = params.upperPitch ?? STREET_COMMERCIAL_TEMPLATE_DEFAULTS.upperPitch;
  const upperBay = params.upperBay ?? STREET_COMMERCIAL_TEMPLATE_DEFAULTS.upperBay;

  const entryAnchor = params.entryAnchor
    ? Object.freeze({
        worldPos: Object.freeze([...params.entryAnchor.worldPos]),
        widthM: params.entryAnchor.widthM,
        heightM: params.entryAnchor.heightM,
        color: params.entryAnchor.color ?? 0xf0c878,
        materialId: params.entryAnchor.materialId ?? 23, // lit_storefront
        frontNormalXZ: Object.freeze(normalizeVec2(params.entryAnchor.frontNormalXZ)),
        normalThreshold: params.entryAnchor.normalThreshold ?? 0.35,
      })
    : null;

  const signageBand = params.signageBand
    ? Object.freeze({
        yRange: Object.freeze([...params.signageBand.yRange]),
        color: params.signageBand.color ?? 0xd4a442,
        materialId: params.signageBand.materialId ?? 67, // acrylic_lightbox
        frontNormalXZ: Object.freeze(normalizeVec2(params.signageBand.frontNormalXZ)),
        normalThreshold: params.signageBand.normalThreshold ?? 0.2,
      })
    : null;

  const roofProfile = Object.freeze({
    parapetHeight:
      params.roofProfile?.parapetHeight ?? STREET_COMMERCIAL_TEMPLATE_DEFAULTS.roofProfile.parapetHeight,
    capColor:
      params.roofProfile?.capColor ?? STREET_COMMERCIAL_TEMPLATE_DEFAULTS.roofProfile.capColor,
  });

  const merged = {
    ...STREET_COMMERCIAL_TEMPLATE_DEFAULTS,
    ...params,
    style: STREET_COMMERCIAL_STYLE_ID,
    podiumHeight,
    base: podiumHeight,
    upperPitch,
    pitch: upperPitch,
    upperBay,
    bay: upperBay,
    entryAnchor,
    signageBand,
    roofProfile,
  };

  validateStreetCommercialConfig(merged);

  return Object.freeze({
    ...merged,
    instanceId: instanceConfig.id || null,
    streetCommercial: Object.freeze({
      podiumHeight: merged.podiumHeight,
      podiumPitch: merged.podiumPitch,
      podiumBay: merged.podiumBay,
      podiumGlassRatio: merged.podiumGlassRatio,
      podiumGlassHeightRatio: merged.podiumGlassHeightRatio,
      podiumWall: merged.podiumWall,
      podiumGlass: merged.podiumGlass,
      podiumColor: merged.podiumColor,
      podiumGlassTint: merged.podiumGlassTint,
      dividerHeight: merged.dividerHeight,
      dividerColor: merged.dividerColor,
      upperPitch: merged.upperPitch,
      upperBay: merged.upperBay,
      windowWidthRatio: merged.windowWidthRatio,
      windowHeightRatio: merged.windowHeightRatio,
      entryAnchor,
      signageBand,
      roofProfile,
    }),
  });
}
