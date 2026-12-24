import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { performance } from "node:perf_hooks";

import {
  VW160_BASE_COMMIT,
  VW160_PREV_COMMIT,
  FIELD_CAPABILITY_TABLE,
  CAPABILITY_BY_FIELD,
  validateStyleProfile,
  resolveRuntimeBindings,
  diffProfilesSameGeometry,
} from "../tools/VW-160-style-profile-validator.mjs";

const dataPath = new URL("../data/VW-160-neutral-style-profile.json", import.meta.url);
const fixture = JSON.parse(fs.readFileSync(dataPath, "utf8"));

test("VW-160 baseline matches repo HEAD and prev commit metadata", () => {
  assert.equal(fixture.baseCommit, VW160_BASE_COMMIT);
  assert.equal(fixture.prevCommit, VW160_PREV_COMMIT);
  assert.equal(fixture.baseline_default.bridge.preset, "night");
  assert.equal(fixture.baseline_default.bridge.enabled, true);
  assert.equal(fixture.baseline_default.bridge.blend, 1.0);
});

test("VW-160 baseline neutral profile passes strict validation", () => {
  const res = validateStyleProfile(fixture.baseline_default);
  assert.equal(res.valid, true, `unexpected errors: ${res.errors.join(", ")}`);
  assert.deepEqual(res.errors, []);
  // Unsupported GLSL-hardcoded fields are explicitly surfaced as UNKNOWN warnings.
  assert.ok(res.unknownFields.includes("material.roughnessScale"));
  assert.ok(res.unknownFields.includes("material.normalStrength"));
  assert.ok(res.unknownFields.includes("material.specularScale"));
  assert.ok(res.unknownFields.includes("material.metallicOverride"));
  assert.ok(res.unknownFields.includes("detail.liveLodFadeRange"));
});

test("VW-160 capability table never emits UNKNOWN fields into runtimeUniforms", () => {
  const bound = resolveRuntimeBindings(fixture.baseline_default);
  assert.equal(bound.actualGeometryParity, "UNTESTED");
  assert.equal(bound.actualExtraDrawCalls, "UNTESTED");
  assert.equal(bound.actualExtraTextures, "UNTESTED");
  for (const key of ["roughnessScale", "normalStrength", "specularScale", "metallicOverride", "liveLodFadeRange"]) {
    assert.equal(key in bound.expectedBridgeUniforms, false);
  }
  // Real VW-150 uniforms exist with expected types.
  assert.equal(bound.expectedBridgeUniforms.uTwFinishBlend, 1.0);
  assert.equal(bound.expectedBridgeUniforms.uTwSunDir.length, 3);
  assert.equal(bound.expectedBridgeUniforms.uTwEnvParams.length, 4);
  assert.equal(bound.expectedBridgeUniforms.uVoxelBevelAo, undefined);
  assert.equal(bound.proposalOnly.voxelBevelAo, 1.0);
  // Check capability statuses match reality.
  assert.equal(CAPABILITY_BY_FIELD["material.roughnessScale"].status, "UNKNOWN");
  assert.equal(CAPABILITY_BY_FIELD["material.normalStrength"].status, "UNKNOWN");
  assert.equal(CAPABILITY_BY_FIELD["bridge.blend"].status, "PRESET_DERIVED");
  assert.equal(CAPABILITY_BY_FIELD["palette.roleHexMap"].status, "PROPOSAL_ONLY");
  assert.equal(CAPABILITY_BY_FIELD["detail.cityFeatureFlags"].status, "SUPPORTED_PREVIEW_FLAG");
  assert.ok(FIELD_CAPABILITY_TABLE.length >= 25);
});

test("VW-160 rejects fake runtime claims for UNKNOWN fields (counterexample)", () => {
  const bad = structuredClone(fixture.baseline_default);
  bad.material.roughnessScale = 0.45;
  bad.material.normalStrength = 1.5;
  bad.palette.liveRoleAlbedoOverride = { wall: "#ffffff" };
  bad.detail.liveLodFadeRange = [20, 120];
  const res = validateStyleProfile(bad, { rejectUnknownAsRuntime: true });
  assert.equal(res.valid, false);
  assert.ok(res.errors.some((e) => e.includes("material.roughnessScale")));
  assert.ok(res.errors.some((e) => e.includes("material.normalStrength")));
  assert.ok(res.errors.some((e) => e.includes("palette.liveRoleAlbedoOverride")));
  assert.ok(res.errors.some((e) => e.includes("detail.liveLodFadeRange")));
});

