import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
import { autonomousDuel, DuelMotionMemory, DuelShotPlanner } from "../arena/duel_motion_and_camera_framing.js";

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

function metreDuel() {
  const body = { body_height: 1.9, body_radius: .34 };
  return round({ ...body, pos: [-7, .343, -9.6] }, { ...body, pos: [7, .343, -4] });
}

function metricRig(aspect = 16 / 9) {
  const camera = new PerspectiveCamera(46, aspect, .1, 420);
  camera.position.set(0, 7, 15);
  const rig = new CinematicCameraRig(camera, { target: new Vector3() });
  rig.hud = { top: .40, bottom: .78 };
  return rig;
}

test("metric camera projects both bodies between the mobile HUD rails; no legacy head offsets", () => {
  const rig = metricRig();
  const state = metreDuel();
  rig.update(1 / 60, state);
  rig.camera.updateMatrixWorld();
  for (const {pos: [x, y, z], body_height: height} of state.actors) {
    const foot = new Vector3(x, y, z).project(rig.camera);
    const head = new Vector3(x, y + height, z).project(rig.camera);
    assert.ok((1 - foot.y) / 2 < rig.hud.bottom && (1 - head.y) / 2 > rig.hud.top);
    assert.ok(Math.abs(foot.x) < .9 && Math.abs(head.x) < .9);
    assert.ok((head.y - foot.y) / 2 > .14);
  }
});

test("summon, wire reorder, active domain and fade share one damped axis", () => {
  const rig = metricRig();
  const state = metreDuel();
  rig.update(1 / 60, state);
  const first = rig.duelShot.lastFrame;
  const eye = rig.camera.position.clone();
  state.actors.reverse();
  state.actors.unshift({ id: "summoned", preset: "ally", body_height: 3.8, pos: [0, .3, -6] });
  state.actors[1].target = "summoned";
  rig.update(1 / 60, state);
  const next = rig.duelShot.lastFrame;
  assert.equal(next.fresh, false);
  assert.deepEqual(next.subjectIds, ["g", "s", "summoned"]);
  assert.ok(rig.camera.position.distanceTo(eye) < .65);
  assert.ok(Math.abs(next.bearing - first.bearing) < .03);
  for (let i = 0; i < 120; i++) rig.update(1 / 60, state);
  const beforeDomain = rig.duelShot.distance;
  state.domains = [{ radius: 200, remaining: 3 }];
  rig.update(1 / 60, state);
  assert.ok(rig.duelShot.distance < beforeDomain * 1.05);
  for (let i = 0; i < 60; i++) rig.update(1 / 60, state);
  assert.ok(rig.duelShot.distance > beforeDomain * 1.15 && rig.duelShot.distance < beforeDomain * 1.25);
  state.domains = [];
  for (let i = 0; i < 180; i++) rig.update(1 / 60, state);
  assert.ok(Math.abs(rig.duelShot.distance - beforeDomain) < .05);
});

test("far subjects cannot force a city-wide shot or repeatedly toggle at the threshold", () => {
  const rig = metricRig();
  const state = metreDuel();
  state.actors[1].pos = [600, .343, -9.6];
  rig.update(1 / 60, state);
  assert.deepEqual(rig.duelShot.lastFrame.subjectIds, ["g"]);
  assert.ok(rig.duelShot.distance < 10);
  state.actors[1].pos[0] = 14;
  rig.update(1 / 60, state);
  assert.deepEqual(rig.duelShot.lastFrame.subjectIds, ["g"]);
  state.actors[1].pos[0] = 5;
  rig.update(1 / 60, state);
  assert.deepEqual(rig.duelShot.lastFrame.subjectIds, ["g", "s"]);
});

