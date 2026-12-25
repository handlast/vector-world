// Opt-in presentation bridge adapting TW city/finish continuous materials,
// procedural derivative normals, contact AO, and low-cost urban light field
// into the live VectorArenaRenderer environment fill shader.
//
// Strictly visual presentation only:
// - Formal Ward defaults ON; explicit twFinish=0 does not load shader/uniforms.
// - Never mutates authoritative geometry, collision, actors, hits, or budgets.
// - Never touches DetachedBatch / fractures (VW-152) or world_game.py.
// - Reuses TW finish/city exports directly without duplicating source modules.
import { NOISE } from "./tw-buildings/finish/shaders.mjs";
import { CITY_PRESETS } from "./tw-buildings/city/light.mjs";
import { CITY_SEM, CITY_ROLE_SEM, urbanAlbedoFor, isEmissiveRole } from "./tw-buildings/city/palette.mjs";

export const TW_BRIDGE_PRESETS = Object.freeze(Object.keys(CITY_PRESETS));
export const TW_DEFAULT_PRESET = "night";
export const TW_DEFAULT_BLEND = 1.0;

// Map live VectorArenaRenderer 6-bit material family/slot (0..63) to TW CITY_SEM.
// Water (13, 14) and foliage canopies (56..58, 60..63) return -1 so their
// specialized native shaders remain intact.
export function mapVectorMaterialToTwSem(mIdx) {
  if (!Number.isInteger(mIdx) || mIdx < 0 || mIdx > 63) return -1;
  const idx = mIdx;
  if (idx === 15) return CITY_SEM.ASPHALT;
  const fam = idx >> 3;
  if (fam === 0) return CITY_SEM.CONCRETE;      // 0..7 Concrete & Structural
  if (fam === 1) return idx <= 12 ? CITY_SEM.GLASS : -1; // 8..12 Glass; 13..14 Water native
  if (fam === 2) return CITY_SEM.SIGN_EMIS;     // 16..23 Neon / LED / Storefront
  if (fam === 3) return CITY_SEM.METAL;         // 24..31 Metals, Aluminum & Transit
  if (fam === 4) {
    if (idx === 32 || idx === 33) return CITY_SEM.ASPHALT;
    if (idx === 34) return CITY_SEM.PAINT;
    return CITY_SEM.SIDEWALK;                   // 35..39 Stone & Sidewalk
  }
  if (fam === 5) return CITY_SEM.CLADDING;      // 40..47 Ceramic & Porcelain Tile
  if (fam === 6) return idx <= 51 ? CITY_SEM.CLADDING : CITY_SEM.WOOD_ACCENT; // 48..51 Brick, 52..55 Timber
  if (fam === 7) return idx === 59 ? CITY_SEM.BARK : -1; // 59 Bark; foliage/turf native
  return -1;
}

export function resolveTwPreset(name) {
  const key = typeof name === "string" ? name.trim().toLowerCase() : "";
  return Object.prototype.hasOwnProperty.call(CITY_PRESETS, key) ? key : TW_DEFAULT_PRESET;
}

export function getTwPresetParams(name) {
  const presetKey = resolveTwPreset(name);
  const p = CITY_PRESETS[presetKey];
  return {
    preset: presetKey,
    sunDir: [...p.sunDir],
    sunCol: [...p.sunCol],
    skyCol: [...p.skyCol],
    horCol: [...p.horCol],
    gndCol: [...p.gndCol],
    urbanGlow: [...p.urbanGlow],
    ambI: p.ambI,
    lampOn: p.lampOn,
    signOn: p.signOn,
    wetness: p.wetness,
    night: p.night ?? (presetKey === "night" ? 1.0 : presetKey === "dusk" ? 0.52 : 0.0),
    exposure: p.exposure,
  };
}

// Re-export calibrated TW palette helper for verification & future role mapping.
export { CITY_SEM, CITY_ROLE_SEM, urbanAlbedoFor, isEmissiveRole };

