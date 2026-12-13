import { registerHooks } from "node:module";
import test from "node:test";
import assert from "node:assert/strict";
import { fpsCastLocalReleaseAt, fpsCastPose } from "../arena/fps_cast_hand_tracks.js";

const names = ["sign_blue","sign_red","sign_purple","sign_unlimited_purple","sign_dismantle","sign_cleave"];
const wind = (name,p=1) => fpsCastPose(name,"windup",p);
const release = (name,p) => fpsCastPose(name,"release",p);
const curl = (hand,digit) => hand.fingers[digit][0]+hand.fingers[digit][3];

test("only intended casts opt in, ACK intervals are bounded, and invalid progress cannot poison a pose",()=>{
  for(const excluded of ["idle","sign_fuga","sign_shrine_seal","sign_void_seal","sign_world_slash","toString"]){
    assert.equal(wind(excluded),null);
    assert.equal(fpsCastLocalReleaseAt(excluded),null);
  }
  assert.ok(fpsCastLocalReleaseAt("sign_dismantle")<fpsCastLocalReleaseAt("sign_cleave"));
  for(const name of names){
    assert.ok(fpsCastLocalReleaseAt(name)>0 && fpsCastLocalReleaseAt(name)<1);
    assert.equal(fpsCastPose(name,"cancelled",.8),null);
    assert.deepEqual(wind(name,NaN),wind(name,0));
    assert.deepEqual(release(name,4),release(name,1));
  }
});

test("each cast starts and ends in guard, and switches to its actual release without snapping",()=>{
  for(const name of names){
    for(const side of ["left","right"]){
      const start=wind(name,0)[side], loaded=wind(name)[side], fired=release(name,0)[side], end=release(name,1)[side];
      if(!loaded) continue;
      assert.equal(start.weight,0,`${name} from guard`);
      assert.equal(end.weight,0,`${name} back to guard`);
      assert.deepEqual(fired,loaded,`${name} windup→release pose continuous`);
    }
    for(const progress of [0,.25,.5,.75,1]) assert.equal(release(name,progress).charge,"none");
  }
});

test("Blue draws two extended fingers towards the caster; Red flicks one pointed finger outward",()=>{
  const blue=wind("sign_blue"), red=wind("sign_red");
  assert.equal(blue.charge,"blue");assert.equal(red.charge,"red");
  assert.ok(curl(blue.right,"index")<.1 && curl(blue.right,"middle")<.1);
  assert.ok(curl(red.right,"index")<.1 && curl(red.right,"middle")>1.8);
  assert.ok(release("sign_blue",.42).right.position[2]>blue.right.position[2]+.15);
  assert.ok(release("sign_red",.26).right.position[2]<red.right.position[2]-.20);
});

test("Purple visibly joins two separate charges into one, flicks the middle finger on release, and retains the heavier variant",()=>{
  for(const name of ["sign_purple","sign_unlimited_purple"]){
    const [early,merged,fired]=[wind(name,.30),wind(name),release(name,.46)];
    const gap = (pose) => pose.right.position[0]-pose.left.position[0];
    assert.equal(early.charge,"split");assert.equal(merged.charge,"purple");
    assert.ok(gap(early)>gap(merged)*2 && gap(fired)>gap(merged)*2);
    for(const side of ["left","right"]){
      const digit = side === "right" ? "middle" : "ring";
      assert.ok(curl(merged[side],digit)>curl(fired[side],digit)+.4);
      assert.ok(fired[side].position[2]<merged[side].position[2]-.13);
    }
  }
  assert.ok(release("sign_unlimited_purple",.46).right.position[2]<release("sign_purple",.46).right.position[2]-.045);
});

test("Dismantle traces a diagonal with one finger and Cleave spreads a flat palm",()=>{
  const start=wind("sign_dismantle").right, end=release("sign_dismantle",.36).right;
  const contact=release("sign_cleave",.54).right;
  for(const pose of [start,end]){
    assert.ok(curl(pose,"index")<.1);
    assert.ok(["middle","ring","pinky"].every(d=>curl(pose,d)>2));
  }
  assert.ok(end.position[0]>start.position[0]+.2 && end.position[1]>start.position[1]+.12);
  assert.ok(["index","middle","ring","pinky"].every(d=>curl(contact,d)<.12));
  const spread=Object.values(contact.fingers).map(f=>f[1]);
  assert.ok(spread.every((angle,i)=>!i || spread[i-1]>angle+.15));
  for(const name of ["sign_dismantle","sign_cleave"]){
    assert.equal(wind(name).charge,"none");
    assert.equal(wind(name).left,undefined);
  }
});

registerHooks({ resolve(specifier, context, next) {
  return next(specifier === "three"
    ? new URL("../vendor/three/build/three.module.min.js", import.meta.url).href
    : specifier, context);
}});
const { PerspectiveCamera, Vector3 } = await import("three");
const { FpsHandRig } = await import("../fps_hand_rig.js");

