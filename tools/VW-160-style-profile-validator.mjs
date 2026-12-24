// VW-160: Standalone editable neutral style-profile validator, capability matrix,
// and same-geometry A/B binder for Vector World's TW finish/city + live renderer.
//
// Scope & red-line guarantees:
// - Read-only research/data/validator prototype. Never modifies production files,
//   engine/world_game.py, shaders, or authoritative geometry/collision.
// - Does NOT duplicate VW-150 GLSL shaders or invent a final aesthetic style.
// - Explicitly marks unsupported runtime fields as UNKNOWN instead of faking hooks.

import { createTwLiveMaterialBridge, getTwPresetParams } from "../web/tw_live_material_bridge.js";
import { wardMatchUrl, isTwFinishEnabled } from "../web/playtest_modes.js";

export const VW160_SCHEMA_VERSION = "vw160.style_profile.v1";
export const VW160_BASE_COMMIT = "6b2baf162e0a1d8c781e02e47cd035f457ffc820";
export const VW160_PREV_COMMIT = "b5661328dafdc4f80858f48e9b88ac65c2ec20ac";

export const VALID_TW_PRESETS = Object.freeze(["night", "dusk", "day"]);
export const VALID_CITY_FLAGS = Object.freeze([
  "mat",
  "detail",
  "lod",
  "geo",
  "sun",
  "shadow",
  "ao",
  "interior",
  "lights",
  "street",
  "props",
  "sky",
]);

export const VALID_FINISH_EXTRA_FLAGS = Object.freeze(["land", "water"]);

