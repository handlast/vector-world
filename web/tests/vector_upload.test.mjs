import assert from "node:assert/strict";
import test from "node:test";
import { registerHooks } from "node:module";

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three") {
      return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    }
    return next(specifier, context);
  },
});
const { Scene } = await import("three");
const { VectorArenaRenderer } = await import("../vector_renderer.js");
const magic = 0x31434556;

function full(count, base = 0) {
  const bytes = new ArrayBuffer(24 + count * 16);
  new Uint32Array(bytes, 0, 6).set([magic, 1, count, count, 0, 0]);
  new Float32Array(bytes, 24, count * 3).forEach((_, i, output) => output[i] = base + i);
  return bytes;
}

function delta(total, slot, pos) {
  const bytes = new ArrayBuffer(44);
  new Uint32Array(bytes, 0, 7).set([magic, 0, total, 1, 0, 0, slot]);
  new Float32Array(bytes, 28, 3).set(pos);
  return bytes;
}

function finishGpuCopy(...attrs) {
  for (const attr of attrs) {
    attr.clearUpdateRanges();
    attr.onUploadCallback();
  }
}

test("VEC1 merges successive deltas until render copies both", () => {
  const arena = new VectorArenaRenderer(new Scene());
  arena.applyBinaryFrame(full(10));
  const { posAttr, colorAttr } = arena.envLayer;
  finishGpuCopy(posAttr, colorAttr);
  arena.applyBinaryFrame(delta(10, 1, [10, 20, 30]));
  arena.applyBinaryFrame(delta(10, 8, [40, 50, 60]));
  assert.deepEqual(posAttr.updateRanges, [{ start: 3, count: 24 }]);
  assert.deepEqual(colorAttr.updateRanges, [{ start: 4, count: 32 }]);
  assert.deepEqual([...posAttr.array.slice(3, 6)], [10, 20, 30]);
  assert.deepEqual([...posAttr.array.slice(24, 27)], [40, 50, 60]);
});

test("a VEC1 scene restart always uploads the entire new board, even with old and fresh queued deltas", () => {
  const arena = new VectorArenaRenderer(new Scene());
  arena.applyBinaryFrame(full(10));
  const { posAttr, colorAttr } = arena.envLayer;
  finishGpuCopy(posAttr, colorAttr);
  arena.applyBinaryFrame(delta(10, 8, [40, 50, 60]));
  assert.equal(posAttr.updateRanges.length, 1);
  arena.clear();
  arena.applyBinaryFrame(full(5, 100));
  arena.applyBinaryFrame(delta(5, 2, [70, 80, 90]));
  assert.equal(arena.envLayer.geometry.instanceCount, 5);
  assert.deepEqual(posAttr.updateRanges, []);
  assert.deepEqual(colorAttr.updateRanges, []);
  assert.deepEqual([...posAttr.array.slice(0, 15)], [100, 101, 102, 103, 104, 105, 70, 80, 90, 109, 110, 111, 112, 113, 114]);
  finishGpuCopy(posAttr, colorAttr);
  arena.applyBinaryFrame(delta(5, 2, [10, 20, 30]));
  assert.deepEqual(posAttr.updateRanges, [{ start: 6, count: 3 }]);
  assert.deepEqual(colorAttr.updateRanges, [{ start: 8, count: 4 }]);
});

function withMaterials(frame, bytes, withActor = false) {
  const actorBytes = withActor ? 16 : 0;
  const packet = new ArrayBuffer(frame.byteLength + actorBytes + bytes.length);
  new Uint8Array(packet).set(new Uint8Array(frame));
  const header = new Uint32Array(packet, 0, 6);
  header[1] |= (header[1] & 1) ? 4 : 8;
  if (withActor) {
    header[1] |= 2;
    header[4] = 1;
    new Float32Array(packet, frame.byteLength, 3).set([50, 51, 52]);
  }
  new Uint8Array(packet, frame.byteLength + actorBytes).set(bytes);
  return packet;
}

test("Tokyo material + crack bytes follow this delta's indices, even after actors", () => {
  const arena = new VectorArenaRenderer(new Scene());
  const layer = arena.envLayer;
  assert.ok(arena.applyBinaryFrame(withMaterials(full(4), [1, 2, 3, 11], true), "shibuya_tokyo"));
  assert.equal(layer.fillMaterial.defines.TOKYO_SURFACES, 1);
  finishGpuCopy(layer.materialAttr);
  assert.ok(arena.applyBinaryFrame(withMaterials(delta(4, 3, [1,2,3]), [0x2b], true)));
  assert.ok(arena.applyBinaryFrame(withMaterials(delta(4, 1, [4,5,6]), [0x12])));
  assert.ok(arena.applyBinaryFrame(delta(4, 3, [7,8,9])));
  assert.deepEqual([...layer.materialArray.slice(0,4)], [1,0x12,3,0x2b]);
  assert.deepEqual(layer.materialAttr.updateRanges, [{start:1, count:3}]);
  assert.deepEqual([...arena.actorLayer.posArray.slice(0,3)], [50,51,52]);
  assert.ok(arena.applyBinaryFrame(withMaterials(full(4), [4,5,6,7]), "shibuya_metropolis"));
  assert.equal(layer.fillMaterial.defines.TOKYO_SURFACES, undefined);
  assert.deepEqual([...layer.materialArray.slice(0,4)], [4,5,6,7]);
  arena.clear();
  assert.ok(arena.applyBinaryFrame(full(4), "shibuya_crossing"));
  assert.deepEqual([...layer.materialArray.slice(0,4)], [0,0,0,0]);
  assert.equal(layer.fillMaterial.uniforms.uMacroMaterials.value, 0);
});

