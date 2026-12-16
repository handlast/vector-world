import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three") return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    if (specifier.startsWith("three/addons/")) return { url: new URL("../vendor/three/examples/jsm/" + specifier.slice(13), import.meta.url).href, shortCircuit: true };
    return next(specifier, context);
  },
});
const { Object3D, Scene, PerspectiveCamera } = await import("three");
const { AnimeCombatRig } = await import("../anime_combat_rig.js");
const { FpsHandRig } = await import("../fps_hand_rig.js");
import { BASIC_ATTACK_CYCLES, bindBasicAttack, basicAttackGesture, sampleBasicAttack } from "../basic_attack_motion.js";
const { bindArenaRig } = await import("../rig_rules.js");
import { playerFpsGesture } from "../fps_gestures.js";

test("nine distinct clips bind existing local joints; the world root never moves", () => {
  assert.deepEqual(Object.values(BASIC_ATTACK_CYCLES).map(x=>x.length), [5,4]);
  const parents = {
    root: null, hips:"root", spine:"hips", chest:"spine", neck:"chest",
    leftShoulder:"chest", leftElbow:"leftShoulder", leftHand:"leftElbow",
    rightShoulder:"chest", rightElbow:"rightShoulder", rightHand:"rightElbow",
    leftHip:"hips", leftKnee:"leftHip", rightHip:"hips", rightKnee:"rightHip",
  };
  const rig = {};
  for (const [joint,parent] of Object.entries(parents)) {
    rig[joint] = new Object3D();
    if (parent) rig[parent].add(rig[joint]);
  }
  rig.root.position.set(91,7,-12);
  const bind = bindArenaRig(rig), seen = new Set();
  for (const key of Object.values(BASIC_ATTACK_CYCLES).flat()) {
    const pose = sampleBasicAttack(key,.43);
    seen.add(JSON.stringify(pose.rotations));
    bind.resetCorePose(); bindBasicAttack(rig,pose); bind.constrainPose();
    assert.deepEqual(rig.root.position.toArray(), [91,7,-12]);
    assert.ok(Object.keys(pose.rotations).every(x=>x in parents && x!=="root"));
    assert.ok(rig.leftElbow.rotation.x >= -2.65 && rig.rightElbow.rotation.x >= -2.65);
    assert.ok(rig.rightKnee.rotation.x <= 2.75);
  }
  assert.equal(seen.size,9);
  assert.equal(sampleBasicAttack("unknown",.5),null);
  assert.equal(sampleBasicAttack("uppercut_launch",1),null);
});

test("FPS follows accepted motion telemetry, without replacing skill gestures", () => {
  const actions = {g:{motion:"wingchun_left_punch",progress:.3},s:{motion:"slash_claw_right",progress:.4}};
  const snapshot = {actors:[
    {id:"g",preset:"gojo_satoru",player_controlled:true},
    {id:"s",preset:"ryomen_sukuna",player_controlled:true},
  ],director:{actor_actions:{g:{action:"combo_hook",...actions.g},s:{action:"combo_jab",...actions.s}}}};
  assert.deepEqual(playerFpsGesture(snapshot,"g"),basicAttackGesture(actions.g));
  assert.equal(playerFpsGesture(snapshot,"s").name,"basic:slash_claw_right");
  snapshot.actors[0].pose="hit"; // leftover recoil does not override an accepted new attack
  assert.equal(playerFpsGesture(snapshot,"g").name,"basic:wingchun_left_punch");
  snapshot.director.actor_actions.g={action:"hit_flinch",progress:.2};
  assert.equal(playerFpsGesture(snapshot,"g"),null);
  snapshot.director.actor_actions.s={action:"cast_fuga_bow",progress:.5};
  assert.equal(playerFpsGesture(snapshot,"s").name,"sign_fuga");
});

test("live actor and viewmodel apply limbs for each accepted clip", () => {
  for (const [preset, ids] of Object.entries(BASIC_ATTACK_CYCLES)) {
    const rig = new AnimeCombatRig(preset, new Scene());
    const fps = new FpsHandRig(new PerspectiveCamera(59,16/9,.1,420));
    fps.setPreset(preset);
    fps.setVisible(true);
    const actor = {id:"p",preset,pos:[5,2,7],yaw:0,scale:1,body_height:1.9};
    for (const id of ids) {
      const action = {action:"combo_jab",motion:id,progress:.42};
      rig.update(actor,action,.2);
      assert.equal(rig.basicMotion,id);
      assert.equal(rig.root.position.y,2);
      fps.update(.016,false,basicAttackGesture(action));
      assert.equal(fps.renderedGesture,`basic:${id}`);
      assert.ok(fps.left.arm.position.toArray().every(Number.isFinite));
    }
    rig.dispose();
  }
});

