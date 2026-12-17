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

  // Promote macro:774.6:5.0:48.2:40.3:82.6 -> both skyline and chunk shell must hide it immediately
  renderer.setPromotedIds(["macro:774.6:5.0:48.2:40.3:82.6"]);
  assert.equal(renderer.skylineMesh, null);
  assert.equal(renderer.chunkMeshes.get("3,0").geometry.instanceCount, 1);
  assert.equal(renderer.buildingCount, 1);

  // Demote -> old shell cleanly restores
  renderer.setPromotedIds([]);
  assert.equal(renderer.skylineMesh.geometry.instanceCount, 1);
  assert.equal(renderer.chunkMeshes.get("3,0").geometry.instanceCount, 2);
  assert.equal(renderer.buildingCount, 3);
});

test("MacroCityRenderer keeps co-located Docomo podium and tower distinct by canonical component ID", () => {
  const renderer = new MacroCityRenderer(new THREE.Scene());
  const podium = [140.0, -2520.0, 52.0, 52.0, 185.0, 5, 0.35];
  const tower = [140.0, -2520.0, 26.0, 26.0, 240.0, 5, 0.36];
  assert.notEqual(renderer._macroId(podium), renderer._macroId(tower));
  renderer.loadManifest({
    extent: 5000,
    seed: 1,
    total_buildings: 2,
    skyline: [podium, tower],
    chunks: { "0,-10": [podium, tower] },
    parks: [],
    corridors: [],
    landmarks: [],
  });
  renderer.setPromotedIds(["macro:140.0:-2520.0:26.0:26.0:240.0"]);
  assert.equal(renderer.chunkMeshes.get("0,-10").geometry.instanceCount, 1);
  assert.equal(renderer.skylineMesh.geometry.instanceCount, 1);
});

test("MacroCityRenderer far-LOD damaged shell preserves breach opening and intact ground-floor neighbor walls", () => {
  const renderer = new MacroCityRenderer(new THREE.Scene());
  const b1 = [774.6, 5.0, 48.2, 40.3, 82.6, 0, 0.42];
  renderer.loadManifest({
    extent: 5000,
    seed: 1,
    total_buildings: 1,
    skyline: [],
    chunks: { "3,0": [b1] },
    parks: [],
    corridors: [],
    landmarks: [],
  });
  renderer.setDamagedShells({
    "macro:774.6:5.0:48.2:40.3:82.6": {
      breach_top: 4.5,
      damaged_ratio: 0.08,
      openings: [[750.5, 754.9, -1.7, 11.7, 4.5]],
    },
  });
  const boxes = renderer._filterUnpromoted([b1]);
  // Upper intact torso + intact ground-floor strips (east/north/south), leaving west breach open
  assert.ok(boxes.length >= 3, `Expected upper + intact ground strips, got ${boxes.length}`);
  const groundBoxes = boxes.filter((b) => (b[7] ?? 0) <= 0);
  assert.ok(groundBoxes.length >= 2, "Intact ground-floor neighbor walls must stay rendered");
  const covers = (px, pz) => groundBoxes.some(([bx, bz, bw, bd]) =>
    Math.abs(px - bx) <= bw * 0.5 && Math.abs(pz - bz) <= bd * 0.5
  );
  assert.equal(covers(752.5, 5.0), false, "Breach opening must NOT be patched over in far-LOD");
  assert.equal(covers(752.5, 21.0), true, "Intact north neighbor wall (z=21.0) must stay rendered");
  assert.equal(covers(752.5, -10.0), true, "Intact south neighbor wall (z=-10.0) must stay rendered");
});