test("bad material tails and out-of-scene indices cannot partially replace a board", () => {
  const arena = new VectorArenaRenderer(new Scene());
  const layer = arena.envLayer;
  assert.ok(arena.applyBinaryFrame(withMaterials(full(3), [2, 5, 8]), "shibuya_tokyo"));
  const before = layer.posAttr.version;
  const changed = withMaterials(delta(3, 1, [99,99,99]), [0x35], true);
  for (const packet of [
    withMaterials(full(2, 99), [0,1], true).slice(0,-1),
    changed.slice(0,-1), changed.slice(0,-3),
    withMaterials(delta(3, 3, [99,99,99]), [1]),
    withMaterials(delta(5, 2, [99,99,99]), [1]),
  ]) assert.equal(arena.applyBinaryFrame(packet, "shibuya_crossing"), false);
  assert.equal(layer.posAttr.version, before);
  assert.equal(arena.stats.binaryFrames, 1);
  assert.equal(layer.geometry.instanceCount, 3);
  assert.equal(layer.fillMaterial.defines.TOKYO_SURFACES, 1);
  assert.deepEqual([...layer.posArray.slice(0,6)], [0,1,2,3,4,5]);
  assert.deepEqual([...layer.materialArray.slice(0,3)], [2,5,8]);
});

test("all 64 Tokyo finishes share one layer and survive all four crack levels", async () => {
  const { TOKYO_FINISHES } = await import("../tokyo_material_finishes.js");
  assert.equal(TOKYO_FINISHES.length, 64);
  assert.equal(new Set(TOKYO_FINISHES.map(([name]) => name)).size, 64);
  assert.equal(new Set(TOKYO_FINISHES.map(row => row.slice(1).join(','))).size, 64);
  assert.equal(TOKYO_FINISHES[15][0], "wet-road");
  assert.equal(TOKYO_FINISHES[59][0], "trunk-bark");
  const arena = new VectorArenaRenderer(new Scene());
  const bytes = Array.from({length:256}, (_, i) => i);
  const { fillMaterial, group } = arena.envLayer;
  const count = group.children.length;
  assert.ok(arena.applyBinaryFrame(withMaterials(full(256), bytes), "tokyo_10km"));
  assert.equal(fillMaterial.defines.TOKYO_10KM_SURFACES, 1);
  assert.deepEqual([...arena.envLayer.materialArray.slice(0, 256)], bytes);
  for (const id of [0, 15, 59, 63]) {
    assert.ok(arena.applyBinaryFrame(withMaterials(delta(256, id, [0,1,2]), [id | 192])));
    assert.equal(arena.envLayer.materialArray[id], id | 192);
  }
  assert.equal(arena.envLayer.fillMaterial, fillMaterial);
  assert.equal(group.children.length, count);
  assert.ok(arena.applyBinaryFrame(full(2), "shinjuku_ruins"));
  assert.equal(fillMaterial.defines.TOKYO_10KM_SURFACES, undefined);
  assert.deepEqual([...arena.envLayer.materialArray.slice(0,2)], [0,0]);
});

function withMat16(frame, codes, withActor = false) {
  const packet = withMaterials(frame, new Uint8Array(new Uint16Array(codes).buffer), withActor);
  new Uint32Array(packet, 0, 6)[1] |= 16;
  return packet;
}

