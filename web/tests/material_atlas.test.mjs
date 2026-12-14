import assert from "node:assert/strict";
import test from "node:test";
import { buildMaterialAtlas } from "../material_atlas.js";

test("1024 urban slots stay stable and optional future packs preserve IDs across pages", () => {
  const urban = new Uint8Array(1024 * 4);
  urban.set([1, 3, 5, 7], 1023 * 4);
  const atlas = buildMaterialAtlas([
    { offset: 0, rgba: urban },
    { offset: 1024, rgba: Uint8Array.of(2, 4, 6, 8) },
    { offset: 2047, rgba: Uint8Array.of(7, 5, 3, 1) },
  ], { slots: 2048 });
  assert.deepEqual([atlas.width, atlas.height], [256, 8]);
  assert.deepEqual(atlas.data.subarray(0, urban.length), urban);
  assert.deepEqual([...atlas.data.slice(1024 * 4, 1025 * 4)], [2,4,6,8]);
  assert.deepEqual([...atlas.data.slice(2047 * 4, 2048 * 4)], [7,5,3,1]);
  assert.equal(atlas.present[1025], 0);
});

test("atlas rejects overlapping packs, fractional offsets and capacity overflow", () => {
  const rgba = Uint8Array.of(0, 1, 2, 3);
  assert.throws(() => buildMaterialAtlas([{ offset: 1.5, rgba }], { slots: 2048 }), RangeError);
  assert.throws(() => buildMaterialAtlas([{ offset: 2048, rgba }], { slots: 2048 }), RangeError);
  assert.throws(() => buildMaterialAtlas([{ offset: 1024, rgba }, { offset: 1024, rgba }], { slots: 2048 }), RangeError);
});