test("one-handed punches move the intact authored arm and restore both viewmodels after RCT", async () => {
  const { Vector3 } = await import("three");
  const { bindGojoVoxelActor } = await import("../gojo_voxel_adapter.js");
  const { updateBodyLinks, syncLinkedHands } = await import("../body_links.js");
  const scene = new Scene(), rig = new AnimeCombatRig("gojo_satoru", scene);
  rig.gojoVoxel = bindGojoVoxelActor(rig,scene);
  const fps = new FpsHandRig(new PerspectiveCamera(59,16/9,.1,420));
  fps.setPreset("gojo_satoru");
  fps.setVisible(true);
  const actor = {id:"g", preset:"gojo_satoru", pose:"idle", pos:[0,0,0], yaw:0, scale:1, body_height:1.9};
  for (const [live, lost] of [["left","right"], ["right","left"]]) {
    const arm = rig.gojoVoxel.bones.get("UpperArm_"+lost[0].toUpperCase());
    const hand = rig.gojoVoxel.bones.get("Hand_"+live[0].toUpperCase());
    const update = progress => {
      const action = {action:"combo_jab", motion:"wingchun_"+live+"_punch", progress};
      rig.update(actor, action, 1/60);
      rig.gojoVoxel.update(actor,false);
      updateBodyLinks(rig,actor,1/60);
      fps.update(1/60,false,basicAttackGesture(action));
      syncLinkedHands(fps,actor);
      return hand.getWorldPosition(new Vector3());
    };
    actor.body_breaks = ["arm_"+lost];
    const start = update(0), extended = update(.36);
    assert.ok(extended.z-start.z > .12, JSON.stringify({live,start,extended}));
    assert.equal(arm.matrixAutoUpdate,false);
    assert.equal(fps[lost].arm.visible,false);
    assert.equal(fps[live].arm.visible,true);
    actor.body_breaks = [];
    update(.94);
    assert.equal(arm.matrixAutoUpdate,true);
    assert.equal(fps[lost].arm.visible,true);
    assert.equal(rig.fragments.size,0);
  }
  rig.gojoVoxel.dispose();
  rig.dispose();
});

test("armless melee raises a real foot and leaves a legible FPS kick, never a phantom fist", async () => {
  const {Vector3} = await import("three");
  const {bindGojoVoxelActor} = await import("../gojo_voxel_adapter.js");
  const {bindVoxelRosterActor} = await import("../voxel_roster_adapter.js");
  const {updateBodyLinks, syncLinkedHands} = await import("../body_links.js");
  for (const preset of ["gojo_satoru", "ryomen_sukuna", "mahoraga"]) {
    const scene = new Scene(), rig = new AnimeCombatRig(preset,scene);
    const skin = preset==="gojo_satoru" ? (rig.gojoVoxel = bindGojoVoxelActor(rig,scene))
      : (rig.rosterVoxel = bindVoxelRosterActor(preset,rig,scene));
    const actor = {id:"a", preset, pose:"idle", pos:[0,0,0], yaw:0, scale:1, body_height:1.9,
      body_breaks:["arm_left","arm_right"], severed_parts:[]};
    const motion = preset==="ryomen_sukuna" ? "shrine_slash_kick" : "aerial_downward_kick";
    const foot = skin.model.getObjectByName("Foot_R");
    const update = progress => {
      const action = {action:"combo_kick", motion, progress};
      rig.update(actor, action, 1/60);
      skin.update(actor,false,0,1/60);
      updateBodyLinks(rig,actor,1/60);
      return foot.getWorldPosition(new Vector3());
    };
    const start=update(0), lifted=update(.48);
    assert.ok(lifted.distanceTo(start)>.1,JSON.stringify({preset,start,lifted}));
    if (preset!=="mahoraga") {
      const camera = new PerspectiveCamera(59,16/9,.1,420);
      const fps = new FpsHandRig(camera);
      fps.setPreset(preset);
      fps.setVisible(true);
      fps.update(1/60,false,basicAttackGesture({motion,progress:.49}));
      syncLinkedHands(fps,actor);
      assert.ok(fps.boot.visible && !fps.left.arm.visible && !fps.right.arm.visible);
      camera.updateMatrixWorld(true);
      const point = fps.boot.getWorldPosition(new Vector3()).project(camera);
      assert.ok(Math.abs(point.x)<1 && point.y<-.1 && point.y>-1);
      fps.update(1/60,false,null);
      assert.ok(!fps.boot.visible);
    }
    skin.dispose();
    rig.dispose();
  }
});