test("VEC1 checks MAT16 tails before scene commit and preserves ID, cracks and state after actors", async () => {
  const { isCompleteVectorSnapshot } = await import("../arena/vec1_scene_snapshot_gate.js");
  const arena = new VectorArenaRenderer(new Scene());
  const layer = arena.envLayer;
  const codes = [0, 64, 127 | (3 << 8), 0xffff];
  const packet = withMat16(full(4), codes, true);
  assert.ok(isCompleteVectorSnapshot(packet));
  assert.equal(isCompleteVectorSnapshot(packet.slice(0, -1)), false);
  const orphan = full(4);
  new Uint32Array(orphan)[1] |= 16;
  assert.equal(isCompleteVectorSnapshot(orphan), false);
  assert.ok(arena.applyBinaryFrame(packet, "tokyo_10km"));
  assert.equal(layer.fillMaterial.uniforms.uMat16Mode.value, 1);
  assert.deepEqual([...layer.materialArray.slice(0,4)], codes);
  const update = withMat16(delta(4, 1, [4,5,6]), [0xbc68], true);
  const before = layer.posAttr.version;
  assert.equal(arena.applyBinaryFrame(update.slice(0,-1)), false);
  assert.equal(arena.applyBinaryFrame(withMaterials(delta(4, 1, [7,8,9]), [0xff])), false);
  assert.equal(layer.posAttr.version, before);
  assert.ok(arena.applyBinaryFrame(update));
  assert.ok(arena.applyBinaryFrame(delta(4, 1, [5,6,7])));
  assert.equal(layer.materialArray[1], 0xbc68);
  assert.ok(arena.applyBinaryFrame(withMaterials(full(4), [1,2,3,4]), "shibuya_tokyo"));
  assert.equal(layer.fillMaterial.uniforms.uMat16Mode.value, 0);
  assert.equal(arena.applyBinaryFrame(update), false);
  assert.equal(layer.materialArray[1], 2);
});

test("Shibuya LUT keeps reserved slots at concrete defaults and samples discrete texels", async () => {
  const { buildMaterial256LutTexture } = await import("../shibuya_materials_lut.js");
  const { NearestFilter } = await import("three");
  const lut = buildMaterial256LutTexture();
  assert.equal(lut.image.data.length, 256 * 4);
  assert.equal(lut.magFilter, NearestFilter);
  assert.equal(lut.minFilter, NearestFilter);
  const slot = id => [...lut.image.data.slice(id * 4, id * 4 + 4)];
  assert.ok(slot(64)[2] > 200);
  assert.ok(slot(104)[0] < 25);
  for (let i = 128; i < 256; i++) assert.deepEqual(slot(i), [214,10,0,23]);
  lut.dispose();
});

test("1024 finishes preserve the 10+2+4 layout and reject mixed delta layouts", async () => {
  const {buildMaterial1024LutData} = await import("../shibuya_materials_lut.js");
  const data = buildMaterial1024LutData();
  assert.equal(data.length, 4096);
  assert.equal(new Set(new Uint32Array(data.buffer)).size, 1024);
  const arena = new VectorArenaRenderer(new Scene());
  const codes = Array.from({length:1024}, (_,i)=> i | ((i&3)<<10) | ((i&15)<<12));
  const packet = withMat16(full(1024), codes, true);
  new Uint32Array(packet)[1] |= 32;
  assert.ok(arena.applyBinaryFrame(packet, "shibuya_crossing"));
  const layer = arena.envLayer;
  assert.equal(layer.fillMaterial.uniforms.uMat16Mode.value, 2);
  const atlas = layer.fillMaterial.uniforms.uMaterialAtlas.value;
  assert.deepEqual([atlas.image.width, atlas.image.height], [256, 4]);
  assert.deepEqual(layer.fillMaterial.uniforms.uMaterialAtlasSize.value.toArray(), [256, 4]);
  assert.deepEqual(atlas.image.data, data);
  assert.deepEqual([...layer.materialArray.slice(0,1024)], codes);
  const patch = withMat16(delta(1024,0,[0,1,2]), [65535], true);
  assert.equal(arena.applyBinaryFrame(patch), false);
  new Uint32Array(patch, 0, 6)[1] |= 32;
  assert.ok(arena.applyBinaryFrame(patch));
  assert.equal(layer.materialArray[0], 65535);
});

test("opt-in timber finish changes only the environment fill, never a VEC1 board", () => {
  const original = new VectorArenaRenderer(new Scene());
  const opt = new VectorArenaRenderer(new Scene(), null, true);
  const malformed = new VectorArenaRenderer(new Scene(), null, "1");
  assert.equal(original.envLayer.fillMaterial.defines.TIMBER_FINISH, undefined);
  assert.equal(malformed.envLayer.fillMaterial.defines.TIMBER_FINISH, undefined);
  assert.equal(opt.envLayer.fillMaterial.defines.TIMBER_FINISH, 1);
  for (const layer of [opt.envLayer, opt.actorLayer, opt.cityLayer]) {
    assert.equal(layer.outlineMaterial.defines.TIMBER_FINISH, undefined);
    if (layer !== opt.envLayer) assert.equal(layer.fillMaterial.defines.TIMBER_FINISH, undefined);
  }
  for (const renderer of [original, opt]) {
    renderer.applyBinaryFrame(full(5));
    renderer.applyBinaryFrame(delta(5, 2, [3, 2, 1]));
  }
  assert.deepEqual([...original.envLayer.posArray.slice(0, 15)], [...opt.envLayer.posArray.slice(0, 15)]);
});
