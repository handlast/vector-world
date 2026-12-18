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

const THREE = await import("three");
const {
  MAGNET_CORNER_POLYLINE,
  MAGNET_CORNER_WALL_ID,
  MAGNET_FORUM_VISION_SPEC,
  MAGNET_SOURCE_KEY,
  attachMagnetCornerSwU,
} = await import("../previews/shibuya-scramble/facades/magnet_corner_sw.js");
const {buildPolylineSegments} = await import("../previews/shibuya-scramble/facades/qfront_scramble_arc.js");
const {facadeProfileFor} = await import("../previews/shibuya-scramble/facades/facade_profiles.js");
const {facadeShaderMaterial} = await import("../previews/shibuya-scramble/facades/facade_shader_material.js");
const {buildMaterial1024LutData} = await import("../shibuya_materials_lut.js");

const layout = JSON.parse(readFileSync(new URL("../previews/shibuya-scramble/scramble_source_layout.json", import.meta.url), "utf8"));
const survey = JSON.parse(readFileSync(new URL("../../data/city-surveys/shibuya-scramble/facade-reference/frontage_annotations.json", import.meta.url), "utf8"));

function extrudeBuilding([outer, ...holes], height) {
  const coords = ring => ring.map(([x, z]) => new THREE.Vector2(x, -z));
  const shape = new THREE.Shape(coords(outer));
  shape.holes = holes.map(ring => new THREE.Path(coords(ring)));
  const geo = new THREE.ExtrudeGeometry(shape, {depth: height, bevelEnabled: false});
  geo.rotateX(-Math.PI / 2);
  return geo;
}

test("MAGNET-W1-CORNER-SW spec matches survey chamfer, 8.64x4.80m OOH size, and marks unmeasured position approximate", () => {
  const magnetSurvey = survey.buildings.find(b => b.source_key === MAGNET_SOURCE_KEY);
  assert.ok(magnetSurvey);
  const cornerWall = magnetSurvey.walls.find(w => w.wall_id === MAGNET_CORNER_WALL_ID);
  assert.ok(cornerWall);
  assert.deepEqual(MAGNET_CORNER_POLYLINE, cornerWall.world_span_xz);

  const {totalLength} = buildPolylineSegments(MAGNET_CORNER_POLYLINE);
  assert.ok(Math.abs(totalLength - cornerWall.wall_length_m) < 0.05);

  const [u0, u1] = MAGNET_FORUM_VISION_SPEC.uRange;
  const [y0, y1] = MAGNET_FORUM_VISION_SPEC.yRange;
  const widthM = (u1 - u0) * totalLength;
  assert.ok(u0 > 0 && u1 < 1 && u0 < u1);
  assert.ok(Math.abs(widthM - 8.64) < 0.05, `expected ~8.64m width, got ${widthM}`);
  assert.ok(Math.abs((y1 - y0) - 4.8) < 0.05, `expected ~4.80m height, got ${y1 - y0}`);

  const sgn = cornerWall.annotations.find(a => a.id === MAGNET_FORUM_VISION_SPEC.id);
  assert.ok(sgn);
  assert.ok(Math.abs(sgn.u_range[0] - u0) < 0.01 && Math.abs(sgn.u_range[1] - u1) < 0.01, "uRange must stay aligned with survey");
  assert.ok(Math.abs(sgn.height_range_m[0] - y0) < 0.1 && Math.abs(sgn.height_range_m[1] - y1) < 0.1, "yRange must stay aligned with survey");
  assert.equal(MAGNET_FORUM_VISION_SPEC.horizontalConfidence, "近似");
  assert.equal(MAGNET_FORUM_VISION_SPEC.elevationConfidence, "近似");
  assert.ok(Number.isInteger(MAGNET_FORUM_VISION_SPEC.screenMaterialId) && MAGNET_FORUM_VISION_SPEC.screenMaterialId < 128);
  assert.ok(Number.isInteger(MAGNET_FORUM_VISION_SPEC.frameMaterialId) && MAGNET_FORUM_VISION_SPEC.frameMaterialId < 128);
});

test("attachMagnetCornerSwU preserves shell geometry and activates ONLY the SW chamfer wall", () => {
  const magnet = layout.buildings.find(b => b.source_key === MAGNET_SOURCE_KEY);
  assert.ok(magnet);
  const geo = extrudeBuilding(magnet.rings, magnet.height);
  const pos = geo.getAttribute("position");
  const norm = geo.getAttribute("normal");
  const oldPos = pos.array.slice();
  const oldNorm = norm.array.slice();

  attachMagnetCornerSwU(geo);
  assert.deepEqual(pos.array, oldPos);
  assert.deepEqual(norm.array, oldNorm);

  const arcU = geo.getAttribute("facadeArcU");
  let activeCount = 0, inactiveWallCount = 0;
  let minU = Infinity, maxU = -Infinity;
  for (let i = 0; i < pos.count; i++) {
    const active = arcU.getY(i);
    const u = arcU.getX(i);
    if (Math.abs(norm.getY(i)) > 0.5) {
      assert.equal(active, 0, "roof/cap must never activate screen");
      continue;
    }
    const nx = norm.getX(i), nz = norm.getZ(i);
    if (active > 0.5) {
      activeCount++;
      assert.ok(u >= -1e-5 && u <= 1 + 1e-5);
      minU = Math.min(minU, u);
      maxU = Math.max(maxU, u);
      // Must strictly face SW (nx < -0.5, nz > 0.5), never S, WNW, E, or N walls.
      assert.ok(nx < -0.5 && nz > 0.5, `unexpected wall normal (${nx}, ${nz}) marked active`);
    } else {
      inactiveWallCount++;
      assert.equal(u, -1);
    }
  }
  assert.ok(activeCount >= 6, "SW chamfer wall should have active triangles");
  assert.ok(inactiveWallCount >= 30, "all non-SW walls must stay inactive");
  assert.ok(minU < 0.01 && maxU > 0.99, `expected full u=0..1 span on SW chamfer, got ${minU}..${maxU}`);

  const lut = buildMaterial1024LutData();
  const mat = facadeShaderMaterial(facadeProfileFor(MAGNET_SOURCE_KEY), lut, magnet.height, MAGNET_FORUM_VISION_SPEC);
  assert.ok(mat);
});
