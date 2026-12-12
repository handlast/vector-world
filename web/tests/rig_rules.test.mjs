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
  assert.equal(actor.furnaceFlame.parent.name, "socket:cast_left");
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

// Furnace uses animated ribbons on open hands, never a drawn implement.
const { PerspectiveCamera, Box3 } = await import("three");
const { FpsHandRig } = await import("../fps_hand_rig.js");
const { makeFurnacePlume, updateFurnacePlume } = await import("../furnace_flame_fx.js");
{
  const fx=makeFurnacePlume(2);
  const b=new Box3().setFromObject(fx);
  assert.ok(b.min.z < -5 && b.max.z > 0);
  assert.ok(fx.children.every(o=>o.geometry.type==="BufferGeometry" && o.material.isShaderMaterial));
  assert.ok(fx.children.some(o=>o.material.uniforms.core.value===1));
  const z=fx.scale.z;
  updateFurnacePlume(fx,2.5,{charge:.4,opacity:.6});
  assert.ok(fx.scale.z < z);
  assert.equal(fx.children[0].material.uniforms.t.value,2.5);
  assert.ok(fx.children[0].material.uniforms.opacity.value < .6);
  const sukuna = new AnimeCombatRig("ryomen_sukuna",new Scene());
  const actor={id:"su",pos:[0,0,0],yaw:0,scale:1,pose:"windup"};
  sukuna.update(actor,{action:"cast_fuga_bow",progress:.75},1/60);
  assert.equal(sukuna.furnaceFlame.visible,true);
  assert.equal(sukuna.furnaceLeftPalm.visible,true);
  assert.equal(sukuna.leftHandDefault.visible,false);
  sukuna.update(actor,{action:"cast_fuga_bow_release",progress:.15},1/60);
  assert.equal(sukuna.furnaceFlame.visible,false);
  assert.equal(sukuna.furnaceLeftPalm.visible,true);
  sukuna.update({...actor,pose:"idle"},null,1/60);
  assert.equal(sukuna.furnaceLeftPalm.visible,false);
  assert.equal(sukuna.leftHandDefault.visible,true);
  sukuna.dispose();
  const fp=new FpsHandRig(new PerspectiveCamera());
  fp.setVisible(true);
  fp.update(1/60,false,{name:"sign_fuga",progress:.70,stage:"windup"});
  assert.equal(fp.fugaFlame.visible,true);
  fp.update(1/60,false,{name:"sign_fuga",progress:.87,stage:"release"});
  assert.equal(fp.fugaFlame.visible,false);
  fp.root.removeFromParent();
}