test("MacroCityRenderer carves two separate far-LOD breaches individually without erasing the intact wall between them", () => {
  const renderer = new MacroCityRenderer(new THREE.Scene());
  const b1 = [774.6, 5.0, 48.2, 40.3, 82.6, 0, 0.42];
  renderer.loadManifest({
    extent: 5000,
    seed: 1,
    total_buildings: 1,
    skyline: [],
    chunks: { "3,0": [b1] },
    parks: [],
    corridors: [],
    landmarks: [],
  });
  renderer.setDamagedShells({
    "macro:774.6:5.0:48.2:40.3:82.6": {
      breach_top: 4.5,
      damaged_ratio: 0.14,
      openings: [
        [750.5, 754.9, -11.0, -5.0, 4.5],
        [750.5, 754.9, 13.0, 19.0, 4.5],
      ],
    },
  });
  const boxes = renderer._filterUnpromoted([b1]);
  const groundBoxes = boxes.filter((b) => (b[7] ?? 0) <= 0);
  const covers = (px, pz) => groundBoxes.some(([bx, bz, bw, bd]) =>
    Math.abs(px - bx) <= bw * 0.5 && Math.abs(pz - bz) <= bd * 0.5
  );
  assert.equal(covers(752.5, -8.0), false, "South breach must stay open in far-LOD");
  assert.equal(covers(752.5, 16.0), false, "North breach must stay open in far-LOD");
  assert.equal(covers(752.5, 4.0), true, "Intact middle wall between two separate breaches must remain rendered");
  assert.equal(covers(752.5, -13.5), true, "Outer south intact wall must remain rendered");
  assert.equal(covers(752.5, 22.0), true, "Outer north intact wall must remain rendered");
});

test("MacroCityRenderer slices unequal-height far-LOD openings by individual height without erasing the shorter opening's lintel wall", () => {
  const renderer = new MacroCityRenderer(new THREE.Scene());
  const b1 = [774.6, 5.0, 48.2, 40.3, 82.6, 0, 0.42];
  renderer.loadManifest({
    extent: 5000,
    seed: 1,
    total_buildings: 1,
    skyline: [],
    chunks: { "3,0": [b1] },
    parks: [],
    corridors: [],
    landmarks: [],
  });
  renderer.setDamagedShells({
    "macro:774.6:5.0:48.2:40.3:82.6": {
      breach_top: 5.2,
      damaged_ratio: 0.14,
      openings: [
        [750.5, 754.9, -11.0, -5.0, 2.4],
        [750.5, 754.9, 13.0, 19.0, 5.2],
      ],
    },
  });
  const boxes = renderer._filterUnpromoted([b1]);
  const covers3D = (px, py, pz) => boxes.some(([bx, bz, bw, bd, h, , , yBaseRaw]) => {
    const yBase = yBaseRaw !== undefined ? yBaseRaw : -0.5;
    return Math.abs(px - bx) <= bw * 0.5 &&
      Math.abs(pz - bz) <= bd * 0.5 &&
      py >= yBase && py <= yBase + h;
  });
  assert.equal(covers3D(752.5, 1.2, -8.0), false, "Short 2.4m breach must stay open below 2.4m");
  assert.equal(covers3D(752.5, 3.5, -8.0), true, "Intact lintel wall above short 2.4m breach must remain rendered (no invisible wall)");
  assert.equal(covers3D(752.5, 1.2, 16.0), false, "Tall 5.2m breach must stay open at ground level");
  assert.equal(covers3D(752.5, 3.5, 16.0), false, "Tall 5.2m breach must stay open at y=3.5m");
  assert.equal(covers3D(752.5, 6.0, 16.0), true, "Upper torso above tall 5.2m breach must remain rendered");
  assert.equal(covers3D(752.5, 1.2, 4.0), true, "Intact middle wall must remain rendered at y=1.2m");
  assert.equal(covers3D(752.5, 3.5, 4.0), true, "Intact middle wall must remain rendered at y=3.5m");
  assert.equal(covers3D(752.5, 1.2, -13.5), true, "Outer south intact wall must remain rendered");
  assert.equal(covers3D(752.5, 1.2, 22.0), true, "Outer north intact wall must remain rendered");
});
