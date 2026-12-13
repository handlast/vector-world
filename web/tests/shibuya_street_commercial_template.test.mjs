import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import * as nodeModule from "node:module";
import {test} from "node:test";

if (typeof nodeModule.registerHooks === "function") {
  nodeModule.registerHooks({
    resolve(name, context, next) {
      if (name === "three") {
        return {url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true};
      }
      return next(name, context);
    },
  });
}

const {
  STREET_COMMERCIAL_STYLE_ID,
  STREET_COMMERCIAL_TEMPLATE_DEFAULTS,
  buildStreetCommercialProfile,
} = await import("../previews/shibuya-scramble/facades/street_commercial_template.js");
const {
  EKIMAE_MAIN_SOURCE_KEY,
  NISHIMURA_CORNER_SOURCE_KEY,
  STREET_COMMERCIAL_INSTANCES,
  computeRingAreaM2,
  isExcludedStreetCommercialPart,
  resolveStreetCommercialInstance,
} = await import("../previews/shibuya-scramble/facades/street_commercial_instances.js");
const {FACADE_PILOT, FACADE_PROFILES, facadeProfileFor} = await import("../previews/shibuya-scramble/facades/facade_profiles.js");
const {facadeShaderMaterial} = await import("../previews/shibuya-scramble/facades/facade_shader_material.js");
const {QFRONT_QS_EYE_SPEC, QFRONT_SOURCE_KEY} = await import("../previews/shibuya-scramble/facades/qfront_scramble_arc.js");
const {MAGNET_FORUM_VISION_SPEC, MAGNET_SOURCE_KEY} = await import("../previews/shibuya-scramble/facades/magnet_corner_sw.js");
const {buildMaterial1024LutData} = await import("../shibuya_materials_lut.js");

const layout = JSON.parse(
  readFileSync(new URL("../previews/shibuya-scramble/scramble_source_layout.json", import.meta.url), "utf8"),
);
const shaderSource = readFileSync(
  new URL("../previews/shibuya-scramble/facades/facade_shader_material.js", import.meta.url),
  "utf8",
);

test("Ekimae main building (Part idx=9) resolves to template while adjacent sliver (Part idx=10) is isolated", () => {
  const mainPart = layout.buildings[9];
  const sliverPart = layout.buildings[10];
  assert.equal(mainPart.source_key, EKIMAE_MAIN_SOURCE_KEY);
  assert.equal(sliverPart.source_key, EKIMAE_MAIN_SOURCE_KEY);
  assert.ok(computeRingAreaM2(mainPart.rings) > 900);
  assert.ok(computeRingAreaM2(sliverPart.rings) < 80);

  const mainProfile = resolveStreetCommercialInstance(mainPart, 9);
  assert.ok(mainProfile);
  assert.equal(mainProfile.style, STREET_COMMERCIAL_STYLE_ID);
  assert.equal(mainProfile.instanceId, "ekimae-main-part9");
  assert.equal(isExcludedStreetCommercialPart(mainPart, 9), false);

  // Adjacent sliver sharing the same source_key MUST stay unstyled gray
  assert.equal(resolveStreetCommercialInstance(sliverPart, 10), null);
  assert.equal(isExcludedStreetCommercialPart(sliverPart, 10), true);
});