// Compact, zero-extra-texture GLSL snippet adapting TW city/finish continuous
// material micro-detail, derivative bump normals, low-cost contact AO, and
// analytical urban light-field bounce for live environment voxels.
export const TW_LIVE_BRIDGE_GLSL = /* glsl */ `
uniform float uTwFinishBlend;
uniform vec3 uTwSunDir;
uniform vec3 uTwSunCol;
uniform vec3 uTwSkyCol;
uniform vec3 uTwGndCol;
uniform vec3 uTwUrbanGlow;
uniform vec4 uTwEnvParams; // x: wetness, y: lampOn, z: night, w: ambI

${NOISE}

float twFbmL(vec2 p, float f0, float fp, int octs) {
  float s = 0.0, a = 0.5, f = f0;
  for (int i = 0; i < 4; i++) {
    if (i >= octs) break;
    float fade = 1.0 - smoothstep(0.20, 0.50, fp * f);
    s += a * fade * (vn(p * f) - 0.5);
    f *= 2.07;
    a *= 0.5;
  }
  return s * 2.0;
}

vec3 twBumpN(vec3 n, vec3 p, float h) {
  vec3 dpdx = dFdx(p), dpdy = dFdy(p);
  float dhx = dFdx(h), dhy = dFdy(h);
  vec3 r1 = cross(dpdy, n), r2 = cross(n, dpdx);
  float det = dot(dpdx, r1);
  if (abs(det) < 1e-8) return n;
  vec3 g = sign(det) * (dhx * r1 + dhy * r2);
  return normalize(abs(det) * n - g);
}

int twSemForVector(int mIdx) {
  if (mIdx < 0 || mIdx > 63) return -1;
  if (mIdx == 15) return ${CITY_SEM.ASPHALT};
  int fam = mIdx >> 3;
  if (fam == 0) return ${CITY_SEM.CONCRETE};
  if (fam == 1) return mIdx <= 12 ? ${CITY_SEM.GLASS} : -1;
  if (fam == 2) return ${CITY_SEM.SIGN_EMIS};
  if (fam == 3) return ${CITY_SEM.METAL};
  if (fam == 4) {
    if (mIdx == 32 || mIdx == 33) return ${CITY_SEM.ASPHALT};
    if (mIdx == 34) return ${CITY_SEM.PAINT};
    return ${CITY_SEM.SIDEWALK};
  }
  if (fam == 5) return ${CITY_SEM.CLADDING};
  if (fam == 6) return mIdx <= 51 ? ${CITY_SEM.CLADDING} : ${CITY_SEM.WOOD_ACCENT};
  if (fam == 7) return mIdx == 59 ? ${CITY_SEM.BARK} : -1;
  return -1;
}

// Analytical low-cost urban light field & shadow-envelope contact AO.
// Zero extra draw calls, zero shadow-map passes, zero extra GPU textures.
vec3 twApplyLiveFinish(
  vec3 baseLit,
  vec3 wp,
  vec3 Ng,
  vec3 viewDir,
  int mIdx,
  int surfState,
  float dist
) {
  float blend = clamp(uTwFinishBlend, 0.0, 1.0);
  if (blend < 0.001 || dist >= 195.0 || (surfState & 4) != 0) return baseLit;
  int sem = twSemForVector(mIdx);
  if (sem < 0) return baseLit;

  vec2 uv = abs(Ng.y) > 0.5
    ? wp.xz
    : vec2(abs(Ng.x) > 0.5 ? wp.z : wp.x, wp.y);
  float fp = max(length(dFdx(uv)), length(dFdy(uv)));
  float distFade = 1.0 - smoothstep(42.0, 165.0, dist);
  float h = 0.0;
  float rough = 0.78;
  float spec = 0.04;
  float metal = 0.0;
  float tintScale = 1.0;
  float wetness = uTwEnvParams.x;
  float lampOn = uTwEnvParams.y;
  float night = uTwEnvParams.z;
  float ambI = uTwEnvParams.w;

  if (sem == ${CITY_SEM.CONCRETE}) {
    // Native finish owns panel/seam geometry: add only broad curing tone & subtle mineral grain.
    float lowf = vn3(wp * 0.16) - 0.5;
    float g = twFbmL(uv, 7.0, fp, 3);
    float grime = (1.0 - smoothstep(0.15, 2.0, wp.y)) * (1.0 - abs(Ng.y)) * 0.14;
    tintScale = (1.0 + 0.065 * lowf) * (1.0 + 0.026 * g) * (1.0 - grime);
    h = g * 0.0011;
    rough = clamp(0.85 - 0.06 * lowf, 0.78, 0.92); spec = 0.042;
  } else if (sem == ${CITY_SEM.CLADDING}) {
    // Differentiate glazed Japanese ceramic tile (40..47) from matte fired brick (48..51)
    // while preserving each slot's native bond and mortar geometry.
    float isBrick = mIdx >= 48 ? 1.0 : 0.0;
    float g = twFbmL(uv, mix(11.0, 14.0, isBrick), fp, 3);
    tintScale = (1.0 + 0.055 * (vn3(wp * 0.22) - 0.5)) * (1.0 + mix(0.025, 0.04, isBrick) * g);
    h = g * mix(0.0007, 0.0014, isBrick);
    rough = mix(0.46, 0.80, isBrick);
    spec = mix(0.09, 0.04, isBrick);
  } else if (sem == ${CITY_SEM.METAL}) {
    float g = twFbmL(vec2(uv.x * 2.0, uv.y * 16.0), 1.0, fp, 2);
    tintScale = 1.0 + 0.065 * (vn3(wp * 0.5) - 0.5) + 0.03 * g;
    h = g * 0.00055;
    rough = 0.28; spec = 0.42; metal = 0.78;
  } else if (sem == ${CITY_SEM.GLASS}) {
    // Subtle architectural pane thermal pillow distortion for realistic curved sky reflections.
    float w = sin(uv.x * 1.95) * sin(uv.y * 1.65) * 0.65 + (vn(uv * 0.65) - 0.5) * 0.35;
    h = w * 0.0016;
    rough = 0.06; spec = 0.30; metal = 0.08;
    tintScale = 1.0;
  } else if (sem == ${CITY_SEM.ASPHALT}) {
    float g1 = twFbmL(wp.xz, 5.5, fp, 3);
    float g2 = twFbmL(wp.xz, 22.0, fp, 2);
    float wear = smoothstep(0.22, 0.82, vn(wp.xz * 0.16 + 4.2));
    float puddle = smoothstep(0.44, 0.76, vn(wp.xz * 0.24 + 1.7) + 0.22 * g1) * wetness;
    tintScale = (0.90 + 0.16 * wear) * (1.0 + 0.055 * g1 + 0.03 * g2);
    h = (g1 * 0.0024 + g2 * 0.0010) * (1.0 - puddle * 0.80);
    rough = mix(0.84, 0.15, puddle);
    spec = mix(0.045, 0.20, puddle);
  } else if (sem == ${CITY_SEM.SIDEWALK}) {
    float damp = smoothstep(0.50, 0.82, vn(wp.xz * 0.30 + 9.0)) * wetness * 0.60;
    float g = twFbmL(wp.xz, 10.0, fp, 2);
    tintScale = 1.0 + 0.05 * g;
    h = g * 0.0010;
    rough = mix(0.78, 0.24, damp);
    spec = mix(0.04, 0.14, damp);
  } else if (sem == ${CITY_SEM.WOOD_ACCENT}) {
    // No painted slats on solid wood (slots 53–55); slot 52's real
    // louver pattern comes from the original renderer.
    vec2 grainUv = vec2(uv.x * 2.2, uv.y * 16.0);
    float grainFp = max(fp * 16.0, 1e-5);
    float g = twFbmL(grainUv, 1.0, grainFp, 3);
    tintScale = 1.0 + 0.04 * g;
    h = g * 0.0006;
    rough = 0.54; spec = 0.07;
  }

  // Never bump-map slash-cut faces ((surfState & 4) != 0) or emissive signage.
  bool allowBump = (surfState & 4) == 0 && sem != ${CITY_SEM.SIGN_EMIS} && sem != ${CITY_SEM.PAINT};
  float bf = 1.0 - smoothstep(0.008, 0.045, fp);
  vec3 bumped = twBumpN(Ng, wp, h * bf * distFade);
  vec3 N = allowBump ? bumped : Ng;

  // Low-cost contact AO near ground & under architectural overhangs/soffits (no extra 3D texture pass).
  float baseGrimeAO = (1.0 - smoothstep(0.0, 1.9, wp.y)) * (1.0 - abs(Ng.y)) * 0.26;
  float soffitAO = smoothstep(-0.25, -0.85, Ng.y) * 0.22;
  float aov = clamp((1.0 - baseGrimeAO) * (1.0 - soffitAO), 0.50, 1.0);

  // Sculpted directional + urban-canyon bounce term calibrated by TW preset.
  float ndl = max(dot(N, uTwSunDir), 0.0);
  float ndg = max(dot(Ng, uTwSunDir), 0.0);
  float bumpDelta = (ndl - ndg);
  vec3 hemi = mix(uTwGndCol, uTwSkyCol, N.y * 0.5 + 0.5) * ambI;
  vec3 canyonBounce = uTwUrbanGlow * (0.22 + 0.24 * (1.0 - abs(N.y))) * night * lampOn;
  float roadMask = smoothstep(0.45, 0.90, Ng.y);
  float hFade = exp(-max(wp.y - 0.35, 0.0) * mix(0.145, 0.060, roadMask));
  vec3 lfBounce = uTwUrbanGlow * hFade * mix(0.28, 0.92, clamp(N.y * 0.5 + 0.5, 0.0, 1.0)) * lampOn * mix(0.48, 0.85, roadMask);

  vec3 halfDir = uTwSunDir + viewDir;
  vec3 H = halfDir / max(length(halfDir), 1e-4);
  float a2 = max(0.004, rough * rough * rough * rough);
  float nh = max(dot(N, H), 0.0);
  float dn = nh * nh * (a2 - 1.0) + 1.0;
  float sp = min(a2 / (3.14159 * dn * dn + 1e-4), 16.0) * max(ndl, 0.0);
  float fres = spec + (1.0 - spec) * pow(1.0 - max(dot(N, viewDir), 0.0), 5.0);
  vec3 R = reflect(-viewDir, N);
  float horBand = exp(-abs(R.y) * mix(7.0, 2.5, rough));
  vec3 envSky = mix(uTwGndCol, uTwSkyCol, clamp(R.y * 0.5 + 0.5, 0.0, 1.0)) + uTwUrbanGlow * horBand * (0.65 + 0.75 * night);
  vec3 envRef = envSky * fres * (1.0 - rough * rough);

  vec3 adapted = baseLit * mix(1.0, tintScale, distFade) * aov;
  adapted += baseLit * uTwSunCol * (bumpDelta * 0.24) * distFade;
  adapted += (hemi * 0.07 + canyonBounce * 0.38 + lfBounce) * aov * distFade;
  adapted += (uTwSunCol * sp * spec * 0.14 + envRef * mix(vec3(1.0), baseLit * 1.45, metal) * 0.22) * distFade;
  return mix(baseLit, max(adapted, vec3(0.0)), blend * distFade);
}
`;