test("reduced motion suppresses impact and domain accents; reset skips stale combat cues", () => {
  const rig = metricRig();
  rig.reducedMotion = { matches: true };
  const state = metreDuel();
  rig.update(1 / 60, state);
  const first = rig.duelShot.distance;
  rig.update(1 / 60, state, { impactClose: true });
  rig.update(1 / 60, state, { domainWide: true });
  assert.equal(rig.duelShot.distance, first);
  state.tactical_log = [{t: 22, kind: "counter", text: "past"}];
  state.vector_rules = { recent: [{t: 22, rule: "R01", outcome: "cancelled"}] };
  rig.triggerShot("smash_cut", { trauma: .5, dutch: .1 });
  rig.resetPresentation(state);
  rig.update(1 / 60, { ...state, actors: [state.actors[0]] });
  assert.equal(rig.shotRemaining, 0);
  assert.equal(rig.trauma, 0);
  assert.equal(rig.dutchRoll, 0);
});

test("general director returns from a portrait player lens even if its target equals the base lens", () => {
  const rig = metricRig();
  const state = metreDuel();
  state.actors.pop();
  rig.camera.fov = 66;
  rig.resetPresentation(state);
  rig.update(1 / 60, state);
  assert.ok(rig.camera.fov < 66 && rig.camera.fov > rig.baseFov);
  for (let i = 0; i < 90; i++) rig.update(1 / 60, state);
  assert.ok(Math.abs(rig.camera.fov - rig.baseFov) < .25);
});

test("rapid lateral and vertical displacement is caught within the currently rendered HUD interval", () => {
  const rig = metricRig();
  const state = metreDuel();
  rig.update(1 / 60, state);
  const axis = rig.duelShot.bearing;
  for (const actor of state.actors) {
    actor.pos[0] -= 12;
    actor.pos[1] += 3;
  }
  rig.update(1 / 60, state);
  rig.camera.updateMatrixWorld();
  assert.ok(Math.abs(rig.duelShot.bearing - axis) < .02);
  for (const actor of state.actors) {
    for (const h of [0, actor.body_height]) {
      const p = new Vector3(...actor.pos).add(new Vector3(0, h, 0)).project(rig.camera);
      assert.ok(Math.abs(p.x) < 1);
      assert.ok((1 - p.y) / 2 >= rig.hud.top && (1 - p.y) / 2 <= rig.hud.bottom);
    }
  }
});

test("Red becomes a distinct Gojo pose in a duel only after authoritative commit", () => {
  const [gojo] = round().actors, memory = new DuelMotionMemory();
  gojo.duel_intent = { id:"red", kind:"commit", skill:"reversal_red", released:false };
  gojo.skill_windup = {id:"red", skill:"reversal_red", remaining:.10};
  assert.equal(memory.motion(gojo, null, .016).action, "cast_red");
  gojo.skill_windup = null;
  assert.equal(memory.motion(gojo, null, .016).action, "idle");
  Object.assign(gojo.duel_intent, {released:true,progress:1});
  assert.equal(memory.motion(gojo, null, .016).action, "cast_red_release");
  assert.equal(memory.motion(gojo, null, .016).progress > 0, true);
  gojo.pose = "stun";
  assert.equal(memory.motion(gojo, null, .016).action, "stun");
});

test("ward director makes no one-tick cut when a long-range exchange rejoins", () => {
  const rig = metricRig();
  const state = metreDuel();
  state.scene_id = "shibuya_ward_2025";
  const streetSight = { blocked() { return false; } };
  const follow = () => rig.update(1/60, state, { streetSight });
  state.actors[1].pos[0] = 80;
  for (let i = 0; i < 70; i++) follow();
  assert.equal(rig.duelShot.lastFrame.subjectIds.length, 1);
  const eye = rig.camera.position.clone();
  state.actors[1].pos[0] = 13;
  for (let i = 0; i < 45; i++) {
    follow();
    assert.ok(rig.camera.position.distanceTo(eye) <= 110/60 + 1e-6);
    eye.copy(rig.camera.position);
  }
  assert.equal(rig.duelShot.lastFrame.subjectIds.length, 2);
  rig.camera.updateMatrixWorld();
  for (const actor of state.actors) {
    const head = new Vector3(...actor.pos).add(new Vector3(0, actor.body_height, 0)).project(rig.camera);
    assert.ok(Math.abs(head.x) < 1 && Math.abs(head.y) < 1);
  }
});
