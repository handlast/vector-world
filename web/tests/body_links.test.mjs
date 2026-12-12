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
import test from "node:test";
const { Scene, Vector3 } = await import("three");
const { AnimeCombatRig } = await import("../anime_combat_rig.js");
const {bindGojoVoxelActor} = await import("../gojo_voxel_adapter.js");
const {bindVoxelRosterActor} = await import("../voxel_roster_adapter.js");
const {DualScaleArenaRig} = await import("../prototypes/dual_scale_arena_rig.js");
const {bodyJoint, updateBodyLinks, syncLinkedHands} = await import("../body_links.js");

test("released joints fall independently of the actor and reset on all rig families", () => {
  const scene = new Scene();
  for (const preset of ["gojo_satoru","ryomen_sukuna","mahoraga","merged_beast_agito","colossus",
          "divine_dog_white","divine_dog_black","round_deer","piercing_ox","nue","great_serpent",
          "toad","max_elephant","rabbit_escape","dual_scale_pivot"]) {
    const rig = preset==="dual_scale_pivot"? new DualScaleArenaRig(scene) : new AnimeCombatRig(preset,scene);
    if(preset==="gojo_satoru") rig.gojoVoxel=bindGojoVoxelActor(rig,scene);
    else rig.rosterVoxel=bindVoxelRosterActor(preset,rig,scene);
    const root=rig.gojoVoxel?.root ?? rig.rosterVoxel?.root ?? rig.root;
    const actor={id:preset,pos:[0,0,0],body_height:2,yaw:0,body_breaks:["waist","arm_left","arm_right"]};
    const joints=actor.body_breaks.map(zone=>bodyJoint(rig,zone));
    assert.ok(joints[0],preset);
    if(preset!=="great_serpent") assert.ok(joints[1]&&joints[2],preset);
    for(let i=0;i<12;i++) updateBodyLinks(rig,actor,.1);
    const before=joints[0].getWorldPosition(new Vector3());
    root.position.x+=15;
    updateBodyLinks(rig,actor,.1);
    assert.ok(joints[0].getWorldPosition(new Vector3()).distanceTo(before)<.001,preset);
    updateBodyLinks(rig,{...actor,body_breaks:[]},.1);
    for(const joint of joints.filter(Boolean)) assert.ok(joint.matrixAutoUpdate,preset);
    rig.gojoVoxel?.dispose();
    rig.rosterVoxel?.dispose();
    rig.dispose();
  }
});
test("first-person arm state follows the watched actor",()=>{
  const hands={left:{arm:{}},right:{arm:{}},fugaBow:{},sealRing:{}};
  syncLinkedHands(hands,{body_breaks:["arm_left"]});
  assert.equal(hands.left.arm.visible,false);
  assert.equal(hands.right.arm.visible,true);
  syncLinkedHands(hands,{});
  assert.equal(hands.left.arm.visible,true);
});