// Exact source-grounded capability matrix on 6b2baf162e (VW-150 merged on b5661328da).
// status values:
// - "PUBLIC_ENTRY": URL supported by the actual game entry
// - "PRESET_DERIVED": existing bridge preset supplies this value; no arbitrary URL setter
// - "LOW_LEVEL_ONLY": code-level uniform or setter; not a public game control
// - "READ_ONLY": fixed code mapping, not a configurable input
// - "SUPPORTED_BUILD_TIME": legal data/bake helper exists, not a live runtime uniform
// - "SUPPORTED_PREVIEW_FLAG": exists as uFa/uFb/uFc flag in TW city/finish previews only
// - "UNKNOWN": hardcoded in GLSL or no legal runtime interface exists today
export const FIELD_CAPABILITY_TABLE = Object.freeze([
  // Bridge & switches (VW-150)
  {
    field: "bridge.enabled",
    status: "PUBLIC_ENTRY",
    source: "web/tw_live_material_bridge.js (uTwFinishBlend), web/vector_renderer.js L1696 (setTwFinishEnabled), web/playtest_modes.js (twFinish)",
    range: "boolean",
    notes: "Formal Ward defaults ON; twFinish=0 disables blend without touching geometry.",
  },
  {
    field: "bridge.blend",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwFinishBlend)",
    range: "[0.0, 1.0]",
    notes: "Public entry OFF loads no bridge. Loaded bridge has setEnabled binary 0/1; no custom blend hook.",
  },
  {
    field: "bridge.preset",
    status: "PUBLIC_ENTRY",
    source: "web/tw_live_material_bridge.js (applyPreset), web/tw-buildings/city/light.mjs (CITY_PRESETS)",
    range: "enum: night | dusk | day",
    notes: "Drives uTwSunDir/Col, uTwSkyCol, uTwGndCol, uTwUrbanGlow, uTwEnvParams.",
  },
  // Lighting & fake/ambient light
  {
    field: "lighting.sunDir",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwSunDir), web/tw-buildings/city/render.mjs L113 (uSunDir)",
    range: "unit vec3 [x, y, z]",
    notes: "Normalized direction vector; live renderer also has separate uKeyDir.",
  },
  {
    field: "lighting.sunCol",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwSunCol), web/tw-buildings/city/render.mjs L113 (uSunCol)",
    range: "linear RGB >= 0",
    notes: "Multiplies bumpDelta and specular term in twApplyLiveFinish.",
  },
  {
    field: "lighting.skyCol",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwSkyCol), web/tw-buildings/city/render.mjs L113 (uSkyCol)",
    range: "linear RGB >= 0",
    notes: "Upper hemisphere ambient & Fresnel sky tint.",
  },
  {
    field: "lighting.gndCol",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwGndCol), web/tw-buildings/city/render.mjs L114 (uGndCol)",
    range: "linear RGB >= 0",
    notes: "Lower hemisphere ambient & Fresnel ground bounce tint.",
  },
  {
    field: "lighting.horCol",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/city/render.mjs L113 (uHorCol), web/tw-buildings/finish/render.mjs L54 (uHorCol)",
    range: "linear RGB >= 0",
    notes: "Consumed by TW city/finish sky dome; NOT wired into live tw_live_material_bridge.js.",
  },
  {
    field: "lighting.urbanGlow",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwUrbanGlow), web/tw-buildings/city/render.mjs L114 (uUrbanGlow)",
    range: "linear RGB >= 0",
    notes: "Analytical urban canyon bounce and height-faded fake light field.",
  },
  {
    field: "lighting.ambI",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwEnvParams.w), web/tw-buildings/city/render.mjs L115 (uAmbI)",
    range: "[0.0, 2.0]",
    notes: "Ambient intensity scalar.",
  },
  {
    field: "lighting.lampOn",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwEnvParams.y), web/tw-buildings/city/render.mjs L116 (uLampOn)",
    range: "[0.0, 1.0]",
    notes: "Gates canyon bounce and fake light-field contribution.",
  },
  {
    field: "lighting.wetness",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwEnvParams.x), web/tw-buildings/city/render.mjs L116 (uWetness)",
    range: "[0.0, 1.0]",
    notes: "Modulates asphalt puddle/sidewalk dampness mix in TW GLSL.",
  },
  {
    field: "lighting.night",
    status: "PRESET_DERIVED",
    source: "web/tw_live_material_bridge.js (uTwEnvParams.z), web/tw-buildings/city/render.mjs L115 (uNight)",
    range: "[0.0, 1.0]",
    notes: "Night factor scaling urban canyon bounce.",
  },
  {
    field: "lighting.signOn",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/city/render.mjs L116 (uSignOn)",
    range: "[0.0, 1.0]",
    notes: "TW city preview only; NOT wired into live tw_live_material_bridge.js.",
  },
  {
    field: "lighting.windowDay",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/finish/render.mjs L55 (uWindowDay)",
    range: "[0.0, 1.0]",
    notes: "TW finish preview only; NOT wired into live renderer.",
  },
  {
    field: "lighting.fogCol",
    status: "LOW_LEVEL_ONLY",
    source: "web/vector_renderer.js L127/L860 (uFogColor), web/tw-buildings/city/render.mjs L114 (uFogCol)",
    range: "linear RGB >= 0",
    notes: "Low-level legacy fog uniform; independent of TW preset; not controlled by this file.",
  },
  {
    field: "lighting.fogNearFar",
    status: "LOW_LEVEL_ONLY",
    source: "web/vector_renderer.js L128-129/L861-862 (uFogNear, uFogFar)",
    range: "0 <= fogNear < fogFar",
    notes: "Low-level legacy fog uniforms; public URL has no override.",
  },
  {
    field: "lighting.fogDen",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/city/render.mjs L115 (uFogDen), web/tw-buildings/finish/render.mjs L55 (uFogDen)",
    range: "[0.0, 0.05]",
    notes: "Exponential fog density in TW city/finish previews only.",
  },
  {
    field: "lighting.exposure",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/city/render.mjs L115 (uExposure), web/tw-buildings/finish/render.mjs L55 (uExposure)",
    range: "[0.25, 4.0]",
    notes: "Tone-mapping exposure in TW city/finish previews; not a VW-150 bridge uniform.",
  },
  {
    field: "renderer.emissiveBoost",
    status: "LOW_LEVEL_ONLY",
    source: "web/vector_renderer.js L130/L863 (uEmissiveBoost)",
    range: "[0.0, 4.0]",
    notes: "Global emissive scalar on live VectorArenaRenderer.",
  },
  {
    field: "renderer.voxelBevelAo",
    status: "LOW_LEVEL_ONLY",
    source: "web/vector_renderer.js L142/L876/L1700 (uVoxelBevelAo, setVoxelBevelAo)",
    range: "[0.0, 2.0]",
    notes: "Legal clamped setter across env/city/actor layers.",
  },
  // Palette & material role mapping
  {
    field: "palette.roleHexMap",
    status: "PROPOSAL_ONLY",
    source: "web/tw-buildings/city/palette.mjs (urbanAlbedoFor, TOKYO_PALETTES), web/tw-buildings/finish/palette.mjs (albedoFor)",
    range: "map<role, #RRGGBB>",
    notes: "Code helpers exist, but this JSON profile is not consumed by them; live renderer uses vColor + atlas + hardcoded finishTint[mIdx].",
  },
  {
    field: "materialRoles.vectorSlotToTwSem",
    status: "READ_ONLY",
    source: "web/tw_live_material_bridge.js (mapVectorMaterialToTwSem), web/tw-buildings/city/palette.mjs (CITY_SEM)",
    range: "slot 0..63 -> CITY_SEM | -1",
    notes: "Read-only mapping; water (13,14) and foliage (56..58, 60..63) stay native (-1).",
  },
  {
    field: "palette.liveRoleAlbedoOverride",
    status: "UNKNOWN",
    source: "web/vector_renderer.js L438 (finishTint[mIdx] hardcoded constant array)",
    range: "N/A (no runtime uniform)",
    notes: "Cannot recolor individual material roles dynamically in live VectorArenaRenderer without shader/atlas update.",
  },
  // Roughness / normal / specular / metallic
  {
    field: "material.roughnessScale",
    status: "UNKNOWN",
    source: "web/tw_live_material_bridge.js (hardcoded per-sem rough literals), web/tw-buildings/city/shaders.mjs",
    range: "N/A (no runtime uniform)",
    notes: "Hardcoded in GLSL (e.g., concrete 0.86, cladding 0.62, metal 0.36, glass 0.09, asphalt 0.84->0.22). Requires shader edit to expose.",
  },
  {
    field: "material.normalStrength",
    status: "UNKNOWN",
    source: "web/surface_normals.js (normalProfile gain baked in GLSL), web/tw_live_material_bridge.js (h scales baked in GLSL)",
    range: "N/A (no runtime uniform)",
    notes: "No runtime uniform scales tangent slope or derivative bump height today.",
  },
  {
    field: "material.specularScale",
    status: "UNKNOWN",
    source: "web/tw_live_material_bridge.js (hardcoded spec literals), web/tw-buildings/city/shaders.mjs",
    range: "N/A (no runtime uniform)",
    notes: "Hardcoded in GLSL (e.g., concrete 0.04, cladding 0.08, metal 0.34, glass 0.24).",
  },
  {
    field: "material.metallicOverride",
    status: "UNKNOWN",
    source: "web/tw_live_material_bridge.js (hardcoded metal literal: 0.62 for METAL)",
    range: "N/A (no runtime uniform)",
    notes: "Hardcoded in GLSL.",
  },
  // Detail / LOD
  {
    field: "detail.cityFeatureFlags",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/city/flags.mjs (FEATURE_KEYS -> uFa/uFb/uFc)",
    range: "boolean map (12 keys)",
    notes: "Controls mat/detail/lod/geo/sun/shadow/ao/interior/lights/street/props/sky in TW city preview.",
  },
  {
    field: "detail.finishExtraFlags",
    status: "SUPPORTED_PREVIEW_FLAG",
    source: "web/tw-buildings/finish/flags.mjs (land, water)",
    range: "boolean map (2 keys)",
    notes: "TW finish preview only.",
  },
  {
    field: "detail.liveLodFadeRange",
    status: "UNKNOWN",
    source: "web/tw_live_material_bridge.js (smoothstep(42.0, 165.0, dist), cutoff 195.0)",
    range: "N/A (no runtime uniform)",
    notes: "Distance LOD fade and cutoff are hardcoded GLSL literals in VW-150.",
  },
]);

