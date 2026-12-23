import assert from "node:assert/strict";
import test from "node:test";
import { ScrambleDirectorSight, slideStreetEye } from "../arena/scramble_director_sight.js";
import { ScrambleDirectorBeats } from "../arena/scramble_director_beats.js";
import { DuelShotPlanner } from "../arena/duel_motion_and_camera_framing.js";

const pair = [
  { id: "a", pos: [-4, 0, 0], body_height: 1.9 },
  { id: "b", pos: [ 4, 0, 0], body_height: 1.9 },
];

function geometry() {
  const manifest = { floor_count: 1, parts: [{ start: 1, stop: 4 }] };
  const layer = {
    // Slot 0 isn't a building. Slot 3 shares slot 1's hash bucket but is 192m away.
    posArray: new Float32Array([2,1,0, -2,1,0, -1,1,0, 190,1,0]),
    colorArray: new Uint8Array(16).fill(51),
  };
  const sight = new ScrambleDirectorSight();
  sight.sync(layer, manifest);
  function patch(i, x, alpha) {
    layer.posArray[i * 3] = x;
    layer.colorArray[i * 4 + 3] = alpha;
    sight.sync(layer, manifest, new Uint32Array([0, 0, 4, 1, 0, 0, i]).buffer);
  }
  return { sight, patch, layer, manifest };
}

test("live sight follows sparse breach, moving cover and re-entry, not floor or aliased bins", () => {
  const { sight, patch, layer, manifest } = geometry();
  const wall = (x, index = sight) => index.blocked([x,1,-3], x,1,3);
  assert.ok(wall(-2) && wall(-1) && wall(190) && !wall(2));
  patch(2, -1, 0);
  patch(1, 5, 51);
  assert.ok(!wall(-2) && !wall(-1) && wall(5) && wall(190));
  patch(3, 190, 0);
  patch(2, -1, 51);
  const resumed = new ScrambleDirectorSight();
  resumed.sync(layer, manifest);
  for (const index of [sight, resumed]) {
    assert.ok(wall(-1, index) && wall(5, index) && !wall(190, index));
  }
});

test("the damped camera cannot pass through a wall even if its destination is clear", () => {
  const { sight } = geometry();
  const from = [-2,1,-1], eye = [-2,1,1];
  assert.ok(sight.blocked(from, ...eye));
  slideStreetEye(sight, from, eye, pair, ["a","b"], 1/60);
  assert.ok(!sight.blocked(from, ...eye));
  const engulfed = [-2,1,0];
  slideStreetEye(sight, engulfed.slice(), engulfed, pair, ["a","b"], 1/144);
  assert.ok(!sight.blocked(engulfed, ...engulfed));
});

test("only confirmed nearby events widen; no history replay, generic hit, or double pulse", () => {
  const beat = new ScrambleDirectorBeats();
  const point = [0, 1, 2];
  const shot = { seq: 10, kind: "red_pierce", target_kind: "terrain", point };
  const state = { projectile_events: [shot] };
  const tick = (dt=.1, fresh=false, reduced=false) => beat.step(state, [0,1,0], dt, fresh, reduced);
  tick(.1, true);
  assert.equal(tick(), 0);
  state.projectile_events.push(
    { ...shot, seq: 11, target_kind: "actor" },
    { ...shot, seq: 12, kind: "red_impact" },
    { ...shot, seq: 13, point: [80,1,2] },
  );
  tick();
  assert.equal(beat.kind, null);
  state.projectile_events.push({ ...shot, seq: 14 });
  tick();
  assert.equal(beat.kind, "breach");
  assert.ok(tick(.25) > .2);
  assert.equal(tick(1.5), 0);
  assert.equal(tick(), 0);
  state.projectile_events.push({ seq: 15, kind: "purple_burst", radius: 12, point });
  tick();
  assert.equal(beat.kind, "burst");
  tick(1.5);
  state.domain_events = [{ seq: 1, kind: "furnace_release", terrain_radius: 40, point }];
  tick();
  assert.equal(beat.kind, "furnace");
  tick(.1, false, true);
  assert.equal(tick(), 0);
  state.rigid_blocks = [{ id: "1", size: [10,25,18], pos: [2,12,8], tilt_pivot: [0,0,15] }];
  tick();
  assert.equal(beat.kind, "tilt");
  tick(1.5);
  state.rigid_blocks[0].id = "2";
  tick();
  assert.equal(beat.kind, null);
});

