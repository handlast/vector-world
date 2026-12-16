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
const {BondEffects} = await import("../arena/bond_effects.js");

for(const [preset,skill,height,bone] of [
  ["ryomen_sukuna","dismantle",1.92,"UpperArm_R"],
  ["mahoraga","spatial_slash",3.8,"ExorcismBlade"],
  ["merged_beast_agito","agito_serpent_lash",2.46,"TailJaw"],
  ["yuta_okkotsu","iaido",1.80,"UpperArm_R"],
  ["rika","rika_slam",2.85,"Jaw"],
  ["rift_runner","ribbon_7000",1.8,"UpperArm_R"],
]){
  test(preset+" active pose follows the authoritative clock without drift",()=>{
    const scene=new T.Scene(), rig=new AnimeCombatRig(preset,scene);
    const skin=bindVoxelRosterActor(preset,rig,scene);
    const actor={id:preset,preset,body_height:height,pos:[0,0,0],pose:"idle",yaw:0};
    const pose=(stage,p)=>{
      actor.combat_motion={stage,skill,p};
      rig.update(actor,null,.05);
      skin.update(actor,false,.4,.05);
      skin.root.updateMatrixWorld(true);
      return skin.model.getObjectByName(bone).quaternion.clone();
    };
    const before=pose("windup",.55), strike=pose("release",.06);
    assert.ok(before.angleTo(strike)>.1);
    for(let i=0;i<8;i++)assert.ok(strike.angleTo(pose("release",.06))<1e-5);
    if(preset==="ryomen_sukuna"){
      assert.ok(!rig.leftHandDefault.visible && !rig.rightHandDefault.visible);
    }
    if(preset==="mahoraga"){
      const joint=skin.model.getObjectByName(bone);
      assert.equal(joint.parent.name,"Forearm_R");
      const mesh=skin.model.getObjectByProperty("isSkinnedMesh",true);
      const j=mesh.skeleton.bones.indexOf(joint);
      assert.ok(j>0);
      assert.ok(Array.from(mesh.geometry.attributes.skinIndex.array).includes(j));
    }
    if(preset==="yuta_okkotsu"){
      const blade=skin.model.getObjectByName("bond-katana");
      assert.equal(blade.parent.name,"Hand_R");
      actor.body_breaks=["arm_right"];
      pose("windup",.3);
      assert.equal(blade.parent.name,"Hand_L");
      actor.body_breaks.push("arm_left");
      pose("release",.3);
      assert.equal(blade.visible,false);
    }
    skin.dispose();
    assert.equal(skin.root.parent,null);
  });
}
test("contact only burst, bounded batch, no ghost effects after exit",()=>{
  const scene=new T.Scene(),effects=new BondEffects(scene);
  const cue={skill:"pair_beam",stage:"release",p:.16,amount:0,point:[0,1,13]};
  const actors=[{id:"a",preset:"yuta_okkotsu",yaw:0,body_height:1.8,pos:[0,0,0],combat_motion:cue}];
  effects.update({actors});
  const n=effects.mesh.count;
  cue.amount=19;
  effects.update({actors});
  assert.equal(effects.mesh.count,n+12);
  effects.update({actors:Array(100).fill(actors[0])});
  assert.equal(effects.mesh.count,768);
  effects.update({actors:[]});
  assert.equal(effects.mesh.visible,false);
  assert.equal(scene.children.length,1);
});

test("Agito's serpent stays on the back and shoulder at every sampled phase",()=>{
  const preset="merged_beast_agito", scene=new T.Scene();
  const rig=new AnimeCombatRig(preset,scene), skin=bindVoxelRosterActor(preset,rig,scene);
  const actor={id:preset,preset,body_height:2.46,pos:[0,0,0],pose:"idle",yaw:0};
  const joint=name=>skin.model.getObjectByName(name);
  const hips=joint("Hips");
  const local=name=>hips.worldToLocal(joint(name).getWorldPosition(new T.Vector3()));
  const chain=["Tail_01","Tail_02","Tail_03","Tail_04","TailHead"];
  const lengths=chain.map(name=>joint(name).position.length());
  for(const stage of ["windup","release"])for(let n=0;n<=24;n++){
    actor.combat_motion={stage,skill:"agito_serpent_lash",p:n/24};
    rig.update(actor,null,.05);
    skin.update(actor,false,n/12,.05);
    skin.root.updateMatrixWorld(true);
    const points=chain.map(local);
    assert.ok(points[0].z<-.10&&points[0].y>.10);
    for(const [i,v] of points.entries()){
      assert.ok(v.z<0||v.x<-.36);
      assert.ok(v.y>.10);
      if(i)assert.ok(Math.abs(v.distanceTo(points[i-1])-lengths[i])<1e-5);
    }
    assert.ok(local("TailJaw").x<-.32 && local("TailJaw").y>.58);
  }
  skin.dispose();
});
