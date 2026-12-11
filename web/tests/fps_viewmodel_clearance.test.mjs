import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
registerHooks({resolve(specifier,ctx,next){
  return specifier==="three"?{url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true}:next(specifier,ctx);
}});
const {PerspectiveCamera,Vector3}=await import("three");
const {FpsHandRig}=await import("../fps_hand_rig.js");
test("hand charge is anchored at the fingertip below aim, and release hides it",()=>{
  const camera=new PerspectiveCamera(46,16/9,.10,420);
  const rig=new FpsHandRig(camera);rig.setVisible(true);
  rig.update(0,false,{name:"sign_blue",stage:"windup",progress:.55});
  assert.ok(rig.blueOrb.visible);
  camera.updateMatrixWorld(true);
  const tip=rig.right.fingertips.index.getWorldPosition(new Vector3());
  const orb=rig.blueOrb.getWorldPosition(new Vector3());
  assert.ok(tip.distanceTo(orb)<.0001);
  assert.ok(orb.project(camera).y<-.25);
  rig.update(0,false,{name:"sign_blue",stage:"release",progress:.9});
  assert.equal(rig.blueOrb.visible,false);
});

const sign = (name,stage="windup",progress=.55) => ({name,stage,progress});
const ndc = (node,camera) => node.getWorldPosition(new Vector3()).project(camera);
const inLowerView = (pt) => Math.abs(pt.x)<.96 && pt.y>-.97 && pt.y<-.10;
const palmNormal = (hand) => new Vector3(0,1,0).applyQuaternion(hand.arm.quaternion);

for (const aspect of [16/9,9/16]) {
  test(`formed domain seals are readable within the lower view on aspect ${aspect}`,()=>{
    const camera=new PerspectiveCamera(46,aspect,.10,420);
    const rig=new FpsHandRig(camera);rig.setVisible(true);
    rig.update(0,false,sign("sign_void_seal"));
    const index=ndc(rig.right.fingertips.index,camera), middle=ndc(rig.right.fingertips.middle,camera);
    assert.ok(inLowerView(index) && inLowerView(middle),"both extended fingertips must be visible");
    assert.ok(ndc(rig.right.fingers.index,camera).x<ndc(rig.right.fingers.middle,camera).x);
    assert.ok(index.x>middle.x+.02,"tips reverse their base order to form a visible cross");
    assert.ok(rig.right.knuckles.ring.rotation.x>.8 && rig.left.knuckles.ring.rotation.x<.08,
      "anatomical right hand seals while the left remains support");
    assert.ok(ndc(rig.sealRing,camera).y<-.35);
    rig.setPreset("ryomen_sukuna");
    rig.update(0,false,sign("sign_shrine_seal"));
    for(const hand of [rig.left,rig.right]){
      for(const digit of ["middle","ring"]) assert.ok(inLowerView(ndc(hand.fingertips[digit],camera)));
      assert.ok(ndc(hand.fingertips.middle,camera).y>ndc(hand.fingertips.pinky,camera).y+.12);
    }
    assert.equal(rig.left.fingers.thumb.rotation.y,-rig.right.fingers.thumb.rotation.y);
    assert.ok(palmNormal(rig.left).x>.8 && palmNormal(rig.right).x<-.8,
      "palms face one another, not the scene");
    const position = (tip) => tip.getWorldPosition(new Vector3());
    for (const digit of ["middle", "ring"]) {
      const left = position(rig.left.fingertips[digit]), right = position(rig.right.fingertips[digit]);
      assert.ok(left.x < right.x && left.distanceTo(right)<.008,
        "each finger meets its counterpart without crossing the midline");
    }
    assert.ok(position(rig.left.fingertips.middle).distanceTo(position(rig.left.fingertips.ring))>.013,
      "the two contact points stay distinct in both aspect ratios");
    assert.ok(Math.abs(ndc(rig.left.fingertips.middle,camera).y-ndc(rig.left.fingertips.ring,camera).y)>.026,
      "both pairs must read as separate contact points in the player view");
    for (const hand of [rig.left,rig.right]) {
      for (const digit of ["thumb","index","pinky"]) {
        assert.ok(hand.knuckles[digit].rotation.x>.7, "other digits fold out of the seal");
      }
    }
    assert.ok(ndc(rig.sealRing,camera).y<-.35);
    rig.update(0,false,sign("sign_shrine_seal","release",1));
    assert.equal(rig.sealRing.visible,false);
  });
}

