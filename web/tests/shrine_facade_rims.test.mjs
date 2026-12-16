import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({ resolve(name, context, next) {
  if (name === "three") return {
    url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href,
    shortCircuit: true,
  };
  return next(name, context);
}});
const THREE = await import("three");
const { SurfaceCutFx } = await import("../surface_cut_fx.js");

test("Shrine sweep is continuous across adjacent faces and disappears with its backing cells", () => {
  const layer = {geometry: {instanceCount: 3}, colorArray: new Uint8Array(12).fill(255),
    surveyCovered: new Uint8Array(3).fill(1)};
  const fx = new SurfaceCutFx(new THREE.Scene(), layer);
  const quad = x => [[x,1,0],[x+1,1,0],[x+1,1.3,0],[x,1.3,0]];
  const cuts = [{id:5, profile:"shrine_rim", normal:[0,0,1], polygons:{1:quad(0), 2:quad(1)}}];
  fx.sync(cuts, 50);
  assert.equal(fx.mesh.visible, false); // VEC1 not yet arrived
  layer.surveyCovered.fill(0);
  fx.sync(cuts, 100);
  const g = fx.mesh.geometry;
  const {scoring} = g.attributes;
  assert.equal(scoring.count, 12);
  assert.deepEqual([0,1,6,7].map(i=>scoring.getZ(i)), [3,3.5,3.5,4]);
  fx.sync(cuts, 150);
  assert.equal(fx.mesh.geometry, g);
  fx.update(700);
  assert.equal(fx.sparks.visible, false);
  assert.equal(fx.mesh.visible, true);
  layer.colorArray[7] = 0;
  fx.sync(cuts, 800);
  assert.equal(fx.mesh.geometry.attributes.position.count, 6);
  assert.equal(fx.sparks.visible, false);
  fx.sync([], 900);
  assert.equal(fx.mesh.visible, false);
});