export const CAPABILITY_BY_FIELD = Object.freeze(
  Object.fromEntries(FIELD_CAPABILITY_TABLE.map((row) => [row.field, row])),
);

const isFiniteNum = (v) => typeof v === "number" && Number.isFinite(v);
const isVec3 = (v) => Array.isArray(v) && v.length === 3 && v.every(isFiniteNum);
const isNonNegVec3 = (v) => isVec3(v) && v.every((c) => c >= 0);
const isHexColor = (v) => typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v);

function checkRange(errors, path, val, min, max) {
  if (!isFiniteNum(val)) {
    errors.push(`${path}: must be a finite number`);
    return;
  }
  if (val < min || val > max) {
    errors.push(`${path}: value ${val} out of legal range [${min}, ${max}]`);
  }
}

function checkUnitVec3(errors, path, val) {
  if (!isVec3(val)) {
    errors.push(`${path}: must be a finite 3-element array`);
    return;
  }
  const len = Math.hypot(val[0], val[1], val[2]);
  if (len < 0.95 || len > 1.05) {
    errors.push(`${path}: must be approximately unit length (got ${len.toFixed(4)})`);
  }
}

function checkColorVec3(errors, path, val, maxChan = 10.0) {
  if (!isNonNegVec3(val)) {
    errors.push(`${path}: must be a non-negative finite 3-element linear RGB array`);
    return;
  }
  if (val.some((c) => c > maxChan)) {
    errors.push(`${path}: channel exceeds sanity cap ${maxChan}`);
  }
}