test("Cleave visibly chambers, crosses down on release, then settles back to guard",()=>{
  const camera=new PerspectiveCamera(46,9/16,.10,420);
  const rig=new FpsHandRig(camera);rig.setVisible(true);
  rig.update(0,false,null);
  const guard = rig.right.arm.position.clone();
  rig.setPreset("ryomen_sukuna");
  rig.update(0,false,sign("sign_cleave","windup",0));
  assert.ok(rig.right.arm.position.distanceTo(guard)<.0001);
  rig.update(0,false,sign("sign_cleave"));
  const chamber = ndc(rig.right.fingertips.middle,camera);
  const wound = rig.right.arm.position.clone();
  assert.ok(inLowerView(chamber) && chamber.x>.35);
  rig.update(0,false,sign("sign_cleave","release",0));
  assert.ok(rig.right.arm.position.distanceTo(wound)<.0001,"no jump when contact phase starts");
  rig.update(0,false,sign("sign_cleave","release",.54));
  const cut = ndc(rig.right.fingertips.middle,camera);
  assert.ok(inLowerView(cut) && cut.x<-.12 && cut.y<chamber.y-.12,"knife hand sweeps diagonally, not a center poke");
  rig.update(0,false,sign("sign_cleave","release",1));
  assert.ok(rig.right.arm.position.distanceTo(guard)<.0001);
});

for(const aspect of [16/9,9/16]){
  test(`Furnace braces with two upright left fingers and hooks the draw with the right on aspect ${aspect}`,()=>{
    const camera=new PerspectiveCamera(46,aspect,.10,420);
    const rig=new FpsHandRig(camera);rig.setVisible(true);rig.setPreset("ryomen_sukuna");
    const pt=(hand,digit)=>hand.fingertips[digit].getWorldPosition(new Vector3());
    const brace=()=>pt(rig.left,"index").lerp(pt(rig.left,"middle"),.5);
    const hook=()=>rig.right.knuckles.index.getWorldPosition(new Vector3())
      .lerp(rig.right.knuckles.middle.getWorldPosition(new Vector3()),.5);
    rig.update(0,false,null);
    const guardThumbBase = rig.left.fingers.thumb.position.x;
    const assertLeftDigitOrder = () => {
      const screenX = (d) => ndc(rig.left.fingers[d],camera).x;
      assert.ok(screenX("thumb") > screenX("index") &&
        screenX("index") > screenX("middle") &&
        screenX("middle") > screenX("ring") &&
        screenX("ring") > screenX("pinky"),
        "viewed from behind a raised left hand, the thumb is on screen right");
      assert.ok(ndc(rig.left.fingertips.thumb,camera).x > screenX("middle"),
        "folded thumb remains on the index side of the hand");
    };
    rig.update(0,false,sign("sign_fuga","windup",.44));
    assertLeftDigitOrder();
    const guide=brace(), catchFire=hook();
    const initial=rig.fugaBow.scale.z;
    assert.ok(rig.right.arm.visible,"right hand begins in the frame");
    for(const finger of ["index","middle"]){
      assert.ok(rig.right.knuckles[finger].rotation.x>1.22,"right fingers visibly hook back");
      assert.ok(rig.right.fingers[finger].rotation.x<.75,"hook bends at the second joint, not a closed fist");
    }
    assert.ok(rig.right.fingers.ring.rotation.x>1.3);
    rig.update(0,false,sign("sign_fuga","windup",1));
    assertLeftDigitOrder();
    const pull=hook(),fire=rig.fugaBow.getWorldPosition(new Vector3());
    assert.ok(!rig.right.arm.visible && rig.left.arm.visible,"only the left hand stays visible at full draw");
    assert.ok(rig.fugaBow.scale.x>.04,"fire ribbon is wide enough to read on both screens");
    assert.ok(brace().distanceTo(guide)<.0005, "left fork stays forward");
    assert.ok(pull.z>catchFire.z+.12*narrow(aspect), "right hand draws back");
    assert.ok(palmNormal(rig.left).z<-.81,"left palm faces forward, away from the camera");
    for(const finger of ["index","middle"]){
      const tip=pt(rig.left,finger);
      assert.ok(inLowerView(tip.clone().project(camera)));
      assert.ok(tip.y>rig.left.fingers[finger].getWorldPosition(new Vector3()).y+.061*narrow(aspect),
        "extended left fingers rise above their bases");
      assert.ok(rig.left.knuckles[finger].rotation.x<.06);
    }
    for(const finger of ["thumb","ring","pinky"]){
      assert.ok(rig.left.knuckles[finger].rotation.x>.72,"the other three left digits are folded");
    }
    assert.ok(rig.fugaBow.visible && rig.fugaBow.scale.z>initial+.015*narrow(aspect));
    assert.ok(fire.distanceTo(pull.clone().lerp(guide,.83))<1e-5 && inLowerView(fire.project(camera)));
    assert.ok(rig.fugaBow.children.every(x=>!["CylinderGeometry","TorusGeometry","ConeGeometry"].includes(x.geometry.type)));
    rig.update(0,false,sign("sign_fuga","release",.26));
    assertLeftDigitOrder();
    assert.equal(rig.fugaBow.visible,false);
    assert.ok(!rig.right.arm.visible,"release hand stays near the cheek until recovery");
    assert.ok(brace().distanceTo(guide)<.0005);
    assert.ok(rig.right.knuckles.middle.rotation.x<.10, "right fingers open while left is still braced");
    rig.update(0,false,sign("sign_fuga","release",1));
    assert.ok(rig.right.arm.visible && rig.right.arm.position.x>.24*narrow(aspect));
    rig.update(0,false,null);
    assert.equal(rig.left.fingers.thumb.position.x,guardThumbBase,"Furnace layout does not leak to other poses");
  });
}

