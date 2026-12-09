import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
import { autonomousDuel, DuelMotionMemory, DuelShotPlanner } from "../duel_readability.js";

registerHooks({
  resolve(specifier, context, next) {
    return specifier === "three"
      ? { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true }
      : next(specifier, context);
  },
});
const { PerspectiveCamera, Vector3 } = await import("three");
const { CinematicCameraRig } = await import("../cinematic_camera_rig.js");

function round(gojo = {}, sukuna = {}) {
  return { scene_id: "shibuya_crossing", actors: [
    { preset: "gojo_satoru", id: "g", target: "s", pos: [-7, 3.4, -4], yaw: Math.PI / 2, scale: 1, ...gojo },
    { preset: "ryomen_sukuna", id: "s", target: "g", pos: [7, 3.4, -4], yaw: -Math.PI / 2, scale: 1, ...sukuna },
  ], tactical_log: [] };
}

test("shared coverage only matches the autonomous two-person duel", () => {
  const plain = round();
  assert.equal(autonomousDuel(plain).map(a => a.id).join(""), "gs");
  assert.equal(autonomousDuel(round({ player_controlled: true })), null);
  assert.equal(autonomousDuel({ ...plain, skill_ab: {} }), null);
  assert.equal(autonomousDuel({ ...plain, winner: "GOJO SATORU" }), null);
  assert.equal(autonomousDuel(round({ target: "other" })), null);
  assert.equal(autonomousDuel({ ...plain, actors: [...plain.actors, { preset: "mahoraga" }] }), null);
});

test("shared shot fits both grounded bodies on desktop and portrait without taking a hit/chant cut", () => {
  for (const aspect of [1.6, 0.5]) {
    const camera = new PerspectiveCamera(46, aspect, 0.1, 420);
    const target = new Vector3();
    camera.position.set(0, 7, 15);
    const rig = new CinematicCameraRig(camera, { target });
    let state = round();
    assert.equal(rig.update(1 / 60, state), true);
    camera.updateMatrixWorld();
    const eye = camera.position.clone();
    const fov = camera.fov;
    const bounded = [];
    for (const side of state.actors) {
      for (const height of [0, 2.4, 4.65]) {
        for (const offset of [-1.1, 1.1]) {
          const screen = new Vector3(side.pos[0] + offset, height, side.pos[2]).project(camera);
          bounded.push(screen.toArray());
          assert.ok(Math.abs(screen.x) < .91 && Math.abs(screen.y) < .94, screen.toArray());
        }
      }
    }
    assert.ok(new Vector3(-7, 2, -4).project(camera).x < -.15);
    assert.ok(new Vector3(7, 2, -4).project(camera).x > .15);
    // Exact same physical action positions, dramatic confirmed events.
    state = {
      ...state, director: { chant: { caster_id: "g" } },
      tactical_log: [{ t: 3, kind: "punish", text: "confirmed punish" }],
      vector_rules: { recent: [{ t: 3, rule: "R01", outcome: "cancelled" }] },
    };
    rig.addTrauma(.9);
    rig.update(1 / 60, state, { domainWide: true, impactClose: true });
    assert.equal(rig.shotKind, "duel_framing");
    assert.equal(rig.trauma, 0);
    assert.equal(rig.dutchRoll, 0);
    assert.equal(camera.fov, fov);
    assert.ok(camera.position.distanceTo(eye) < .06);
    assert.equal(rig.update(1 / 60, state, { cameraMode: "fixed" }), false);
    assert.equal(rig.duelShot.lastFrame, null);
  }
});

test("camera avoids an intact frontage from the same side, and doesn't cross the axis after fighters exchange places", () => {
  const planner = new DuelShotPlanner();
  const options = { dt: 1 / 60, aspect: 1.6, eye: [0, 7, 15], sceneId: "duel" };
  const original = round();
  const buildings = [{ pos: [0, 0, 3], size: [22, 5, 2], integrity: 1 }];
  const frame = planner.plan(autonomousDuel(original), buildings, options);
  assert.equal(frame.blocked, 0);
  assert.ok(frame.position[2] > 1);
  const reversed = round({ pos: [6, 3.4, -4] }, { pos: [-6, 3.4, -4] });
  const heldSide = planner.plan(autonomousDuel(reversed), [], options);
  assert.ok(heldSide.position[2] > 1);
  assert.ok(Math.abs(heldSide.bearing - frame.bearing) < 0.04);
});

test("probe and sidestep are individually observed; expired windup cannot create a release", () => {
  const memory = new DuelMotionMemory();
  const actor = round().actors[1];
  actor.duel_intent = { id: "X", kind: "probe", skill: "dismantle", progress: 0.25 };
  actor.skill_windup = { id: "cast_X", skill: "dismantle", remaining: .6 };
  assert.equal(memory.motion(actor, { action: "idle" }, .016).action, "duel_prepare");
  actor.skill_windup.remaining = .3;
  assert.equal(memory.motion(actor, null, .016).progress, .5);

  actor.skill_windup = null;
  actor.duel_intent = { id: "X", kind: "commit", skill: "dismantle", released: false };
  assert.equal(memory.motion(actor, null, .016).action, "idle");
  actor.duel_intent.released = true;
  assert.equal(memory.motion(actor, null, .016).action, "duel_recover_strike");
  assert.equal(memory.motion(actor, null, .016).progress > 0, true);

  const read = round().actors[0];
  const reader = new DuelMotionMemory();
  read.duel_intent = { id: "X", kind: "read" };
  assert.equal(reader.motion(read, null, .05).action, "duel_read");
  read.duel_intent.kind = "evade";
  read.pos = [-7, 3.4, 5];
  assert.equal(reader.motion(read, null, .05).action, "duel_evade");
  read.pose = "hit";
  assert.equal(reader.motion(read, null, .05).action, "hit");

  actor.skill_windup = { id: "other", skill: "hollow_purple", remaining: 2 };
  assert.equal(memory.motion(actor, null, .016).action, "cast_purple");
});
