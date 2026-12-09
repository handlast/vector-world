import assert from "node:assert/strict";
import test from "node:test";
import { CITY_OUTER_CELL_WIDTH, classifyOuterCityFloor } from "../city_floor_layout.js";

function blueprintSamples() {
  const points = [];
  for (let i = -123; i <= 123; i += 1) {
    for (let j = -123; j <= 123; j += 1) {
      const x = i * 1.30, z = j * 1.30;
      if ((Math.abs(x) > 42 || Math.abs(z) > 42) && (i % 3 !== 0 || j % 3 !== 0)) continue;
      points.push(x, 0.14, z);
    }
  }
  // A decor/debris glyph can coincidentally land on the coarse lattice.
  points.push(58.5, 0.14, 19.5);
  return Float32Array.from(points);
}

test("matches the two shipped flat-city layouts, not props at the same coordinates", () => {
  const points = blueprintSamples();
  assert.equal(points.length / 3 - 1, 10673);
  const marks = new Uint8Array(points.length / 3);
  assert.equal(classifyOuterCityFloor(points, marks), 6448);
  assert.equal(marks.at(-1), 0);
  const core = points.findIndex((x, i) => i % 3 === 0 && x === 0 && points[i + 2] === 0) / 3;
  assert.notEqual(core, -1 / 3);
  assert.equal(marks[core], 0);
  assert.ok(CITY_OUTER_CELL_WIDTH > 3.9 && CITY_OUTER_CELL_WIDTH < 3.91);
});

test("crater offsets stay part of the same ground grid; no world heights are rewritten", () => {
  const points = blueprintSamples();
  points[1] = -3.75;
  const marks = new Uint8Array(points.length / 3);
  assert.equal(classifyOuterCityFloor(points, marks), 6448);
  assert.equal(marks[0], 1);
  assert.equal(points[1], -3.75);
});

test("an unrelated or incomplete vector scene falls back to unmodified glyph sizes", () => {
  const points = blueprintSamples();
  const marks = new Uint8Array(points.length / 3);
  points[81] += 0.1;
  marks.fill(1);
  assert.equal(classifyOuterCityFloor(points, marks), 0);
  assert.ok(marks.every(mark => mark === 0));
  assert.equal(classifyOuterCityFloor(blueprintSamples(), marks, 1000), 0);
  assert.ok(marks.every(mark => mark === 0));
});