test("VW-160 rejects out-of-range, non-finite, bad-preset, and invalid-hex inputs", () => {
  const bad = structuredClone(fixture.baseline_default);
  bad.bridge.blend = 1.5;
  bad.bridge.preset = "cyberpunk";
  bad.lighting.sunDir = [1, 1, 1]; // not unit length
  bad.lighting.ambI = Number.NaN;
  bad.lighting.fogNear = 100;
  bad.lighting.fogFar = 50;
  bad.renderer.voxelBevelAo = 3.0;
  bad.palette.roleHexMap.wall = "not-a-hex";
  bad.detail.cityFeatureFlags.fakeFlag = true;
  const res = validateStyleProfile(bad);
  assert.equal(res.valid, false);
  assert.ok(res.errors.length >= 8, `expected >= 8 errors, got ${res.errors.length}`);
});

test("VW-160 same-geometry A/B diff verifies rollback and dusk preset deltas", () => {
  const t0 = performance.now();
  const abRollback = diffProfilesSameGeometry(
    fixture.baseline_default,
    fixture.neutral_ab_variants.tw_finish_off_rollback,
  );
  const abDusk = diffProfilesSameGeometry(
    fixture.baseline_default,
    fixture.neutral_ab_variants.tw_dusk_existing_preset,
  );
  const elapsedMs = performance.now() - t0;

  assert.equal(abRollback.sameGeometryInvariant, "UNTESTED");
  assert.equal(abRollback.expectedBridgeDeltas.length, 7);
  assert.equal(abRollback.publicEntries[1].includes("twFinish=0"),true);
  assert.deepEqual(resolveRuntimeBindings(fixture.neutral_ab_variants.tw_finish_off_rollback).expectedBridgeUniforms,{});
  assert.equal(abRollback.previewDeltas.length,0);
  assert.equal(abRollback.paletteDeltas.length,0);
  assert.equal(abDusk.sameGeometryInvariant,"UNTESTED");
  assert.ok(abDusk.expectedBridgeDeltas.length>=5);
  assert.ok(abDusk.previewDeltas.length>=3);
  assert.equal(abDusk.actualExtraDrawCalls,"UNTESTED");
  assert.equal(abDusk.actualExtraTextures,"UNTESTED");
  assert.ok(elapsedMs<200);
});

test("rejects arbitrary public blend, preset mismatch and undeclared geometry/slot inputs",()=>{
 for (const mutate of [
   x=>x.bridge.blend=.25,
   x=>x.lighting.sunCol=[8,0,0],
   x=>x.bridge.preset="day",
   x=>x.geometry={doorWidth:10},
   x=>x.materialRoles={vectorSlotToTwSem:[99]},
 ]) {
   const x=structuredClone(fixture.baseline_default);mutate(x);
   assert.equal(validateStyleProfile(x).valid,false);
   assert.throws(()=>resolveRuntimeBindings(x));
 }
});
test("real public controls match live bridge constructor and don't send proposal/preview uniforms",async()=>{
 const {createTwLiveMaterialBridge}=await import("../web/tw_live_material_bridge.js");
 const {isTwFinishEnabled}=await import("../web/playtest_modes.js");
 assert.equal(isTwFinishEnabled(new URLSearchParams(),"shibuya_ward_2025"),true);
 assert.equal(isTwFinishEnabled(new URLSearchParams("twFinish=0"),"shibuya_ward_2025"),false);
 assert.equal(isTwFinishEnabled(new URLSearchParams(),"other"),false);
 const x=structuredClone(fixture.baseline_default);x.lighting.fogCol=[2,0,0];x.renderer.voxelBevelAo=.1;
 const b=resolveRuntimeBindings(x);
 const actual=createTwLiveMaterialBridge({preset:"night",enabled:true});
 assert.deepEqual(b.expectedBridgeUniforms,Object.fromEntries(Object.entries(actual.uniforms).map(([k,v])=>[k,v.value])));
 assert.equal(b.expectedBridgeUniforms.uFogColor,undefined);
 assert.equal(b.expectedBridgeUniforms.uVoxelBevelAo,undefined);
 assert.equal(b.expectedBridgeUniforms.uHorCol,undefined);
 assert.deepEqual(b.proposalOnly.fogCol,[2,0,0]);
 assert.equal(b.publicEntry.includes("fogCol"),false);
 assert.equal(b.status,"OFFLINE_EXPECTED_ONLY");
});
