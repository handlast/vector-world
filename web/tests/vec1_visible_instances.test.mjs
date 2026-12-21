import assert from "node:assert/strict";
import test from "node:test";
import { registerHooks } from "node:module";

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three")
      return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    return next(specifier, context);
  },
});
const { Scene, PerspectiveCamera } = await import("three");
const { VectorArenaRenderer } = await import("../vector_renderer.js");

function full(points) {
  const n = points.length;
  const bytes = new ArrayBuffer(24 + n * 17);
  new Uint32Array(bytes, 0, 6).set([0x31434556, 1 | 4, n, n, 0, 0]);
  new Float32Array(bytes, 24, n * 3).set(points.flat());
  const colors = new Uint8Array(bytes, 24 + n * 12, n * 4);
  const materials = new Uint8Array(bytes, 24 + n * 16, n);
  for (let i = 0; i < n; ++i) {
    colors.set([i, 2, 3, 50], 4 * i);
    materials[i] = 40 + i;
  }
  return bytes;
}

function delta(n, idx, pos, scale) {
  const bytes = new ArrayBuffer(44);
  new Uint32Array(bytes, 0, 7).set([0x31434556, 0, n, 1, 0, 0, idx]);
  new Float32Array(bytes, 28, 3).set(pos);
  new Uint8Array(bytes, 40, 4).set([idx, 4, 5, scale]);
  return bytes;
}

const ids = geometry => Array.from({ length: geometry.instanceCount },
  (_, i) => geometry.attributes.instanceColorScale.array[i * 4]);

test("VEC1 view compaction preserves original slot order, attributes and wide floor edges", () => {
  const arena = new VectorArenaRenderer(new Scene());
  const camera = new PerspectiveCamera(90, 1, 0.05, 500);
  assert.ok(arena.applyBinaryFrame(full([[0,0,-5], [0,0,50], [0,0,-111], [15,0,-10], [25,0,-10]])));
  const layer = arena.envLayer;
  layer.outerFloorArray[3] = 2;
  arena.prepareView(camera);
  const fill = layer.fillMesh.geometry, outline = layer.outlineMesh.geometry;
  assert.deepEqual(ids(fill), [0, 2, 3]);
  assert.deepEqual(ids(outline), [0, 3]);
  assert.deepEqual([...fill.attributes.instanceMaterial.array.slice(0, 3)], [40, 42, 43]);
  assert.equal(fill.attributes.instanceOuterFloor.array[2], 2);
  const first = fill.attributes.instancePos.version;
  arena.prepareView(camera);
  assert.equal(fill.attributes.instancePos.version, first, "stationary view shouldn't re-upload");
  camera.rotation.y = Math.PI;
  arena.prepareView(camera);
  assert.deepEqual(ids(fill), [1]);
  assert.deepEqual(ids(outline), [1]);
  assert.equal(layer.geometry.instanceCount, 5);
  assert.equal(layer.posArray[2], -5);
});

test("VEC1 movement, removal and reset update both draws without losing offscreen deltas", () => {
  const arena = new VectorArenaRenderer(new Scene());
  const camera = new PerspectiveCamera(90, 1, 0.05, 500);
  arena.applyBinaryFrame(full([[0,0,-5], [0,0,40], [0,0,-40]]));
  const layer = arena.envLayer;
  arena.prepareView(camera);
  assert.ok(arena.applyBinaryFrame(delta(3, 0, [0,0,-5], 0)));
  assert.ok(arena.applyBinaryFrame(delta(3, 1, [0,0,-8], 20)));
  assert.ok(arena.applyBinaryFrame(delta(3, 2, [0,0,7], 20)));
  arena.prepareView(camera);
  for (const mesh of [layer.fillMesh, layer.outlineMesh]) {
    assert.deepEqual(ids(mesh.geometry), [1]);
    assert.equal(mesh.geometry.attributes.instancePos.array[2], -8);
  }
  camera.rotation.y = Math.PI;
  arena.prepareView(camera);
  assert.deepEqual(ids(layer.fillMesh.geometry), [2]);
  arena.clear();
  assert.equal(layer.fillMesh.geometry.instanceCount, 0);
  assert.equal(layer.outlineMesh.geometry.instanceCount, 0);
  arena.applyBinaryFrame(full([[0,0,5]]));
  arena.prepareView(camera);
  assert.deepEqual(ids(layer.fillMesh.geometry), [0]);
});

