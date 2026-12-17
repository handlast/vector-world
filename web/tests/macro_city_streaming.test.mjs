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
const { MacroCityRenderer } = await import("../macro_city_renderer.js");

test("culls only the chunks outside the camera and restores them when looking around", () => {
  const renderer = new MacroCityRenderer(new THREE.Scene());
  renderer.applyChunkDelta({add: {
    "0,-1": [[0,-40,10,6,20,0,0]],
    "1,0": [[512,20,8,14,25,0,0]],
  }});
  const camera = new THREE.PerspectiveCamera(60, 1, .1, 1500);
  camera.position.set(0, 10, 0);
  const visible = (x,z) => {
    camera.lookAt(x, 10, z);
    camera.updateMatrixWorld();
    const frustum = new THREE.Frustum().setFromProjectionMatrix(
      new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    return [...renderer.chunkMeshes].filter(([,m]) => frustum.intersectsObject(m)).map(([k]) => k);
  };
  assert.deepEqual(visible(0, -40), ["0,-1"]);
  assert.deepEqual(visible(512, 20), ["1,0"]);
  const geo = renderer.chunkMeshes.get("0,-1").geometry;
  assert.ok(geo.boundingBox.containsPoint(new THREE.Vector3(-5, -.5, -43)));
  assert.ok(geo.boundingBox.containsPoint(new THREE.Vector3(5, 19.5, -37)));
  let disposed = false;
  geo.addEventListener("dispose", () => { disposed = true; });
  renderer.applyChunkDelta({remove:["0,-1"]});
  assert.equal(disposed, true);
  assert.equal(renderer.buildingCount, 1);
});

test("a reset can reload the same city manifest and frees old ground", () => {
  const renderer = new MacroCityRenderer(new THREE.Scene());
  const manifest = {extent:5000, seed:1, total_buildings:1, chunks: {"0,0":[[10,10,4,4,6,0,0]]}};
  renderer.loadManifest(manifest);
  let disposed = 0;
  const ground = renderer.groundGroup.children[0];
  ground.geometry.addEventListener("dispose", () => disposed++);
  ground.material.addEventListener("dispose", () => disposed++);
  renderer.clear();
  assert.equal(disposed, 2);
  renderer.loadManifest(manifest);
  assert.equal(renderer.buildingCount, 1);
});

test("MacroCityRenderer.setPromotedIds hides promoted outer building shells in both chunks and skyline", () => {
  const scene = new THREE.Scene();
  const renderer = new MacroCityRenderer(scene);
  const b1 = [774.6, 5.0, 48.2, 40.3, 82.6, 0, 0.42];
  const b2 = [840.0, 5.0, 30.0, 28.0, 40.0, 1, 0.15];
  renderer.loadManifest({
    extent: 5000,
    seed: 1,
    total_buildings: 2,
    skyline: [b1],
    chunks: { "3,0": [b1, b2] },
    parks: [],
    corridors: [],
    landmarks: [],
  });
  assert.equal(renderer.skylineMesh.geometry.instanceCount, 1);
  assert.equal(renderer.chunkMeshes.get("3,0").geometry.instanceCount, 2);
  assert.equal(renderer.buildingCount, 3);

  // Promote macro:774.6:5.0 -> both skyline and chunk shell must hide it immediately
  renderer.setPromotedIds(["macro:774.6:5.0"]);
  assert.equal(renderer.skylineMesh, null);
  assert.equal(renderer.chunkMeshes.get("3,0").geometry.instanceCount, 1);
  assert.equal(renderer.buildingCount, 1);

  // Demote -> old shell cleanly restores
  renderer.setPromotedIds([]);
  assert.equal(renderer.skylineMesh.geometry.instanceCount, 1);
  assert.equal(renderer.chunkMeshes.get("3,0").geometry.instanceCount, 2);
  assert.equal(renderer.buildingCount, 3);
});
