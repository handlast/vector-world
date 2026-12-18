import { test } from "node:test";
import assert from "node:assert/strict";
import { PerspectiveCamera, Vector3 } from "../vendor/three/build/three.module.min.js";
import { blocked, sampleView, score, step } from "../../tools/bvb_director/measure.mjs";

const survey = { floor_count: 1, parts: [{start: 1, stop: 2}] };
const scene = () => ({
  posArray: Float32Array.of(0,1,3, 0,1,2),
  colorArray: Uint8Array.of(0,0,0,255, 0,0,0,128),
});

test("independent sight test follows moved VEC1 cells; ground, inactive and behind-target cells cannot block", () => {
  const layer = scene();
  const eye = new Vector3(0,1,6), target = new Vector3(0,1,0);
  assert.equal(blocked(eye, target, layer, survey), true);
  layer.colorArray[7] = 0;
  assert.equal(blocked(eye, target, layer, survey), false);
  layer.colorArray[7] = 128;
  layer.posArray[5] = -4;
  assert.equal(blocked(eye, target, layer, survey), false);
  layer.posArray[5] = 6;
  assert.equal(blocked(eye, target, layer, survey), true);
});

test("NDC in frame is not proof of visibility, and behind-camera projection is not visible", () => {
  const camera = new PerspectiveCamera(50, 16/9, .1, 420);
  camera.position.set(0,1,6);
  const state = { actors: ["gojo_satoru", "ryomen_sukuna"].map((preset, i) => ({
    preset, pos:[0,0,i ? 10 : 0], body_height:1.9,
  })) };
  const { bodies } = sampleView(camera, state, scene(), survey);
  assert.equal(bodies[0].framed, true);
  assert.equal(bodies[0].visible, false);
  assert.equal(bodies[1].framed, false);
});

test("the cut detector treats quaternion sign aliases as identical, but catches jumps and lens snaps", () => {
  const a = { rotation: [0,0,0,1], eye:[0,1,0], fov:52 };
  assert.equal(step(a, {...a, rotation:[0,0,0,-1]}).cut, false);
  assert.equal(step(a, {...a, rotation:[0,1,0,0]}).deg, 180);
  assert.equal(step(a, {...a, eye:[0,1,8]}).cut, true);
  assert.equal(step(a, {...a, fov:70}).cut, true);
});

function sample(index, coverage, visible = true) {
  const body = { framed: true, visible, occluded: visible ? 0 : 3 };
  return { t:index/60, dt:1/60, eye:[0,1,6], rotation:[0,0,0,1], fov:52, coverage, movedFacadeInFrame: 50, bodies:[body, body],
    events: index === 60 ? ["tilt_topple", "pair_back"] : index === 160 ? ["settled"] : [] };
}

test("an isolated one-frame zoom or a permanent pullback cannot pass the collapse gate", () => {
  const run = curve => score("tilt", Array.from({length:280}, (_, i) => sample(i, curve(i))));
  assert.ok(run(i => i === 70 ? 14 : 10).failures.some(f => f.includes("sustained")));
  assert.equal(run(i => i > 65 ? 14 : 10).failures.length, 1);
  assert.deepEqual(run(i => i > 65 && i < 130 ? 14 : 10).failures, []);
});

test("a one-frame glimpse is not stable reacquisition; an empty scene fails", () => {
  const run = visible => score("pursuit", Array.from({length:160}, (_, i) => sample(i, 10, visible(i))));
  assert.ok(Math.abs(run(i => i === 61 || i >= 100).reacquireSec - 40/60) < 1e-9);
  assert.ok(run(() => false).failures.length);
  assert.deepEqual(run(() => true).failures, []);
});

test("a zoom pointed away from the moving facade does not count", () => {
  const rows = Array.from({length:280}, (_, i) => ({
    ...sample(i, i >= 65 && i < 130 ? 13 : 10), movedFacadeInFrame: 0,
  }));
  assert.deepEqual(score("tilt", rows).failures, ["widened without framing displaced upper facade"]);
});

test("breach response is measured against a matched replay, not natural changes in actor spacing", () => {
  const run = scale => score("red", Array.from({length:208}, (_, i) => {
    const baseline = i > 60 && i < 106 ? 18 : 10;
    const row = sample(i, baseline * (i > 60 && i < 120 ? scale : 1));
    return { ...row, contactInFrame: true, noCueCoverage: baseline,
      events: ({60:["red_pierce"], 70:["lane_open"], 80:["crossed"], 130:["rubble_cover"]})[i] ?? [] };
  }));
  assert.ok(run(1).failures.some(f => f.includes("matched control")));
  assert.deepEqual(run(1.12).failures, []);
});
