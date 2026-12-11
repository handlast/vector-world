import {registerHooks} from "node:module";
import assert from "node:assert/strict";
import {test} from "node:test";
registerHooks({resolve(name,ctx,next){
  if(name==="three") return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  if(name.startsWith("three/addons/")) return {url:new URL("../vendor/three/examples/jsm/"+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene,Vector3}=await import("three");
const {AnimeCombatRig}=await import("../anime_combat_rig.js");
const {makeFurnacePlume}=await import("../furnace_flame_fx.js");

test("third-person fire points from the drawing hand toward the forward yoke and clears when the cast releases",()=>{
  const rig=new AnimeCombatRig("ryomen_sukuna",new Scene());
  const actor={id:"s",pos:[2,0,3],scale:1,yaw:1,pose:"idle"};
  rig.update(actor,{action:"cast_fuga_bow",progress:.8},1/60);
  assert.ok(rig.furnaceEmber.visible);
  const midpoint=rig.rightHand.getWorldPosition(new Vector3()).lerp(rig.leftHand.getWorldPosition(new Vector3()),.83);
  assert.ok(midpoint.distanceTo(rig.furnaceEmber.getWorldPosition(new Vector3()))<.01);
  rig.update(actor,{action:"cast_fuga_bow_release",progress:.2},1/60);
  assert.ok(!rig.furnaceEmber.visible);
  const flame=makeFurnacePlume(2.4);
  assert.equal(flame.name,"furnace-flame-plume");
  assert.ok(flame.children.every(mesh=>!["ConeGeometry","CylinderGeometry"].includes(mesh.geometry.type)));
});

test("flame surge and counterflow keep the same six strips and limited embers",()=>{
  const flame=makeFurnacePlume(2.4);
  const strips=flame.children.filter(o=>o.isMesh);
  assert.equal(strips.length,6);
  assert.equal(flame.userData.flamePts.geometry.attributes.position.count,24);
  assert.ok(flame.scale.x >= 1.38);
  assert.match(strips[0].material.vertexShader,/u\*13\.0-t\*27\.0/);
  assert.match(strips[0].material.fragmentShader,/u\*20\.0-t\*35\.0/);
  assert.match(strips[0].material.vertexShader,/u\*13\.0\+t\*20\.0/);
});
