import test from "node:test";
import assert from "node:assert/strict";
import { fpsCastLocalReleaseAt, fpsCastPose } from "../fps_reworked_cast_poses.js";

const names = ["sign_blue","sign_red","sign_purple","sign_unlimited_purple","sign_dismantle","sign_cleave"];
const wind = (name,p=1) => fpsCastPose(name,"windup",p);
const release = (name,p) => fpsCastPose(name,"release",p);
const curl = (hand,digit) => hand.fingers[digit][0]+hand.fingers[digit][3];

test("only intended casts opt in, ACK intervals are bounded, and invalid progress cannot poison a pose",()=>{
  for(const excluded of ["idle","sign_fuga","sign_shrine_seal","sign_void_seal","sign_world_slash","toString"]){
    assert.equal(wind(excluded),null);
    assert.equal(fpsCastLocalReleaseAt(excluded),null);
  }
  assert.ok(fpsCastLocalReleaseAt("sign_dismantle")<fpsCastLocalReleaseAt("sign_cleave"));
  for(const name of names){
    assert.ok(fpsCastLocalReleaseAt(name)>0 && fpsCastLocalReleaseAt(name)<1);
    assert.equal(fpsCastPose(name,"cancelled",.8),null);
    assert.deepEqual(wind(name,NaN),wind(name,0));
    assert.deepEqual(release(name,4),release(name,1));
  }
});

test("each cast starts and ends in guard, and switches to its actual release without snapping",()=>{
  for(const name of names){
    for(const side of ["left","right"]){
      const start=wind(name,0)[side], loaded=wind(name)[side], fired=release(name,0)[side], end=release(name,1)[side];
      if(!loaded) continue;
      assert.equal(start.weight,0,`${name} from guard`);
      assert.equal(end.weight,0,`${name} back to guard`);
      assert.deepEqual(fired,loaded,`${name} windup→release pose continuous`);
    }
    for(const progress of [0,.25,.5,.75,1]) assert.equal(release(name,progress).charge,"none");
  }
});

test("Blue draws two extended fingers towards the caster; Red flicks one pointed finger outward",()=>{
  const blue=wind("sign_blue"), red=wind("sign_red");
  assert.equal(blue.charge,"blue");assert.equal(red.charge,"red");
  assert.ok(curl(blue.right,"index")<.1 && curl(blue.right,"middle")<.1);
  assert.ok(curl(red.right,"index")<.1 && curl(red.right,"middle")>1.8);
  assert.ok(release("sign_blue",.42).right.position[2]>blue.right.position[2]+.15);
  assert.ok(release("sign_red",.26).right.position[2]<red.right.position[2]-.20);
});

test("Purple visibly joins two separate charges into one, separates open palms on release, and retains the heavier variant",()=>{
  for(const name of ["sign_purple","sign_unlimited_purple"]){
    const [early,merged,fired]=[wind(name,.30),wind(name),release(name,.46)];
    const gap = (pose) => pose.right.position[0]-pose.left.position[0];
    assert.equal(early.charge,"split");assert.equal(merged.charge,"purple");
    assert.ok(gap(early)>gap(merged)*2 && gap(fired)>gap(merged)*2);
    for(const side of ["left","right"]){
      assert.ok(curl(merged[side],"ring")>curl(fired[side],"ring")+.4);
      assert.ok(fired[side].position[2]<merged[side].position[2]-.13);
    }
  }
  assert.ok(release("sign_unlimited_purple",.46).right.position[2]<release("sign_purple",.46).right.position[2]-.045);
});

test("Dismantle is a quick two-finger flick; Cleave is a long right knife-hand crossing down and left",()=>{
  const dismantle=wind("sign_dismantle").right, flick=release("sign_dismantle",.25).right;
  const cleave=wind("sign_cleave").right, chop=release("sign_cleave",.54).right;
  assert.ok(curl(dismantle,"index")<.1 && curl(dismantle,"middle")<.15 && curl(dismantle,"ring")>2);
  assert.ok(["index","middle","ring","pinky"].every((d)=>curl(cleave,d)<.1));
  assert.ok(flick.position[0]>.05 && flick.position[1]>chop.position[1]+.09,"short forward finger flick stays right of center");
  assert.ok(cleave.position[0]>.18 && chop.position[0]<-.05 && chop.position[1]<cleave.position[1]-.11);
  assert.ok(chop.rotation[0]>0 && chop.rotation[2]<-.4,"cut keeps the sleeve below the wrist");
  for(const name of ["sign_dismantle","sign_cleave"]){
    assert.equal(wind(name).charge,"none");
    assert.equal(wind(name).left,undefined);
  }
});
