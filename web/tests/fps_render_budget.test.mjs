import test from "node:test";
import assert from "node:assert/strict";
import { createFpsRenderBudget, createSceneDrawingRatio } from "../arena/fps_render_budget.js";

function harness(mode = "auto") {
  const changes = [];
  const b = createFpsRenderBudget({ baseRatio: 1.25, mode, onRatio: (v) => changes.push(v) });
  let now = 0;
  return { b, changes, steps(interval, n, enabled = true) {
    for (let i = 0; i < n; i++) b.sample(now += interval, interval, enabled);
  } };
}

test("a slow passage sheds scene pixels gradually, then recovers with hysteresis", () => {
  const h = harness();
  h.steps(33, 14);
  assert.equal(h.b.state.tier, 0);
  h.steps(33, 50);
  assert.equal(h.b.state.tier, 3);
  assert.deepEqual(h.changes, [1.06, 0.9, 0.78]);
  h.steps(16.67, 150);
  assert.equal(h.b.state.tier, 3);
  h.steps(16.67, 900);
  assert.equal(h.b.state.tier, 0);
});

test("one late frame, background gap, and non-FPS modes stay native", () => {
  const h = harness();
  h.steps(16.67, 120);
  h.steps(140, 1);
  h.steps(16.67, 60);
  h.steps(3000, 1);
  h.steps(33, 45, false);
  assert.deepEqual(h.changes, []);
  h.steps(33, 60);
  h.steps(33, 1, false);
  assert.equal(h.changes.at(-1), 1.25);
});

test("fixed comparison, and explicit fast mode do not oscillate", () => {
  const fixed = harness("fixed");
  fixed.steps(55, 150);
  assert.deepEqual(fixed.changes, []);
  const fast = harness("fast");
  fast.steps(55, 100);
  fast.steps(16.67, 350);
  assert.deepEqual(fast.changes, [0.9]);
  fast.steps(17, 1, false);
  assert.deepEqual(fast.changes, [0.9, 1.25]);
});

test("automatic gameplay requests cause a single resize at the scene boundary, not per frame", () => {
  const applied = [];
  const drawing = createSceneDrawingRatio(1.25, ratio => applied.push(ratio));
  const budget = createFpsRenderBudget({baseRatio:1.25,onRatio:value => drawing.request(value)});
  for (let i=0;i<120;i++) budget.sample(i*33,33,true);
  assert.equal(drawing.state.requested,0.78);
  assert.equal(drawing.state.applied,1.25);
  assert.deepEqual(applied,[]);
  assert.equal(drawing.commit(),true);
  assert.deepEqual(applied,[0.78]);
  assert.equal(drawing.commit(),false);
});