for(const aspect of [16/9,9/16]){
  test(`World Slash has a readable clasp and forward point without an aim ring on aspect ${aspect}`,()=>{
    const camera=new PerspectiveCamera(46,aspect,.10,420);
    const rig=new FpsHandRig(camera);rig.setVisible(true);rig.setPreset("ryomen_sukuna");
    rig.update(0,false,sign("sign_world_slash"));
    const lead=rig.right.fingertips.index, clasp=rig.left.fingertips.index;
    const d=()=>lead.getWorldPosition(new Vector3()).distanceTo(clasp.getWorldPosition(new Vector3()));
    const gap=d(), prep=rig.right.arm.position.clone();
    assert.ok(inLowerView(ndc(lead,camera)) && inLowerView(ndc(clasp,camera)));
    assert.ok(gap<.135 && !rig.sealRing.visible);
    rig.update(0,false,sign("sign_world_slash","release",.18));
    assert.ok(inLowerView(ndc(lead,camera)) && rig.right.arm.position.z<prep.z-.15);
    assert.ok(d()>gap*1.5 && rig.right.knuckles.index.rotation.x<.05);
    assert.ok(!rig.sealRing.visible);
    rig.update(0,false,sign("sign_world_slash","release",1));
    assert.ok(rig.right.arm.position.x>.23*narrow(aspect), "returns to guard");
  });
}
function narrow(aspect){return Math.min(1,aspect/1.22);}

test("Black Flash accents the released knuckle, not anticipation; recovery draws hands in",()=>{
  const camera=new PerspectiveCamera(46,16/9,.10,420);
  const rig=new FpsHandRig(camera);rig.setVisible(true);
  rig.update(0,false,sign("sign_black_flash","windup",.8));
  const prep=rig.right.arm.position.clone();
  assert.ok(!rig.bfSpark.visible);
  rig.update(0,false,sign("sign_black_flash","release",.26));
  assert.ok(rig.right.arm.position.z<prep.z-.28);
  assert.ok(rig.bfSpark.visible);
  assert.ok(rig.bfSpark.getWorldPosition(new Vector3()).distanceTo(rig.right.fingers.middle.getWorldPosition(new Vector3()))<1e-5);
  rig.update(0,false,sign("sign_black_flash","release",.85));
  assert.ok(!rig.bfSpark.visible);
  rig.update(0,false,sign("sign_rct","windup",.5));
  assert.ok(rig.left.arm.position.distanceTo(rig.right.arm.position)<.26);
  assert.ok(inLowerView(ndc(rig.sealRing,camera)));
});
