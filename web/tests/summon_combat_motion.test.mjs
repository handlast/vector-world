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

test("fourth turn lights the live halo during restraint; reattachment waits for server", async () => {
  const {bodyJoint, updateBodyLinks} = await import("../body_links.js");
  const scene = new T.Scene(), rig = new AnimeCombatRig("mahoraga", scene);
  const skin = rig.rosterVoxel = bindVoxelRosterActor("mahoraga", rig, scene);
  const actor = {id:"guardian", preset:"mahoraga", body_height:3.25, pos:[0,0,0],
    pose:"idle", yaw:0, adaptation:{families:[{id:"domain_void", stacks:3}], last_family:"domain_void", turn_seq:3}};
  let elapsed = 0;
  function step() {
    rig.update(actor, null, .05, readMahoragaAdaptation(actor));
    skin.update(actor, false, elapsed+=.05, .05);
    updateBodyLinks(rig, actor, .05);
    skin.root.updateMatrixWorld(true);
  }
  step();
  const arm = bodyJoint(rig, "arm_left"), torso = skin.model.getObjectByName("Torso");
  const halo = skin.model.getObjectByName("AdaptationWheel");
  const start = halo.quaternion.clone(), frozen = torso.quaternion.clone();
  const mesh = skin.model.getObjectByProperty("isSkinnedMesh", true);
  const shader = {uniforms:{}, vertexShader:T.ShaderLib.standard.vertexShader,
    fragmentShader:T.ShaderLib.standard.fragmentShader};
  mesh.material.onBeforeCompile(shader);
  actor.void_controlled = true;
  actor.body_breaks = ["arm_left"];
  actor.adaptation.turn_seq = 4;
  actor.adaptation.families[0] = {id:"domain_void", stacks:4, immune:true};
  actor.adaptation.repairing = true;
  step();
  assert.equal(arm.matrixAutoUpdate, false);
  assert.ok(shader.uniforms.wheelLight.value > 0);
  assert.ok(start.angleTo(halo.quaternion) > 0);
  for (let i=0; i<9; i++) step();
  assert.equal(shader.uniforms.wheelLight.value, 0);
  assert.ok(Math.abs(start.angleTo(halo.quaternion)-Math.PI/4) < 1.e-5);
  assert.ok(torso.quaternion.equals(frozen));
  assert.equal(arm.matrixAutoUpdate, false, "the client cannot time out a severed joint");
  actor.body_breaks = [];
  delete actor.adaptation.repairing;
  step();
  assert.equal(arm.matrixAutoUpdate, true);
  assert.equal(rig.wheelCue.turnSeq, 4);
  assert.equal(readMahoragaAdaptation(actor).focus.label, "无量空处");
  skin.dispose();
  rig.dispose();
});
