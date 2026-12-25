import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import {
  TW_BRIDGE_PRESETS,
  TW_DEFAULT_PRESET,
  TW_LIVE_BRIDGE_GLSL,
  CITY_SEM,
  mapVectorMaterialToTwSem,
  resolveTwPreset,
  getTwPresetParams,
  createTwLiveMaterialBridge,
} from "../tw_live_material_bridge.js";

test("TW live bridge reuses existing TW city presets and defaults to night", () => {
  assert.deepEqual([...TW_BRIDGE_PRESETS].sort(), ["day", "dusk", "night"]);
  assert.equal(resolveTwPreset("day"), "day");
  assert.equal(resolveTwPreset("dusk"), "dusk");
  assert.equal(resolveTwPreset("night"), "night");
  assert.equal(resolveTwPreset("unknown"), TW_DEFAULT_PRESET);
  assert.equal(resolveTwPreset(null), TW_DEFAULT_PRESET);

  const night = getTwPresetParams("night");
  assert.equal(night.sunDir.length, 3);
  assert.ok(night.wetness > 0.3);
  assert.equal(night.lampOn, 1.0);
});

test("maps formal renderer material families to TW semantic roles and keeps water/foliage native", () => {
  assert.equal(mapVectorMaterialToTwSem(0), CITY_SEM.CONCRETE);
  assert.equal(mapVectorMaterialToTwSem(7), CITY_SEM.CONCRETE);
  assert.equal(mapVectorMaterialToTwSem(8), CITY_SEM.GLASS);
  assert.equal(mapVectorMaterialToTwSem(12), CITY_SEM.GLASS);
  assert.equal(mapVectorMaterialToTwSem(13), -1); // water stays native
  assert.equal(mapVectorMaterialToTwSem(14), -1); // water stays native
  assert.equal(mapVectorMaterialToTwSem(15), CITY_SEM.ASPHALT);
  assert.equal(mapVectorMaterialToTwSem(16), CITY_SEM.SIGN_EMIS);
  assert.equal(mapVectorMaterialToTwSem(24), CITY_SEM.METAL);
  assert.equal(mapVectorMaterialToTwSem(32), CITY_SEM.ASPHALT);
  assert.equal(mapVectorMaterialToTwSem(34), CITY_SEM.PAINT);
  assert.equal(mapVectorMaterialToTwSem(35), CITY_SEM.SIDEWALK);
  assert.equal(mapVectorMaterialToTwSem(40), CITY_SEM.CLADDING);
  assert.equal(mapVectorMaterialToTwSem(48), CITY_SEM.CLADDING);
  assert.equal(mapVectorMaterialToTwSem(52), CITY_SEM.WOOD_ACCENT);
  assert.equal(mapVectorMaterialToTwSem(59), CITY_SEM.BARK);
  assert.equal(mapVectorMaterialToTwSem(56), -1); // foliage stays native
  assert.equal(mapVectorMaterialToTwSem(60), -1); // turf stays native
  assert.equal(mapVectorMaterialToTwSem(-1), -1);
  assert.equal(mapVectorMaterialToTwSem(64), -1);
  for (const invalid of [NaN, undefined, null, 52.5, Infinity, "52"]) assert.equal(mapVectorMaterialToTwSem(invalid), -1);
});

test("GLSL snippet enforces zero extra textures, cut-face guard, and rollback blend", () => {
  assert.match(TW_LIVE_BRIDGE_GLSL, /vec3 twApplyLiveFinish\(/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /vec3 twBumpN\(/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /float twFbmL\(/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /uniform float uTwFinishBlend;/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /\(surfState & 4\) == 0/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /if \(blend < 0\.001 \|\| dist >= 195\.0 \|\| \(surfState & 4\) != 0\) return baseLit;/);
  assert.doesNotMatch(TW_LIVE_BRIDGE_GLSL, /sampler2D|sampler3D|samplerCube/);
  assert.doesNotMatch(TW_LIVE_BRIDGE_GLSL, /fract\(uv\.x \* 8\.0\)|float pw = 2.4|float tw = 0.48|smoothstep\(2.4, 0/);
});

test("bindToMaterial is idempotent and supports A/B/A toggle and preset switch", () => {
  const bridge = createTwLiveMaterialBridge({ preset: "night", enabled: false });
  assert.equal(bridge.enabled, false);
  assert.equal(bridge.describe().blend, 0.0);
  assert.equal(bridge.describe().extraDrawCalls, 0);
  assert.equal(bridge.describe().extraTextures, 0);
  assert.equal(bridge.describe().authorityMutated, false);

  const mockMat = {
    defines: {},
    uniforms: {},
    fragmentShader: "void main() {}",
    needsUpdate: false,
  };
  assert.equal(bridge.bindToMaterial(mockMat, null), true);
  assert.equal(mockMat.defines.TW_LIVE_FINISH, 1);
  assert.equal(mockMat.needsUpdate, true);
  assert.equal(mockMat.uniforms.uTwFinishBlend.value, 0.0);

  // Idempotent second bind
  assert.equal(bridge.bindToMaterial(mockMat, null), false);

  // A/B/A toggle reflects immediately on bound material uniform
  assert.equal(bridge.setEnabled(true), true);
  assert.equal(mockMat.uniforms.uTwFinishBlend.value, 1.0);
  assert.equal(bridge.setEnabled(false), false);
  assert.equal(mockMat.uniforms.uTwFinishBlend.value, 0.0);

  // Preset switch updates live uniforms
  const day = bridge.applyPreset("day");
  assert.equal(bridge.preset, "day");
  assert.equal(mockMat.uniforms.uTwEnvParams.value[0], day.wetness);
});

test("live wiring respects Ward default and explicit disable and never binds to actorLayer or fractures", () => {
  const vr = fs.readFileSync(new URL("../vector_renderer.js", import.meta.url), "utf8");
  const arena = fs.readFileSync(new URL("../anime_arena.js", import.meta.url), "utf8");
  const modes = fs.readFileSync(new URL("../playtest_modes.js", import.meta.url), "utf8");

  assert.match(vr, /#ifdef TW_LIVE_FINISH\s+lit = twApplyLiveFinish\(/);
  assert.match(vr, /this\.envLayer\.fillMaterial;\s+const activateTw = bridge/);
  assert.doesNotMatch(vr, /actorLayer\.fillMaterial[\s\S]{0,120}bindToMaterial/);
  assert.match(arena, /const useTwFinish = isTwFinishEnabled\(route, currentScene\);/);
  assert.match(modes, /key:\s*"twFinish"/);
});

test("live bridge distinguishes ceramic glaze from fired brick and preserves soffit AO without extra textures", () => {
  assert.match(TW_LIVE_BRIDGE_GLSL, /float isBrick = mIdx >= 48 \? 1\.0 : 0\.0;/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /float soffitAO = smoothstep\(-0\.25, -0\.85, Ng\.y\)/);
  assert.match(TW_LIVE_BRIDGE_GLSL, /float horBand = exp\(-abs\(R\.y\)/);
});