test("resizing releases both compact streams and does not cap VEC1 at the initial capacity", () => {
  const arena = new VectorArenaRenderer(new Scene());
  const camera = new PerspectiveCamera(90, 1, 0.05, 500);
  const layer = arena.envLayer;
  arena.applyBinaryFrame(full([[0,0,-5]]));
  arena.prepareView(camera);
  let disposed = 0;
  for (const mesh of [layer.fillMesh, layer.outlineMesh]) {
    assert.notEqual(mesh.geometry.attributes.position, layer.geometry.attributes.position);
    mesh.geometry.addEventListener("dispose", () => disposed++);
  }
  const n = layer.capacity + 1;
  const frame = new ArrayBuffer(24 + n * 16);
  new Uint32Array(frame, 0, 6).set([0x31434556, 1, n, n, 0, 0]);
  new Float32Array(frame, 24, n * 3).fill(-5);
  new Uint8Array(frame, 24 + n * 12, n * 4).fill(255);
  arena.applyBinaryFrame(frame);
  arena.prepareView(camera);
  assert.equal(disposed, 2);
  assert.equal(layer.fillMesh.geometry.instanceCount, n);
  assert.equal(layer.outlineMesh.geometry.instanceCount, n);
  for (const mesh of [layer.fillMesh, layer.outlineMesh]) {
    mesh.geometry.addEventListener("dispose", () => disposed++);
  }
  layer.dispose();
  assert.equal(disposed, 4);
});

test("VEC1 frame palette follows source slots, live subcells, frustum compaction and scene reset", () => {
  const arena = new VectorArenaRenderer(new Scene());
  const camera = new PerspectiveCamera(90, 1, 0.05, 500);
  const layer = arena.envLayer;
  arena.applyBinaryFrame(full([[0,0,-5], [0,0,50], [0,0,-6], [1,0,-7]]));
  const table = {bases:[[1,0,0,0,1,0,0,0,1], [.8,0,-.6,0,1,0,.6,0,.8]],
                 ranges:[[1,3,1]], children:[]};
  arena.setBuildingFrames(table);
  arena.prepareView(camera);
  const draw = mesh => [...mesh.geometry.attributes.instanceFrame.array.slice(0, mesh.geometry.instanceCount)];
  assert.deepEqual(draw(layer.fillMesh), [0,1,0]);
  assert.deepEqual(draw(layer.outlineMesh), [0,1,0]);
  arena.setBuildingFrames({...table, children:[[3,4,1]]});
  arena.prepareView(camera);
  assert.deepEqual(draw(layer.fillMesh), [0,1,1]);
  assert.deepEqual(draw(layer.outlineMesh), [0,1,1]);
  arena.clear();
  arena.applyBinaryFrame(full([[0,0,-5]]));
  arena.prepareView(camera);
  assert.equal(layer.fillMesh.geometry.attributes.instanceFrame, undefined);
  assert.equal(layer.fillMaterial.defines.BUILDING_FRAMES, undefined);
});

test("VEC1 parsed in-place with a frame prefix produces identical full and delta state", () => {
  const legacy = new VectorArenaRenderer(new Scene());
  const tagged = new VectorArenaRenderer(new Scene());
  for (const raw of [full([[2,3,5],[7,9,11]]), delta(2,0,[-5,0,-1],0), delta(2,1,[9,13,15],20)]) {
    const envelope=new Uint8Array(16+raw.byteLength);
    envelope.fill(255,0,16);
    envelope.set(new Uint8Array(raw),16);
    assert.ok(legacy.applyBinaryFrame(raw,'shibuya_ward_2025'));
    assert.ok(tagged.applyBinaryFrame(envelope.buffer,'shibuya_ward_2025',16));
    assert.deepEqual(tagged.envLayer.posArray.slice(0,6),legacy.envLayer.posArray.slice(0,6));
    assert.deepEqual(tagged.envLayer.colorArray.slice(0,8),legacy.envLayer.colorArray.slice(0,8));
    assert.deepEqual(tagged.envLayer.materialArray.slice(0,2),legacy.envLayer.materialArray.slice(0,2));
    assert.deepEqual(tagged.stats,legacy.stats);
  }
});