test("Validation building (Part idx=16) applies via config only with clearly distinct aspect ratio and parameters", () => {
  const b1 = layout.buildings[9];
  const b2 = layout.buildings[16];
  assert.equal(b2.source_key, NISHIMURA_CORNER_SOURCE_KEY);
  assert.equal(b2.height, 24.1);
  assert.equal(b1.height, 35.1);

  const p1 = resolveStreetCommercialInstance(b1, 9);
  const p2 = resolveStreetCommercialInstance(b2, 16);
  assert.ok(p1 && p2);
  assert.equal(p2.instanceId, "nishimura-taiseido-part16");
  assert.equal(p2.style, STREET_COMMERCIAL_STYLE_ID);

  // Distinct proportions & materials so the two buildings share a family without looking copy-pasted
  assert.notEqual(p1.streetCommercial.podiumHeight, p2.streetCommercial.podiumHeight);
  assert.notEqual(p1.streetCommercial.podiumBay, p2.streetCommercial.podiumBay);
  assert.notEqual(p1.streetCommercial.upperPitch, p2.streetCommercial.upperPitch);
  assert.notEqual(p1.streetCommercial.upperBay, p2.streetCommercial.upperBay);
  assert.notEqual(p1.streetCommercial.windowWidthRatio, p2.streetCommercial.windowWidthRatio);
  assert.notEqual(p1.wall, p2.wall);
  assert.notEqual(p1.glass, p2.glass);
  assert.notEqual(p1.color, p2.color);

  // Exactly 2 buildings use the template (no neighborhood-wide batching)
  const matched = layout.buildings
    .map((b, idx) => ({idx, profile: resolveStreetCommercialInstance(b, idx)}))
    .filter((item) => item.profile !== null);
  assert.equal(matched.length, 2);
  assert.deepEqual(matched.map((m) => m.idx), [9, 16]);
});

test("All template and instance material slots reuse existing 0..127 registry IDs and shader has no building hardcoding", () => {
  assert.equal(STREET_COMMERCIAL_INSTANCES.length, 2);
  for (const inst of STREET_COMMERCIAL_INSTANCES) {
    const profile = buildStreetCommercialProfile(inst);
    for (const key of ["wall", "trim", "glass", "roof", "podiumWall", "podiumGlass"]) {
      assert.ok(Number.isInteger(profile[key]) && profile[key] >= 0 && profile[key] < 128, `${inst.id}.${key}`);
    }
    if (profile.entryAnchor) {
      assert.ok(Number.isInteger(profile.entryAnchor.materialId) && profile.entryAnchor.materialId < 128);
    }
    if (profile.signageBand) {
      assert.ok(Number.isInteger(profile.signageBand.materialId) && profile.signageBand.materialId < 128);
    }
  }

  // Validation rejects out-of-range material IDs or window ratios
  assert.throws(() => buildStreetCommercialProfile({wall: 128}), RangeError);
  assert.throws(() => buildStreetCommercialProfile({windowWidthRatio: 1.2}), RangeError);
  assert.ok(STREET_COMMERCIAL_TEMPLATE_DEFAULTS.podiumHeight > 0);

  // Shared shader must remain generic (no building keys or names hardcoded)
  assert.equal(shaderSource.includes(EKIMAE_MAIN_SOURCE_KEY), false);
  assert.equal(shaderSource.includes(NISHIMURA_CORNER_SOURCE_KEY), false);
  assert.equal(shaderSource.includes("ekimae"), false);
  assert.equal(shaderSource.includes("nishimura"), false);
});

test("QFRONT and MAGNET profiles and shader paths remain unaffected", () => {
  assert.equal(Object.keys(FACADE_PILOT).length, 4);
  const lut = buildMaterial1024LutData();

  const qfrontProfile = facadeProfileFor(QFRONT_SOURCE_KEY);
  const magnetProfile = facadeProfileFor(MAGNET_SOURCE_KEY);
  assert.equal(qfrontProfile.style, 0);
  assert.equal(magnetProfile.style, 1);
  assert.equal(qfrontProfile.streetCommercial, undefined);
  assert.equal(magnetProfile.streetCommercial, undefined);

  // Compile/construct materials for QFRONT, MAGNET, Ekimae, and Nishimura without throwing
  const qMat = facadeShaderMaterial(qfrontProfile, lut, 45.9, QFRONT_QS_EYE_SPEC);
  const mMat = facadeShaderMaterial(magnetProfile, lut, 34.2, MAGNET_FORUM_VISION_SPEC);
  const b1Mat = facadeShaderMaterial(resolveStreetCommercialInstance(layout.buildings[9], 9), lut, 35.1, null);
  const b2Mat = facadeShaderMaterial(resolveStreetCommercialInstance(layout.buildings[16], 16), lut, 24.1, null);
  assert.ok(qMat && mMat && b1Mat && b2Mat);
  assert.equal(FACADE_PROFILES["street-commercial"].style, STREET_COMMERCIAL_STYLE_ID);
});