export function validateStyleProfile(profile, { rejectUnknownAsRuntime = true } = {}) {
  const errors = [];
  const warnings = [];
  const unknownFields = [];

  if (!profile || typeof profile !== "object" || Array.isArray(profile)) {
    return { valid: false, errors: ["profile: must be a plain object"], warnings, unknownFields };
  }
  if (profile.schema !== VW160_SCHEMA_VERSION) {
    errors.push(`schema: expected "${VW160_SCHEMA_VERSION}", got "${String(profile.schema)}"`);
  }
  if (typeof profile.id !== "string" || !profile.id.trim()) {
    errors.push("id: non-empty string required");
  }

  const shape = {
    root: ["schema","id","bridge","lighting","renderer","palette","material","detail"],
    bridge: ["enabled","blend","preset"],
    lighting: ["sunDir","sunCol","skyCol","horCol","gndCol","urbanGlow","ambI","lampOn","signOn","wetness","night","fogCol","fogDen","exposure","windowDay","fogNear","fogFar"],
    renderer: ["emissiveBoost","voxelBevelAo"],
    palette: ["roleHexMap","liveRoleAlbedoOverride"],
    material: ["roughnessScale","normalStrength","specularScale","metallicOverride"],
    detail: ["cityFeatureFlags","finishExtraFlags","liveLodFadeRange"],
  };
  for (const [section, keys] of Object.entries(shape)) {
    const item=section==="root"?profile:profile[section];
    if (item===undefined) continue;
    if (!item || typeof item!=="object" || Array.isArray(item)) {
      errors.push(section+": expected plain object");continue;
    }
    for (const key of Object.keys(item)) if (!keys.includes(key)) errors.push(section+"."+key+": unsupported field");
  }

  // Bridge (VW-150 live)
  const br = profile.bridge;
  if (!br || typeof br !== "object") {
    errors.push("bridge: required object");
  } else {
    if (typeof br.enabled !== "boolean") errors.push("bridge.enabled: must be boolean");
    checkRange(errors, "bridge.blend", br.blend, 0.0, 1.0);
    if (typeof br.enabled==="boolean" && br.blend!==(br.enabled?1:0))
      errors.push("bridge.blend: public entry has binary ON/OFF only");
    if (!VALID_TW_PRESETS.includes(br.preset)) {
      errors.push(`bridge.preset: must be one of ${VALID_TW_PRESETS.join(", ")}`);
    }
  }

  // Lighting
  const lt = profile.lighting;
  if (!lt || typeof lt !== "object") {
    errors.push("lighting: required object");
  } else {
    checkUnitVec3(errors, "lighting.sunDir", lt.sunDir);
    checkColorVec3(errors, "lighting.sunCol", lt.sunCol);
    checkColorVec3(errors, "lighting.skyCol", lt.skyCol);
    checkColorVec3(errors, "lighting.gndCol", lt.gndCol);
    if (lt.horCol !== undefined) checkColorVec3(errors, "lighting.horCol", lt.horCol);
    checkColorVec3(errors, "lighting.urbanGlow", lt.urbanGlow);
    checkRange(errors, "lighting.ambI", lt.ambI, 0.0, 2.0);
    checkRange(errors, "lighting.lampOn", lt.lampOn, 0.0, 1.0);
    checkRange(errors, "lighting.wetness", lt.wetness, 0.0, 1.0);
    checkRange(errors, "lighting.night", lt.night, 0.0, 1.0);
    if (lt.signOn !== undefined) checkRange(errors, "lighting.signOn", lt.signOn, 0.0, 1.0);
    if (lt.windowDay !== undefined) checkRange(errors, "lighting.windowDay", lt.windowDay, 0.0, 1.0);
    if (lt.fogCol !== undefined) checkColorVec3(errors, "lighting.fogCol", lt.fogCol);
    if (lt.fogDen !== undefined) checkRange(errors, "lighting.fogDen", lt.fogDen, 0.0, 0.05);
    if (lt.exposure !== undefined) checkRange(errors, "lighting.exposure", lt.exposure, 0.25, 4.0);
    if (lt.fogNear !== undefined || lt.fogFar !== undefined) {
      if (!isFiniteNum(lt.fogNear) || !isFiniteNum(lt.fogFar) || lt.fogNear < 0 || lt.fogNear >= lt.fogFar) {
        errors.push("lighting.fogNear/fogFar: require 0 <= fogNear < fogFar");
      }
    }
  }

  if (lt && VALID_TW_PRESETS.includes(br?.preset)) {
    const p=getTwPresetParams(br.preset);
    for (const key of ["sunDir","sunCol","skyCol","gndCol","urbanGlow","ambI","lampOn","wetness","night"]) {
      const a=lt[key],b=p[key];
      const equal=Array.isArray(a)&&Array.isArray(b)?a.length===b.length&&a.every((v,i)=>Math.abs(v-b[i])<1e-9):typeof a==="number"&&Math.abs(a-b)<1e-9;
      if (!equal) errors.push("lighting."+key+": does not match selected existing live preset; custom value is a proposal, not a runtime binding");
    }
  }
  // Low-level renderer values are design proposals, not public entry setters.
  const rd = profile.renderer;
  if (rd !== undefined) {
    if (!rd || typeof rd !== "object") {
      errors.push("renderer: must be an object");
    } else {
      if (rd.emissiveBoost !== undefined) checkRange(errors, "renderer.emissiveBoost", rd.emissiveBoost, 0.0, 4.0);
      if (rd.voxelBevelAo !== undefined) checkRange(errors, "renderer.voxelBevelAo", rd.voxelBevelAo, 0.0, 2.0);
    }
  }

  // Build-time palette role hex map (neutral starter, not live override)
  const pal = profile.palette;
  if (pal !== undefined) {
    if (!pal || typeof pal !== "object") {
      errors.push("palette: must be an object");
    } else {
      if (pal.roleHexMap !== undefined) {
        if (!pal.roleHexMap || typeof pal.roleHexMap !== "object" || Array.isArray(pal.roleHexMap)) {
          errors.push("palette.roleHexMap: must be an object mapping role -> #RRGGBB");
        } else {
          for (const [role, hex] of Object.entries(pal.roleHexMap)) {
            if (!isHexColor(hex)) {
              errors.push(`palette.roleHexMap.${role}: invalid hex color "${String(hex)}" (expected #RRGGBB)`);
            }
          }
        }
      }
      if (pal.liveRoleAlbedoOverride !== undefined) {
        unknownFields.push("palette.liveRoleAlbedoOverride");
        const msg = "palette.liveRoleAlbedoOverride: UNKNOWN (no runtime per-role albedo uniform on VectorArenaRenderer)";
        if (rejectUnknownAsRuntime) errors.push(msg);
        else warnings.push(msg);
      }
    }
  }

  // Material properties that are currently hardcoded GLSL (UNKNOWN at runtime)
  const mat = profile.material;
  if (mat !== undefined) {
    if (!mat || typeof mat !== "object") {
      errors.push("material: must be an object");
    } else {
      for (const key of ["roughnessScale", "normalStrength", "specularScale", "metallicOverride"]) {
        if (mat[key] === undefined) continue;
        const val = mat[key];
        const fieldPath = `material.${key}`;
        if (val === "UNKNOWN" || val === null) {
          unknownFields.push(fieldPath);
          warnings.push(`${fieldPath}: marked UNKNOWN (hardcoded in GLSL; ignored by runtime binder)`);
        } else {
          unknownFields.push(fieldPath);
          const msg = `${fieldPath}: UNKNOWN runtime hook — cannot claim live override without shader edit`;
          if (rejectUnknownAsRuntime) errors.push(msg);
          else warnings.push(msg);
        }
      }
    }
  }

  // Detail & LOD flags (TW preview only) + live hardcoded fade cutoff
  const det = profile.detail;
  if (det !== undefined) {
    if (!det || typeof det !== "object") {
      errors.push("detail: must be an object");
    } else {
      if (det.cityFeatureFlags !== undefined) {
        if (!det.cityFeatureFlags || typeof det.cityFeatureFlags !== "object") {
          errors.push("detail.cityFeatureFlags: must be an object");
        } else {
          for (const [k, v] of Object.entries(det.cityFeatureFlags)) {
            if (!VALID_CITY_FLAGS.includes(k)) {
              errors.push(`detail.cityFeatureFlags.${k}: unknown city feature flag`);
            } else if (typeof v !== "boolean") {
              errors.push(`detail.cityFeatureFlags.${k}: must be boolean`);
            }
          }
        }
      }
      if (det.finishExtraFlags !== undefined) {
        if (!det.finishExtraFlags || typeof det.finishExtraFlags !== "object") {
          errors.push("detail.finishExtraFlags: must be an object");
        } else {
          for (const [k, v] of Object.entries(det.finishExtraFlags)) {
            if (!VALID_FINISH_EXTRA_FLAGS.includes(k)) {
              errors.push(`detail.finishExtraFlags.${k}: unknown finish extra flag`);
            } else if (typeof v !== "boolean") {
              errors.push(`detail.finishExtraFlags.${k}: must be boolean`);
            }
          }
        }
      }
      if (det.liveLodFadeRange !== undefined) {
        unknownFields.push("detail.liveLodFadeRange");
        if (det.liveLodFadeRange === "UNKNOWN" || det.liveLodFadeRange === null) {
          warnings.push("detail.liveLodFadeRange: marked UNKNOWN (hardcoded smoothstep(42.0, 165.0, dist) in VW-150)");
        } else {
          const msg = "detail.liveLodFadeRange: UNKNOWN runtime hook (hardcoded smoothstep(42.0, 165.0, dist) in VW-150)";
          if (rejectUnknownAsRuntime) errors.push(msg);
          else warnings.push(msg);
        }
      }
    }
  }

  return {
    valid: errors.length === 0,
    errors,
    warnings,
    unknownFields,
  };
}

