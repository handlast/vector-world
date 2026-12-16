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

test("Gojo punch sleeves stay below frame on both sides during motion, turns and recovery", async () => {
  const {Vector3} = await import("three");
  for (const [aspect,fov] of [[16/9,59],[9/16,66]]) {
    const camera = new PerspectiveCamera(fov,aspect,.025,420);
    const fps = new FpsHandRig(camera);
    fps.setVisible(true);
    const hands = [fps.left,fps.right];
    const sleeves = hands.map(h => h.arm.getObjectByName("forearm"));
    const ends = [];
    for (const motion of BASIC_ATTACK_CYCLES.gojo_satoru) {
      for (let i=-1;i<=36;i++) {
        const progress = i/36;
        camera.position.set(720 + i,15-i,52);
        camera.rotation.set(.5*progress,5*progress,0);
        camera.fov = fov + 10 * Math.sin(progress * Math.PI);
        camera.updateProjectionMatrix();
        fps.update(1/120,true,basicAttackGesture({motion,progress}));
        camera.updateMatrixWorld(true);
        for (const [k,sleeve] of sleeves.entries()) {
          const palm = hands[k].palm.getWorldPosition(new Vector3()).project(camera);
          assert.ok(Math.abs(palm.x)<1 && Math.abs(palm.y)<1 && palm.x * hands[k].side>0, motion);
          assert.ok(Number.isFinite(sleeve.scale.y) && sleeve.scale.y>0);
          const end = fps.root.worldToLocal(sleeve.localToWorld(new Vector3(0,.24,0)));
          ends[k] ??= end.clone();
          assert.ok(end.distanceTo(ends[k]) < 1e-7, motion);
          for (const x of [-.05,.05]) for (const z of [-.05,.05]) {
            const cap = sleeve.localToWorld(new Vector3(x,.24,z)).project(camera);
            assert.ok(cap.y < -1 && Math.abs(cap.z)<1, motion);
          }
        }
      }
    }
  }
});

test("rapid Gojo punch changes bridge pose gaps but never carry through a cast or a restored arm", async () => {
  const {syncLinkedHands} = await import("../body_links.js");
  const camera = new PerspectiveCamera(59,16/9,.025,420);
  const fps = new FpsHandRig(camera);
  fps.setVisible(true);
  const [right,left,upper] = BASIC_ATTACK_CYCLES.gojo_satoru;
  const dt = 1/120, frame = (motion,progress) => fps.update(dt,false,basicAttackGesture({motion,progress}) ?? undefined);
  const hands = [fps.left,fps.right];
  fps.triggerGesture("basic:"+left,.30); // ACK before any authoritative snapshot
  for (let i=0;i<11;i++) fps.update(dt);
  assert.ok(fps.left.arm.position.z<-.78 && fps.right.arm.position.z>-.55);
  for (const [name,p] of [[left,.15],[right,.3],[upper,.44],[left,.31],[null,0]]) {
    const previous = hands.map(h=>h.arm.position.clone());
    frame(name,p);
    hands.forEach((h,k)=>assert.ok(h.arm.position.distanceTo(previous[k])<.08, name));
  }
  for (let i=0;i<10;i++) frame(null,0);
  for (const {arm} of hands) assert.equal(arm.position.z,-.51);
  syncLinkedHands(fps,{body_breaks:["arm_right"]});
  frame(left,.3);
  syncLinkedHands(fps,{body_breaks:[]});
  frame(left,.33);
  assert.ok(fps.right.arm.visible && fps.right.arm.position.z>-.55);
  fps.update(dt,false,{name:"sign_red",stage:"windup",progress:1});
  const fresh = new FpsHandRig(camera);
  fresh.setVisible(true);
  fresh.bobPhase = fps.bobPhase - dt * 2.6;
  fresh.update(dt,false,{name:"sign_red",stage:"windup",progress:1});
  camera.updateMatrixWorld(true);
  for (const hand of ["left","right"]) {
    const sleeve = rig=>rig[hand].arm.getObjectByName("forearm").matrixWorld;
    assert.ok(sleeve(fps).equals(sleeve(fresh)));
  }
});
