import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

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
const T = await import("three");
const {AnimeCombatRig} = await import("../anime_combat_rig.js");
const {bindVoxelRosterActor} = await import("../voxel_roster_adapter.js");
const {readMahoragaAdaptation} = await import("../mahoraga_adaptation.js");

for (const [preset, body_height] of [["mahoraga",3.25],["merged_beast_agito",2.38]]) {
  test(preset + " uses the visible combat skin, grounded step and authoritative adaptation", () => {
    const scene = new T.Scene(), rig = new AnimeCombatRig(preset,scene);
    const skin = bindVoxelRosterActor(preset,rig,scene);
    const actor = {id:preset+"-shadow-owner", preset, body_height, pos:[0,0,0],
      yaw:0, pose:"idle", adaptation:{families:[],turn_seq:0}};
    const bone = name => skin.model.getObjectByName(name);
    const tick = (hidden=false) => {
      rig.update(actor,null,.05,readMahoragaAdaptation(actor));
      skin.update(actor,hidden,elapsed+=.05,.05);
      skin.root.updateMatrixWorld(true);
    };
    let elapsed=0;
    tick();
    const meshes=[];
    skin.model.traverseVisible(n => {if(n.isMesh || n.isSprite) meshes.push(n);});
    assert.equal(meshes.length,1);
    const mesh=meshes[0];
    assert.ok(mesh.isSkinnedMesh && mesh.material.depthTest && mesh.material.depthWrite);
    const geom=mesh.geometry;
    geom.computeBoundingBox();
    const depth=geom.boundingBox.getSize(new T.Vector3()).z * skin.root.scale.z;
    assert.ok(depth > body_height*.3, "side and rear have substantial depth");
    assert.ok(Math.abs(skin.root.scale.y*skin.model.userData.height-body_height)<1e-5);
    assert.equal(skin.root.scale.x,skin.root.scale.z);
    const foot = side => bone("Foot_"+side).getWorldPosition(new T.Vector3());
    const sole = foot("R").y;
    const swing = [];
    actor.pose="run";
    for(let i=0;i<24;i++){
      actor.pos[2] += body_height*.09;
      tick();
      const l=foot("L"),r=foot("R");
      swing.push(l.z-r.z);
      assert.ok(Math.abs(Math.min(l.y,r.y)-sole)<.002, "stance foot stays grounded");
    }
    assert.ok(Math.max(...swing) > body_height*.14 && Math.min(...swing)<-body_height*.14);
    for(let i=0;i<16;i++){
      actor.pos[0] += body_height*.09;
      tick();
      assert.ok(Math.abs(Math.min(foot("L").y,foot("R").y)-sole)<.002, "strafe foot stays grounded");
    }
    const thigh=bone("Thigh_L").rotation.x;
    actor.void_controlled=true;
    tick();
    assert.equal(bone("Thigh_L").rotation.x,thigh);
    actor.void_controlled=false;
    actor.pose="windup";
    tick();
    const held=bone("UpperArm_R").rotation.x;
    actor.pose="combo_1";
    tick();
    assert.ok(bone("UpperArm_R").rotation.x < held - .65);
    actor.pose="hit_heavy";
    tick();
    assert.ok(bone("Torso").rotation.x < .1);
    if(preset==="mahoraga"){
      actor.pose="idle";
      for(let i=0;i<18;i++)tick();
      const halo=bone("AdaptationWheel");
      const normal = new T.Vector3(0,1,0).applyQuaternion(halo.getWorldQuaternion(new T.Quaternion()));
      assert.ok(normal.y>.9999);
      const direction = () => new T.Vector3(0,0,1).applyQuaternion(halo.getWorldQuaternion(new T.Quaternion()));
      const initial = direction();
      actor.adaptation.turn_seq=1;
      for(let i=0;i<8;i++)tick();
      const yaw = Math.atan2(initial.x,initial.z);
      const final = direction();
      assert.ok(Math.abs(Math.atan2(final.x,final.z)-yaw-Math.PI/4)<1e-5);
    }
    tick(true);
    assert.equal(skin.root.visible,false);
    skin.dispose();
    rig.dispose();
    assert.equal(skin.root.parent,null);
  });
}
