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
const {bindGojoVoxelActor} = await import("../gojo_voxel_adapter.js");

for (const preset of ["gojo_satoru","ryomen_sukuna"]) {
  test(preset+" visible combat skin turns into travel, shuffles, plants, casts and freezes", () => {
    const scene=new T.Scene(), rig=new AnimeCombatRig(preset,scene);
    const art=preset==="gojo_satoru" ? bindGojoVoxelActor(rig,scene) : bindVoxelRosterActor(preset,rig,scene);
    const actor={id:preset,preset,body_height:1.9,pos:[0,.557,0],pose:"run",yaw:0};
    const bone=name=>art.model.getObjectByName(name);
    const step=(x,z,action=null,duel=true)=>{
      actor.pos[0]+=x; actor.pos[2]+=z;
      rig.update(actor,action,1/60,null,duel);
      art.update(actor,false,1,1/60);
      art.root.updateMatrixWorld(true);
    };
    const yaw=()=>{
      const v=new T.Vector3(0,0,1).applyQuaternion(bone("Hips").getWorldQuaternion(new T.Quaternion()));
      return Math.atan2(v.x,v.z);
    };
    step(0,0);
    const heights=["L","R"].map(s=>bone("Foot_"+s).getWorldPosition(new T.Vector3()).y);
    const values=["UpperArm_R","Forearm_L","Thigh_L","Shin_R","Torso"].map(name=>({name,angles:[]}));
    for(let i=0;i<90;i++){
      step(.12,0);
      if(i<35) continue;
      assert.ok(yaw()>1.25,"pelvis faces travel, not target");
      assert.equal(actor.yaw,0);
      assert.equal(rig.root.rotation.y,0);
      const low=Math.min(...["L","R"].map(s=>bone("Foot_"+s).getWorldPosition(new T.Vector3()).y));
      assert.ok(Math.abs(low-Math.min(...heights))<1e-5);
      for (const {name,angles} of values) angles.push(bone(name).rotation[name==="Torso"?"y":"x"]);
    }
    for(const {name,angles} of values) assert.ok(Math.max(...angles)-Math.min(...angles)>.25,name);
    const frozen=bone("UpperArm_R").quaternion.clone();
    actor.void_controlled=true;
    step(.12,0);
    assert.ok(frozen.angleTo(bone("UpperArm_R").quaternion)<1e-6);
    actor.void_controlled=false;
    const cast={action:preset==="gojo_satoru"?"cast_void_seal":"cast_shrine_seal",progress:.82};
    step(.12,0,cast);
    assert.equal(rig.stride.weight,0);
    assert.ok(frozen.angleTo(bone("UpperArm_R").quaternion)>.2);
    for(let i=0;i<50;i++)step(0,-.025,null,false);
    assert.ok(Math.abs(yaw())<.25,"short steps back retain guard");
    for(let i=0;i<60;i++)step(0,-.12,null,false);
    assert.ok(Math.abs(yaw())>2.8,"sustained withdrawal turns away even outside 1v1");
    let neck=bone("Head").quaternion.clone();
    for(let i=0;i<12;i++){
      actor.yaw=(i%2?1:-1)*.01;
      step(0,-.12,null,false);
      assert.ok(neck.angleTo(bone("Head").quaternion)<.2,"no neck snap at rear yaw seam");
      neck.copy(bone("Head").quaternion);
    }
    const phase=rig.stride.phase;
    for(let i=0;i<12;i++)step(0,0);
    assert.equal(rig.stride.phase,phase,"repeated snapshots do not advance steps");
    step(20,0);
    assert.equal(rig.stride.weight,0,"teleport does not create a run");
    art.dispose();
    rig.dispose();
  });
}