test("posed fingertips stay in frame and both wrists continue across the director release", () => {
  for (const aspect of [16/9, 9/16, 9/19.5]) {
    const camera = new PerspectiveCamera(46, aspect, .1, 420);
    const rig = new FpsHandRig(camera);
    rig.setVisible(true);
    const hands = [rig.left, rig.right];
    for (const name of [...names, "sign_shrine_seal", "sign_fuga", "sign_world_slash"]) {
      const start = name === "sign_cleave" ? 0 : .78;
      const sample = (stage, t) => {
        const progress = stage === "release" ? start + (1 - start) * t : t;
        rig.update(0, false, {name, stage, progress});
        for (const hand of hands) {
          for (const pivot of Object.values(hand.fingers)) {
            const tip = pivot.userData.tip.getWorldPosition(new Vector3()).project(camera);
            assert.ok(tip.toArray().every(v => Math.abs(v) < 1), [aspect, name, stage, t, tip.toArray()]);
          }
        }
      };
      for (let i = 0; i <= 50; ++i) sample("windup", i / 50);
      const loaded = hands.map(hand => hand.arm.matrix.clone());
      sample("release", 0);
      hands.forEach((hand, i) => assert.ok(hand.arm.matrix.equals(loaded[i]), name));
      for (let i = 1; i <= 50; ++i) sample("release", i / 50);
    }
  }
});

test("the drawn flame spans the two posed hands and clears on release or interruption", () => {
  const camera = new PerspectiveCamera(58, 9/16, .1, 100);
  camera.position.set(3, 7, -2);
  camera.rotation.set(.25, -.6, .1);
  const rig = new FpsHandRig(camera);
  rig.setPreset("ryomen_sukuna");
  rig.setVisible(true);
  const middle = (hand, joint) => {
    const at = name => joint(hand.fingers[name].userData).getWorldPosition(new Vector3());
    return rig.root.worldToLocal(at("index").lerp(at("middle"), .5));
  };
  for (const progress of [.45, .8, 1]) {
    rig.update(.016, false, {name:"sign_fuga", stage:"windup", progress});
    const guide = middle(rig.left, f => f.tip);
    const pull = middle(rig.right, f => f.knuckles[0]);
    assert.ok(rig.fugaBow.visible && rig.handMeshes.right.visible);
    assert.ok(rig.fugaBow.position.distanceTo(pull.clone().lerp(guide, .83)) < 1e-7);
    assert.ok(new Vector3(0, 0, 1).applyQuaternion(rig.fugaBow.quaternion)
      .distanceTo(guide.sub(pull).normalize()) < 1e-7);
    assert.ok(rig.left.fingers.index.userData.knuckles.every(j => j.rotation.x <= 0));
    assert.ok(rig.right.fingers.index.userData.knuckles.every(j => j.rotation.x < -.4));
  }
  rig.update(.016, false, {name:"sign_fuga", stage:"release", progress:.78});
  assert.equal(rig.fugaBow.visible, false);
  rig.triggerGesture("sign_fuga", 1);
  rig.update(.55);
  assert.ok(rig.fugaBow.visible);
  rig.update(.016, false, null);
  assert.equal(rig.fugaBow.visible, false);
});

test("voxel hands keep their articulated tips, contact plane and timed finger release", () => {
  const rig = new FpsHandRig(new PerspectiveCamera(58, 16/9, .01, 100));
  rig.setVisible(true);
  const tip = (digit, hand = rig.right) =>
    hand.fingers[digit].userData.tip.getWorldPosition(new Vector3());
  for (const preset of ["gojo_satoru", "ryomen_sukuna"]) {
    rig.setPreset(preset);
    for (const hand of [rig.left, rig.right]) {
      assert.ok(hand.palm.getObjectByName("palm_voxel").geometry.attributes.color);
      for (const [digit, pivot] of Object.entries(hand.fingers)) {
        const segments = [];
        pivot.traverse(node => { if (node.isMesh) segments.push(node); });
        assert.equal(segments.length, digit === "thumb" ? 2 : 3);
        assert.ok(segments.every(mesh => mesh.material.vertexColors && mesh.geometry.attributes.color));
      }
    }
  }
  rig.update(0, false, {name:"sign_cleave", stage:"release", progress:.52});
  const depths = Object.keys(rig.right.fingers).map(name => tip(name).z);
  assert.ok(Math.max(...depths) - Math.min(...depths) < .01);
  rig.update(0, false, {name:"sign_shrine_seal", stage:"windup", progress:1});
  for (const digit of ["middle", "ring"]) {
    const separation = tip(digit).x - tip(digit, rig.left).x;
    assert.ok(separation > 0 && separation < .018);
  }

  rig.setPreset("gojo_satoru");
  for (const name of ["sign_purple", "sign_unlimited_purple"]) {
    rig.update(0, false, {name, stage:"windup", progress:1});
    assert.ok(tip("thumb").distanceTo(tip("middle")) < .016);
    rig.update(0, false, {name, stage:"release", progress:.79});
    const { thumb, middle } = rig.handMeshes.right.fingerCurl;
    assert.ok(thumb < .7 && middle > 1.2);
    rig.update(0, false, {name, stage:"release", progress:.84});
    assert.ok(rig.handMeshes.right.fingerCurl.middle < .05);
    assert.ok(tip("thumb").distanceTo(tip("middle")) > .08);
  }
});
