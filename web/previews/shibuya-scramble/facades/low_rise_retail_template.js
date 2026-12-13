// Reusable "low-rise streetfront retail" (低层沿街商铺) facade template for 2F-3F
// commercial buildings (~7m-13m tall) such as Shibuya Center-gai entrance shops (P06, P07).
// Compiles cleanly onto the frozen shared `street-commercial` shader contract (style = 2)
// so zero per-building shader code is required.

import {
  STREET_COMMERCIAL_STYLE_ID,
  buildStreetCommercialProfile,
} from "./street_commercial_template.js";

export const LOW_RISE_RETAIL_TEMPLATE_ID = "low-rise-retail";

export const LOW_RISE_RETAIL_DEFAULTS = Object.freeze({
  // Existing 128-material registry slots (engine/shibuya_materials_128.py)
  wall: 42,            // ceramic_2 (2F-3F retail upper body)
  trim: 24,            // structural_steel (storefront mullions & awning fascia)
  glass: 23,           // lit_storefront (2F-3F retail display windows)
  roof: 5,             // roof_concrete
  podiumWall: 27,      // metal_trim (1F storefront frame)
  podiumGlass: 99,     // cafe_warm_interior (1F tall open shopfront glass)
  // Low-rise retail proportions (metres / ratios)
  shopHeight: 3.95,          // tall open 1F streetfront shop height (m)
  shopBay: 3.0,              // 1F storefront bay width (m)
  shopGlassRatio: 0.84,      // wide ground-floor retail glazing ratio
  shopGlassHeightRatio: 0.82,// tall ground-floor retail glazing height ratio
  fasciaHeight: 0.58,        // bold 1F/2F shopfront fascia / awning belt (m)
  upperFloorHeight: 2.75,    // compact 2F-3F retail floor height (m)
  upperBay: 2.6,             // 2F-3F showcase window bay width (m)
  upperWindowWidthRatio: 0.76,  // wide upper retail showcase window ratio
  upperWindowHeightRatio: 0.64, // tall upper retail showcase window ratio
  // Palette
  color: 0xc8b8a4,           // warm retail upper cladding
  accent: 0x5c534a,          // upper trim / mullion accent
  podiumColor: 0x3b3530,     // 1F storefront frame tint
  podiumGlassTint: 0x7c6042, // warm sunlit 1F shop interior glazing tint
  fasciaColor: 0x322923,     // 1F/2F fascia / awning tint
  // Optional per-building instance overlays
  entryAnchor: null,
  signageBand: null,
  roofProfile: Object.freeze({
    parapetHeight: 0.68,
    capColor: 0x7a736a,
  }),
});

/**
 * Validates and builds a `facadeShaderMaterial`-compatible profile for a low-rise
 * streetfront retail building purely from data parameters.
 */
export function buildLowRiseRetailProfile(instanceConfig = {}) {
  const params = instanceConfig.params || instanceConfig;
  const shopHeight = params.shopHeight ?? LOW_RISE_RETAIL_DEFAULTS.shopHeight;
  const shopBay = params.shopBay ?? LOW_RISE_RETAIL_DEFAULTS.shopBay;
  const shopGlassRatio = params.shopGlassRatio ?? LOW_RISE_RETAIL_DEFAULTS.shopGlassRatio;
  const shopGlassHeightRatio =
    params.shopGlassHeightRatio ?? LOW_RISE_RETAIL_DEFAULTS.shopGlassHeightRatio;
  const fasciaHeight = params.fasciaHeight ?? LOW_RISE_RETAIL_DEFAULTS.fasciaHeight;
  const upperFloorHeight = params.upperFloorHeight ?? LOW_RISE_RETAIL_DEFAULTS.upperFloorHeight;
  const upperBay = params.upperBay ?? LOW_RISE_RETAIL_DEFAULTS.upperBay;
  const upperWindowWidthRatio =
    params.upperWindowWidthRatio ?? LOW_RISE_RETAIL_DEFAULTS.upperWindowWidthRatio;
  const upperWindowHeightRatio =
    params.upperWindowHeightRatio ?? LOW_RISE_RETAIL_DEFAULTS.upperWindowHeightRatio;

  if (shopHeight < 2.8 || shopHeight > 5.2) {
    throw new RangeError(`low-rise-retail shopHeight out of range [2.8, 5.2]: ${shopHeight}`);
  }
  if (upperFloorHeight < 2.2 || upperFloorHeight > 3.6) {
    throw new RangeError(
      `low-rise-retail upperFloorHeight out of range [2.2, 3.6]: ${upperFloorHeight}`,
    );
  }

  const baseProfile = buildStreetCommercialProfile({
    id: instanceConfig.id || null,
    params: {
      wall: params.wall ?? LOW_RISE_RETAIL_DEFAULTS.wall,
      trim: params.trim ?? LOW_RISE_RETAIL_DEFAULTS.trim,
      glass: params.glass ?? LOW_RISE_RETAIL_DEFAULTS.glass,
      roof: params.roof ?? LOW_RISE_RETAIL_DEFAULTS.roof,
      podiumWall: params.podiumWall ?? LOW_RISE_RETAIL_DEFAULTS.podiumWall,
      podiumGlass: params.podiumGlass ?? LOW_RISE_RETAIL_DEFAULTS.podiumGlass,
      podiumHeight: shopHeight,
      podiumPitch: shopHeight, // single tall 1F streetfront shop tier
      podiumBay: shopBay,
      podiumGlassRatio: shopGlassRatio,
      podiumGlassHeightRatio: shopGlassHeightRatio,
      dividerHeight: fasciaHeight,
      dividerColor: params.fasciaColor ?? LOW_RISE_RETAIL_DEFAULTS.fasciaColor,
      upperPitch: upperFloorHeight,
      upperBay,
      windowWidthRatio: upperWindowWidthRatio,
      windowHeightRatio: upperWindowHeightRatio,
      color: params.color ?? LOW_RISE_RETAIL_DEFAULTS.color,
      accent: params.accent ?? LOW_RISE_RETAIL_DEFAULTS.accent,
      podiumColor: params.podiumColor ?? LOW_RISE_RETAIL_DEFAULTS.podiumColor,
      podiumGlassTint: params.podiumGlassTint ?? LOW_RISE_RETAIL_DEFAULTS.podiumGlassTint,
      entryAnchor: params.entryAnchor ?? LOW_RISE_RETAIL_DEFAULTS.entryAnchor,
      signageBand: params.signageBand ?? LOW_RISE_RETAIL_DEFAULTS.signageBand,
      roofProfile: {
        parapetHeight:
          params.roofProfile?.parapetHeight ?? LOW_RISE_RETAIL_DEFAULTS.roofProfile.parapetHeight,
        capColor: params.roofProfile?.capColor ?? LOW_RISE_RETAIL_DEFAULTS.roofProfile.capColor,
      },
    },
  });

  return Object.freeze({
    ...baseProfile,
    style: STREET_COMMERCIAL_STYLE_ID,
    templateId: LOW_RISE_RETAIL_TEMPLATE_ID,
  });
}
