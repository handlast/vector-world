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