export function createTwLiveMaterialBridge({
  preset = TW_DEFAULT_PRESET,
  enabled = true,
} = {}) {
  const params = getTwPresetParams(preset);
  let active = enabled === true;
  const uniforms = {
    uTwFinishBlend: { value: active ? TW_DEFAULT_BLEND : 0.0 },
    uTwSunDir: { value: params.sunDir },
    uTwSunCol: { value: params.sunCol },
    uTwSkyCol: { value: params.skyCol },
    uTwGndCol: { value: params.gndCol },
    uTwUrbanGlow: { value: params.urbanGlow },
    uTwEnvParams: { value: [params.wetness, params.lampOn, params.night, params.ambI] },
  };
  let currentPreset = params.preset;

  function applyPreset(nextPreset) {
    const p = getTwPresetParams(nextPreset);
    currentPreset = p.preset;
    uniforms.uTwSunDir.value = p.sunDir;
    uniforms.uTwSunCol.value = p.sunCol;
    uniforms.uTwSkyCol.value = p.skyCol;
    uniforms.uTwGndCol.value = p.gndCol;
    uniforms.uTwUrbanGlow.value = p.urbanGlow;
    uniforms.uTwEnvParams.value = [p.wetness, p.lampOn, p.night, p.ambI];
    return p;
  }

  function setEnabled(on) {
    active = on === true;
    uniforms.uTwFinishBlend.value = active ? TW_DEFAULT_BLEND : 0.0;
    return active;
  }

  function bindToMaterial(material, THREE) {
    if (!material || material.defines?.TW_LIVE_FINISH) return false;
    material.defines = { ...(material.defines || {}), TW_LIVE_FINISH: 1 };
    const toVec3 = (arr) => (THREE ? new THREE.Vector3(arr[0], arr[1], arr[2]) : arr);
    const toVec4 = (arr) => (THREE ? new THREE.Vector4(arr[0], arr[1], arr[2], arr[3]) : arr);
    material.uniforms.uTwFinishBlend = { value: uniforms.uTwFinishBlend.value };
    material.uniforms.uTwSunDir = { value: toVec3(uniforms.uTwSunDir.value) };
    material.uniforms.uTwSunCol = { value: toVec3(uniforms.uTwSunCol.value) };
    material.uniforms.uTwSkyCol = { value: toVec3(uniforms.uTwSkyCol.value) };
    material.uniforms.uTwGndCol = { value: toVec3(uniforms.uTwGndCol.value) };
    material.uniforms.uTwUrbanGlow = { value: toVec3(uniforms.uTwUrbanGlow.value) };
    material.uniforms.uTwEnvParams = { value: toVec4(uniforms.uTwEnvParams.value) };
    // Share live references so runtime A/B/A toggle updates uniforms directly.
    uniforms.uTwFinishBlend = material.uniforms.uTwFinishBlend;
    uniforms.uTwSunDir = material.uniforms.uTwSunDir;
    uniforms.uTwSunCol = material.uniforms.uTwSunCol;
    uniforms.uTwSkyCol = material.uniforms.uTwSkyCol;
    uniforms.uTwGndCol = material.uniforms.uTwGndCol;
    uniforms.uTwUrbanGlow = material.uniforms.uTwUrbanGlow;
    uniforms.uTwEnvParams = material.uniforms.uTwEnvParams;
    material.fragmentShader = TW_LIVE_BRIDGE_GLSL + material.fragmentShader;
    material.needsUpdate = true;
    return true;
  }

  return {
    uniforms,
    glsl: TW_LIVE_BRIDGE_GLSL,
    get enabled() { return active; },
    get preset() { return currentPreset; },
    setEnabled,
    applyPreset,
    bindToMaterial,
    describe() {
      return {
        enabled: active,
        preset: currentPreset,
        blend: uniforms.uTwFinishBlend.value,
        extraDrawCalls: 0,
        extraTextures: 0,
        authorityMutated: false,
      };
    },
  };
}
