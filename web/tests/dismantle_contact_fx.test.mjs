import assert from "node:assert/strict";
import {registerHooks} from "node:module";
import {readFileSync} from "node:fs";
import {test} from "node:test";

registerHooks({resolve(name,ctx,next) {
  if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene, Vector3} = await import("three");
const {DismantleContactFx,dismantleSegments} = await import("../dismantle_contact_fx.js");
const net = {kind:"net_contact",skill:"dismantle",seq:23,point:[0,8,0],direction:[0,0,-1],width:11.4,height:6.4,density:9};
const tap = {kind:"actor_hit",skill:"dismantle",seq:24,point:[0,8,0],direction:[0,0,-1],damage:36};

test("only authoritative Dismantle contacts render; Cleave, launch and miss never become these cuts",()=>{
  assert.equal(dismantleSegments(tap).length,1);
  assert.equal(dismantleSegments({...tap,damage:0}).length,0);
  assert.equal(dismantleSegments({...tap,kind:"miss"}).length,0);
  assert.equal(dismantleSegments({...net,skill:"cleave"}).length,0);
  assert.equal(dismantleSegments({...net,direction:[0,0,0]}).length,0);
  assert.equal(dismantleSegments({...net,width:NaN}).length,0);
  assert.equal(dismantleSegments(net).length,14);
  assert.deepEqual(dismantleSegments(net),dismantleSegments({...net}));
  assert.ok(dismantleSegments(net).flat().every(([x,y,z])=>Math.abs(x)<=5.700001 && Math.abs(y-8)<=3.200001 && z===0));
});

test("each net stroke has straight parallel rails and no thickness in the combat plane",()=>{
  const scene=new Scene(), fx=new DismantleContactFx(scene);
  fx.sync([net]);
  fx.advance(0);
  const mesh=scene.children[0];
  const position=mesh.geometry.getAttribute("position");
  assert.equal(position.count,14*60);
  for(let i=0;i<position.count;i+=60){
    const point=k=>new Vector3().fromBufferAttribute(position,i+k);
    const dir=point(59).sub(point(0)).normalize();
    const rail=[point(0),point(1)];
    const ribbon=mesh.geometry.getAttribute("ribbon");
    for(let j=0;j<60;j++){
      assert.ok(Math.abs(point(j).z-point(0).z)<1e-6,"no curved/cylindrical cross section");
      assert.ok(point(j).sub(rail[ribbon.getZ(i+j)]).cross(dir).length()<2e-6,"straight along full stroke");
    }
  }
  assert.equal(mesh.material.depthWrite,false);
});

test("receipts consume once and expire from the bounded visual pool",()=>{
  const scene=new Scene(), fx=new DismantleContactFx(scene);
  fx.sync([tap,net,net,tap]);
  fx.advance(0);
  assert.equal(scene.children.length,2);
  assert.deepEqual(fx.diagnostics.map(x=>x.kind),["net_contact","actor_hit"]);
  for(let i=0;i<6;i++)fx.advance(.05);
  assert.equal(scene.children.length,0);
  fx.sync([tap,net]);
  assert.equal(scene.children.length,0);
  fx.reset();
  fx.sync([tap]);
  assert.equal(scene.children.length,1);
});

test("production hides ordinary Dismantle in flight and supports both charge keys", async ()=>{
  const arena=readFileSync(new URL("../anime_arena.js",import.meta.url),"utf8");
  const {visibleArenaProjectile} = await import("../skill_vfx_policy.js");
  assert.equal(visibleArenaProjectile({skill:"dismantle"}),false);
  assert.equal(visibleArenaProjectile({skill:"world_cutting_slash",world_slash_lock:true}),false);
  for (const skill of ["fuga_flame","amplification_blue","reversal_red"]) {
    assert.equal(visibleArenaProjectile({skill}),true);
  }
  assert.match(arena,/projectiles\.filter\(visibleArenaProjectile\)/);
  assert.match(arena,/slashContactFx\.sync\(payload\.skill_contacts\)/);
  assert.match(arena,/slashSpreadFx\.sync\(payload\.skill_contacts\)/);
  assert.match(arena,/canChargeSlash\(\) && \(key === "1" \|\| key === "2"\)/);
  assert.match(arena,/startSlashHold\(key === "1" \? "dismantle" : "cleave"/);
  assert.match(arena,/type:"player_control",skill_key:key/);
});
