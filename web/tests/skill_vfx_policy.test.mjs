import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {projectileLook,localImpactReceipt,impactArt,impactPose} from "../skill_vfx_policy.js";

test("projectiles have distinct silhouettes, with a bounded wake only for Purple",()=>{
  assert.deepEqual(projectileLook("fuga_flame"),{kind:"flame",wake:0});
  assert.deepEqual(projectileLook("dismantle"),{kind:"contact-only",wake:0});
  assert.deepEqual(projectileLook("world_cutting_slash"),{kind:"local-negative",wake:0});
  assert.deepEqual(projectileLook("lapse_blue"),{kind:"orb",wake:0});
  assert.deepEqual(projectileLook("reversal_red"),{kind:"orb",wake:0});
  assert.deepEqual(projectileLook("hollow_purple"),{kind:"orb",wake:6.5});
  assert.deepEqual(projectileLook("unlimited_purple"),{kind:"orb",wake:8});
  assert.deepEqual(projectileLook("custom","crater"),{kind:"crater",wake:0});
});

test("nearby impacts use real contacts, never an aim point, a miss or projectile disappearance",()=>{
  const receipt={kind:"structure",skill:"magic_missile",contact:[3,4,5],aim:[50,0,0],color:"#abc"};
  assert.deepEqual(localImpactReceipt(receipt),{point:[3,4,5],color:"#abc"});
  assert.deepEqual(localImpactReceipt({...receipt,destruction_center:[3,4,6]}).point,[3,4,6]);
  for (const kind of ["miss","surface_cut","canceled","expiry",undefined]){
    assert.equal(localImpactReceipt({...receipt,kind}),null);
  }
  for(const skill of ["dismantle","cleave","world_cutting_slash"]){
    assert.equal(localImpactReceipt({...receipt,skill}),null);
  }
  assert.equal(localImpactReceipt({...receipt,contact:null}),null);
});

test("production arena carries the local negative mask through every compositor stage",()=>{
  const read=(name)=>readFileSync(new URL(name,import.meta.url),"utf8");
  const arena=read("../anime_arena.js"),cinema=read("../anime_shaders.js");
  assert.match(arena,/composer\.addPass\(preserveCutMask\(bloom\)\);/);
  assert.match(cinema,/gl_FragColor = vec4\(col, sceneColor\.a\);/);
  assert.match(arena,/composer\.addPass\(new WorldSlashOutputPass\(\)\);/);
  assert.doesNotMatch(arena,/new OutputPass\(/);
});

test("no cinematic bow or drawn arrow remains over the live Furnace projectile",()=>{
  const arena=readFileSync(new URL("../anime_arena.js",import.meta.url),"utf8");
  const director=readFileSync(new URL("../anime_fx_director.js",import.meta.url),"utf8");
  const rig=readFileSync(new URL("../anime_combat_rig.js",import.meta.url),"utf8");
  assert.match(arena,/makeFurnacePlume\(item\.radius\)/);
  assert.doesNotMatch(director,/fugaCastGroup|fugaNockedArrow|arrowLen/);
  assert.doesNotMatch(rig,/flameBow|arrowShaft/);
  assert.match(rig,/placeDrawnFurnace\(this\.furnaceEmber,this\.root\.worldToLocal\(this\.furnacePalmB\)/);
});

test("signed contact beats sell the force: Blue pulls, Red snaps out, Purple hits heavier",()=>{
  const blue=impactArt("lapse_blue"),red=impactArt("reversal_red"),purple=impactArt("hollow_purple");
  assert.ok(impactPose(blue.beat,.35).radial < impactPose(blue.beat,0).radial);
  assert.ok(impactPose(red.beat,.35).radial > .8);
  assert.ok(purple.duration>red.duration && impactPose(purple.beat,.2).depth<1);
  assert.notEqual(impactArt("fuga_flame").beat,impactArt("magic_missile").beat);
  for(const art of [blue,red,purple,impactArt("fuga_flame"),impactArt("magic_missile")]){
    assert.equal(impactPose(art.beat,1).opacity,0);
  }
});
