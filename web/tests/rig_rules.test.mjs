import assert from "node:assert/strict";
import { registerHooks } from "node:module";

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three") {
      return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    }
    if (specifier.startsWith("three/addons/")) {
      return { url: new URL("../vendor/three/examples/jsm/" + specifier.slice("three/addons/".length), import.meta.url).href, shortCircuit: true };
    }
    return next(specifier, context);
  },
});
const { Scene, Vector3 } = await import("three");
const { AnimeCombatRig } = await import("../anime_combat_rig.js");
const { bindArenaRig, RIG_SCHEMA } = await import("../rig_rules.js");

const scene = new Scene();
const presets = ["gojo_satoru", "ryomen_sukuna", "mahoraga", "merged_beast_agito"];
for (const preset of presets) {
  const actor = new AnimeCombatRig(preset, scene);
  assert.ok(actor.rigBinding);
  const spec = actor.rigBinding.describe();
  assert.equal(spec.schema, RIG_SCHEMA);
  assert.equal(spec.space, "parent-local");
  assert.ok(spec.joints.every(joint => joint.offset.every(Number.isFinite)));
  assert.equal(spec.joints[0].parent, null);
  const ids = new Set();
  for (const { id, parent } of spec.joints) {
    assert.ok(!ids.has(id) && (parent === null || ids.has(parent)));
    ids.add(id);
  }
  assert.equal(spec.joints.some(j => j.id === "wheel"), preset === "mahoraga");
  assert.equal(spec.joints.some(j => j.id === "beastTail"), preset === "merged_beast_agito");
  assert.equal(actor.leftHandOrb.parent.name, "socket:cast_left");
  assert.equal(actor.rightHandOrb.parent.name, "socket:cast_right");
  assert.equal(actor.flameBow.parent.name, "socket:grip_left");
  if (actor.wheel) assert.equal(actor.rigBinding.socket("adaptation_wheel").parent, actor.wheel);
  if (actor.beastTail) assert.equal(actor.rigBinding.socket("tail_base").parent, actor.beastTail);
  for (const action of ["idle", "run", "combo_0", "dash", "chant", "hit", "stun", "launched"]) {
    actor.update({ pos: [4, 3.4, -7], yaw: .47, scale: 1, pose: action }, { action, progress: .42 }, 1 / 60);
    assert.ok(actor.rigBinding.socketWorld("cast_left").distanceTo(actor.leftHand.getWorldPosition(new Vector3())) < 1e-8);
  }
  const old = actor.rigBinding.socketWorld("cast_left");
  actor.leftShoulder.rotation.x += .5;
  assert.ok(actor.rigBinding.socketWorld("cast_left").distanceTo(old) > .01);
  actor.leftElbow.rotation.x = -100;
  actor.rightKnee.rotation.x = NaN;
  actor.rigBinding.constrainPose();
  assert.equal(actor.leftElbow.rotation.x, -2.65);
  assert.equal(actor.rightKnee.rotation.x, .06);
  actor.leftHand.position.set(6, 6, 6);
  actor.rigBinding.resetCorePose();
  assert.deepEqual(actor.leftHand.position.toArray(), spec.joints.find(j => j.id === "leftHand").offset);
  actor.rightHand.removeFromParent();
  assert.throws(() => bindArenaRig(actor), /rightHand/);
  actor.rightElbow.add(actor.rightHand);
  actor.dispose();
}
assert.equal(scene.children.length, 0);
console.log("PASS anime-rig/1: four rigs, 32 poses, limits, rest offsets, named sockets, parent validation");

// Use the actual outlined boot vertices, not the root or an unposed capsule.
for (const preset of presets) {
  const rig = new AnimeCombatRig(preset, new Scene());
  const v = new Vector3();
  for (const y of [-1.17, .3426, 28.8]) {
    for (const [action,p] of [["idle",0],["duel_stride",.71],["hit",.5],["native_cleave_windup",.7],["duel_prepare",.43]]) {
      rig.update({pos:[4,y,-7],yaw:.62,scale:1.2,pose:action},{action,progress:p},1/60);
      rig.root.updateMatrixWorld(true);
      const lows = [rig.leftKnee,rig.rightKnee].map(knee => {
        const boot = knee.children.find(n => n.isMesh && Math.abs(n.position.y + .86) < 1e-5);
        let low = Infinity;
        boot.traverse(mesh => {
          const verts=mesh.geometry.attributes.position;
          for(let i=0;i<verts.count;i++) low=Math.min(low,v.fromBufferAttribute(verts,i).applyMatrix4(mesh.matrixWorld).y);
        });
        return low;
      });
      assert.ok(Math.abs(Math.min(...lows) - y) < 1e-5, [preset,y,action,lows]);
    }
  }
  rig.dispose();
}