// Technical projection only. The live game does NOT read this JSON.
// OFF is a new page with no bridge, not a bridge object with blend=0.
export function resolveRuntimeBindings(profile) {
  const check=validateStyleProfile(profile);
  if (!check.valid) throw new Error("Invalid VW-160 style profile: "+check.errors.join("; "));
  const {bridge: br,lighting: lt}=profile;
  const params=new URLSearchParams(wardMatchUrl().split("?")[1]);
  params.set("twFinish",br.enabled?"1":"0");
  params.set("twPreset",br.preset);
  const enabled=isTwFinishEnabled(params,"shibuya_ward_2025");
  const bridge=enabled?createTwLiveMaterialBridge({enabled:true,preset:br.preset}):null;
  const expectedBridgeUniforms=bridge?Object.fromEntries(Object.entries(bridge.uniforms).map(([k,v])=>[k,structuredClone(v.value)])):{};
  const proposalOnly={};
  for(const k of ["fogCol","fogNear","fogFar"]) if(lt[k]!==undefined) proposalOnly[k]=lt[k];
  for(const [k,v] of Object.entries(profile.renderer||{})) proposalOnly[k]=v;
  const previewOnly={};
  for(const k of ["horCol","signOn","windowDay","fogDen","exposure"]) if(lt[k]!==undefined) previewOnly[k]=lt[k];
  return {
    profileId:profile.id,preset:br.preset,enabled,
    publicEntry:"/?"+params.toString(),
    expectedBridgeUniforms,
    proposalOnly,
    previewOnly,
    previewFlags:{city:{...(profile.detail?.cityFeatureFlags||{})},finishExtra:{...(profile.detail?.finishExtraFlags||{})}},
    paletteProposal:{...(profile.palette?.roleHexMap||{})},
    unknownIgnored:check.unknownFields,
    status:"OFFLINE_EXPECTED_ONLY",
    actualGeometryParity:"UNTESTED",actualExtraDrawCalls:"UNTESTED",actualExtraTextures:"UNTESTED",
  };
}
function deltas(a,b){
 return [...new Set([...Object.keys(a),...Object.keys(b)])].sort().flatMap(key=>
   JSON.stringify(a[key])===JSON.stringify(b[key])?[]:[{key,a:a[key],b:b[key]}]);
}
export function diffProfilesSameGeometry(a,b){
 const x=resolveRuntimeBindings(a),y=resolveRuntimeBindings(b);
 return {aId:x.profileId,bId:y.profileId,publicEntries:[x.publicEntry,y.publicEntry],
   expectedBridgeDeltas:deltas(x.expectedBridgeUniforms,y.expectedBridgeUniforms),
   previewDeltas:deltas(x.previewOnly,y.previewOnly),paletteDeltas:deltas(x.paletteProposal,y.paletteProposal),
   proposalDeltas:deltas(x.proposalOnly,y.proposalOnly),previewFlagDeltas:deltas(x.previewFlags,y.previewFlags),
   sameGeometryInvariant:"UNTESTED",actualExtraDrawCalls:"UNTESTED",actualExtraTextures:"UNTESTED",
   status:"OFFLINE_EXPECTED_ONLY"};
}