test("20m street dash holds both actors; wide separation follows one; other cities ignore live sight", () => {
  const planner = new DuelShotPlanner();
  const plan = (sep, sceneId="shibuya_scramble") => planner.plan(
    [pair[0], { ...pair[1], pos: [-4 + sep, 0, 0] }], [], {
      sceneId, dt: 1/60, aspect: 9/16, eye: [1,6,11],
      streetSight: sceneId === "tokyo_10km" ? { blocked() { assert.fail("wrong scene"); } } : null,
    }).subjectIds;
  assert.equal(plan(8).length, 2);
  assert.equal(plan(28).length, 2);
  const lead = plan(45);
  assert.equal(lead.length, 1);
  assert.deepEqual(plan(29), lead);
  assert.equal(plan(20).length, 2);
  assert.equal(plan(28, "tokyo_10km").length, 1);
  assert.equal(plan(28, "shibuya_ward_2025").length, 2);
});

test("both Shibuya directors hold a shared shot through short separations; sustained pursuit still gets a lead", () => {
  for (const sceneId of ["shibuya_scramble", "shibuya_ward_2025"]) {
    for (const fps of [30, 60, 144]) {
      const planner = new DuelShotPlanner();
      const plan = separation => planner.plan(
        [pair[0], { ...pair[1], pos: [-4 + separation, 0, 0] }], [], {
          sceneId, dt: 1/fps, aspect: 16/9, eye: [0, 5, 10],
        }).subjectIds;
      for (let repeat = 0; repeat < 2; repeat++) {
        assert.deepEqual(plan(14), ["a","b"]);
        for (let i = 0; i < fps * .7; i++) assert.deepEqual(plan(45), ["a","b"]);
      }
      for (let i = 0; i < fps * .4; i++) plan(45);
      assert.deepEqual(plan(45), ["a"]);
      assert.deepEqual(plan(36), ["a"]);
      assert.deepEqual(plan(20), ["a","b"]);
      assert.deepEqual(plan(100), ["a"]);
    }
  }
});

test("ward holds its shoulder through footwork but reacts immediately to a real sight obstruction", () => {
  const planner = new DuelShotPlanner();
  const plan = (z, streetSight) => planner.plan(
    [pair[0], { ...pair[1], pos: [4, 0, z] }], [], {
      sceneId: "shibuya_ward_2025", dt: 1/60, aspect: 16/9, eye: [0, 5, 10], streetSight,
    });
  const start = plan(0).bearing;
  for (let i = 0; i < 90; i++) assert.equal(plan(Math.sin(i * .1)).bearing, start);
  const next = plan(0, { blocked: eye => eye[1] < 3 });
  assert.ok(next.position[1] >= 3);
  assert.equal(next.blocked, 0);
});

test("republished ward damage ownership updates only the dirty vector; pool changes rebuild", () => {
  const { sight, layer, manifest } = geometry();
  const visited = [];
  const update = sight.updateSlot.bind(sight);
  sight.updateSlot = i => { visited.push(i); update(i); };
  layer.colorArray[7] = 0;
  const delta = new Uint32Array([0, 0, 4, 1, 0, 0, 1]).buffer;
  sight.sync(layer, structuredClone(manifest), delta);
  assert.deepEqual(visited, [1]);
  assert.ok(!sight.blocked([-2,1,-3], -2,1,3));
  visited.length = 0;
  sight.sync(layer, { ...manifest, parts: [{ start: 1, stop: 3 }] }, delta);
  assert.deepEqual(visited, [1, 2]);
});

test("camera rays use current owner orientation on recycled slots, including the far corner",()=>{
 const c=Math.SQRT1_2,b=new Float32Array([1,0,0,0,1,0,0,0,1,c,0,c,0,1,0,-c,0,c]);
 const manifest={floor_count:0,parts:[{start:0,stop:1}]};
 // Centre just across a bucket boundary: broad phase must cover the rotated corner.
 const layer={posArray:new Float32Array([2.9,4,0]),colorArray:new Uint8Array([0,0,0,85]),
    frameKeys:new Uint8Array([1]),fillMaterial:{uniforms:{uBuildingFrame:{value:b}}}};
 const s=new ScrambleDirectorSight();s.sync(layer,manifest);
 const down=(x,z)=>s.blocked([x,6,z],x,2,z,0);
 assert.ok(down(4.1,0));assert.ok(!down(3.8,.9));assert.ok(s.blocked([1.5,4,0],4.3,4,0,0));
 const bytes=new Uint32Array([0x31434556,0,1,0,0,0]).buffer;
 layer.frameKeys=new Uint8Array([0]);s.sync(layer,manifest,bytes);
 assert.ok(!down(4.1,0));assert.ok(down(3.8,.9));
});
