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
  QFRONT_ARC_POLYLINE,
  QFRONT_ARC_WALL_ID,
  QFRONT_QS_EYE_SPEC,
  QFRONT_SOURCE_KEY,
  attachEmptyFrontageArcU,
  attachQfrontScrambleArcU,
  buildPolylineSegments,
} = await import("../previews/shibuya-scramble/facades/qfront_scramble_arc.js");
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

test("QFRONT-W1-SCRAMBLE-ARC spec matches survey polyline and 13.1x7.4m bounded screen without inventing elevation precision", () => {
  const qfrontSurvey = survey.buildings.find(b => b.source_key === QFRONT_SOURCE_KEY);
  assert.ok(qfrontSurvey);
  const arcWall = qfrontSurvey.walls.find(w => w.wall_id === QFRONT_ARC_WALL_ID);
  assert.ok(arcWall);
  assert.deepEqual(QFRONT_ARC_POLYLINE, arcWall.world_span_xz);

  const {totalLength} = buildPolylineSegments(QFRONT_ARC_POLYLINE);
  assert.ok(Math.abs(totalLength - arcWall.wall_length_m) < 0.05);

  const [u0, u1] = QFRONT_QS_EYE_SPEC.uRange;
  const [y0, y1] = QFRONT_QS_EYE_SPEC.yRange;
  const arcSpanM = (u1 - u0) * totalLength;
  assert.ok(u0 > 0 && u1 < 1 && u0 < u1);
  assert.ok(Math.abs(arcSpanM - 13.1) < 0.05, `expected ~13.1m width, got ${arcSpanM}`);
  assert.ok(Math.abs((y1 - y0) - 7.4) < 0.05, `expected ~7.4m height, got ${y1 - y0}`);
  const sgn = arcWall.annotations.find(a => a.id === QFRONT_QS_EYE_SPEC.id);
  assert.ok(sgn);
  assert.ok(Math.abs(sgn.u_range[0] - u0) < 0.01 && Math.abs(sgn.u_range[1] - u1) < 0.01, "uRange must stay aligned with survey");
  assert.ok(Math.abs(sgn.height_range_m[0] - y0) < 0.1 && Math.abs(sgn.height_range_m[1] - y1) < 0.1, "yRange must stay aligned with survey");
  assert.equal(QFRONT_QS_EYE_SPEC.horizontalConfidence, "近似");
  assert.equal(QFRONT_QS_EYE_SPEC.elevationConfidence, "近似");
  assert.ok(Number.isInteger(QFRONT_QS_EYE_SPEC.screenMaterialId) && QFRONT_QS_EYE_SPEC.screenMaterialId < 128);
  assert.ok(Number.isInteger(QFRONT_QS_EYE_SPEC.frameMaterialId) && QFRONT_QS_EYE_SPEC.frameMaterialId < 128);
});

test("attachQfrontScrambleArcU preserves exact shell geometry, runs continuous u=0..1 across the 3 arc facets, and never activates side walls", () => {
  const qfront = layout.buildings.find(b => b.source_key === QFRONT_SOURCE_KEY);
  assert.ok(qfront);
  const geo = extrudeBuilding(qfront.rings, qfront.height);
  const pos = geo.getAttribute("position");
  const norm = geo.getAttribute("normal");
  const oldPos = pos.array.slice();
  const oldNorm = norm.array.slice();

  attachQfrontScrambleArcU(geo);
  assert.deepEqual(pos.array, oldPos);
  assert.deepEqual(norm.array, oldNorm);

  const arcU = geo.getAttribute("facadeArcU");
  assert.ok(arcU);
  let activeCount = 0, inactiveWallCount = 0;
  let minU = Infinity, maxU = -Infinity;
  for (let i = 0; i < pos.count; i++) {
    const active = arcU.getY(i);
    const u = arcU.getX(i);
    if (Math.abs(norm.getY(i)) > 0.5) {
      assert.equal(active, 0, "roof/cap must never activate frontage screen");
      continue;
    }
    const nx = norm.getX(i), nz = norm.getZ(i);
    if (active > 0.5) {
      activeCount++;
      assert.ok(u >= -1e-5 && u <= 1 + 1e-5);
      minU = Math.min(minU, u);
      maxU = Math.max(maxU, u);
      // Every active arc facet must face south/southwest toward the crossing (nz > 0.5),
      // never onto the ESE side wall (nx > 0.85), WNW side wall (nx < -0.85), or NNE back wall (nz < -0.5).
      assert.ok(nz > 0.5, `unexpected side/back wall normal (${nx}, ${nz}) marked active`);
    } else {
      inactiveWallCount++;
      assert.equal(u, -1);
    }
  }
  assert.ok(activeCount >= 18, "all 3 arc facets should have active triangles");
  assert.ok(inactiveWallCount >= 18, "side and back walls must remain inactive");
  assert.ok(minU < 0.01 && maxU > 0.99, `expected continuous u spanning 0..1, got ${minU}..${maxU}`);
});

test("other three pilot buildings stay untouched with zero active frontage arc vertices", () => {
  const lut = buildMaterial1024LutData();
  const others = layout.buildings.filter(b => b.source_key !== QFRONT_SOURCE_KEY && facadeProfileFor(b.source_key));
  assert.ok(others.length >= 3);
  for (const b of others) {
    const geo = extrudeBuilding(b.rings, b.height);
    attachEmptyFrontageArcU(geo);
    const arcU = geo.getAttribute("facadeArcU");
    for (let i = 0; i < arcU.count; i++) {
      assert.equal(arcU.getY(i), 0);
    }
    const mat = facadeShaderMaterial(facadeProfileFor(b.source_key), lut, b.height, null);
    assert.ok(mat);
  }
});
