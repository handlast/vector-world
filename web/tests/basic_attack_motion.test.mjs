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
