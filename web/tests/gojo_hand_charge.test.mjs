import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {test} from 'node:test';
registerHooks({resolve(s,c,next){if(s==='three') return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  if(s.startsWith('three/addons/'))return {url:new URL('../vendor/three/examples/jsm/'+s.slice(13),import.meta.url).href,shortCircuit:true};if(/^\/[a-z_]+\.js$/.test(s))return {url:new URL('..'+s,import.meta.url).href,shortCircuit:true};return next(s,c);}});
const {Scene,PerspectiveCamera,Vector3} = await import('three');
const {FpsHandRig}=await import('../fps_hand_rig.js');
const {AnimeCombatRig}=await import('../anime_combat_rig.js');
const {hasHandCharge}=await import('../anime_fx_director.js');
test('on desktop and portrait, the first-person charge follows the posed fingertips and vanishes on release',()=>{
 for(const aspect of [920/570,420/790]){
  const cam=new PerspectiveCamera(65,aspect,.01,200),hands=new FpsHandRig(cam);
  cam.position.set(-3,7,8);cam.rotation.set(.1,.6,.3);hands.setVisible(true);
  const point=hand=>hands.root.worldToLocal(hand.fingers.index.userData.tip.localToWorld(new Vector3(0,.008,-.036)));
  for(const [gesture,prop] of [['sign_blue','blueOrb'],['sign_red','redOrb'],['sign_purple','purpleOrb']]){
    hands.update(.1,false,{name:gesture,stage:'windup',progress:.80});
    assert.equal(hands[prop].visible,true);
    let expected=point(hands.right);
    if(gesture==='sign_purple'){
      const tip=name=>hands.right.fingers[name].userData.tip.getWorldPosition(new Vector3());
      const thumb=tip('thumb'), middle=tip('middle');
      assert.ok(thumb.distanceTo(middle)<.018*hands.right.arm.scale.x);
      expected=hands.root.worldToLocal(thumb.lerp(middle,.5));
    }
    assert.ok(hands[prop].position.distanceTo(expected)<1e-7);
    hands.update(.1,false,{name:gesture,stage:'release',progress:.9});
    assert.equal(hands[prop].visible,false);
  }
 }
});
test('world charge belongs to the verified caster sockets; no head-centered duplicate, no charge on release',()=>{
 const rig=new AnimeCombatRig('gojo_satoru',new Scene());
 const actor={id:'g',preset:'gojo_satoru',pos:[4,7,-2],yaw:1,pose:'idle',hp:100,scale:1};
 for(const [skill,action] of [['lapse_blue','cast_blue'],['reversal_red','cast_red'],['hollow_purple','cast_purple']]){
  const chant={caster_id:'g',caster_preset:'gojo_satoru',skill,progress:.80,released:false};
  assert.ok(hasHandCharge(chant));
  rig.update(actor,{action,progress:.80},.05,null,false,{handChant:chant});
  if(skill==='hollow_purple'){
   const mid=rig.leftHand.getWorldPosition(new Vector3()).lerp(rig.rightHand.getWorldPosition(new Vector3()),.5);
   assert.ok(rig.fusedHandOrb.visible);assert.ok(rig.fusedHandOrb.getWorldPosition(new Vector3()).distanceTo(mid)<1e-6);
  }else{
   assert.equal(rig.rightHandOrb.visible,true);
   assert.equal(rig.rightHandOrb.parent.name,'socket:cast_right');
  }
  rig.update(actor,{action:action+'_release',progress:.85},.05,null,false,{handChant:{...chant,released:true}});
  assert.ok(!rig.fusedHandOrb.visible && !rig.rightHandOrb.visible && !rig.leftHandOrb.visible);
  rig.update(actor,{action:'idle',progress:.1},.05,null,false,{handChant:{...chant,caster_id:'not-g'}});
  assert.ok(!rig.fusedHandOrb.visible && !rig.rightHandOrb.visible && !rig.leftHandOrb.visible);
 }
 assert.equal(hasHandCharge({caster_preset:'gojo_satoru',skill:'unlimited_void'}),false);
});

test("only R32 debris hurls use a rough tumbling solid; they have no luminous rings or trail",async()=>{
 const {makeDebrisHurl,updateDebrisHurl}=await import("../debris_hurl_fx.js");
 for(const skill of ["dismantle","lapse_blue","fuga_flame","cleave"])assert.equal(makeDebrisHurl({skill}),null);
 const shot=makeDebrisHurl({id:"p1",skill:"debris_hurl",radius:2});shot.group.position.set(3,1,4);
 updateDebrisHurl(shot,.2);const rot=shot.rubble.rotation.toArray();updateDebrisHurl(shot,.5);
 assert.deepEqual(shot.group.position.toArray(),[3,1,4]);assert.notDeepEqual(shot.rubble.rotation.toArray(),rot);
 assert.equal(shot.group.children.length,1);assert.equal(shot.rubble.material.emissive.getHex(),0);
 assert.equal(shot.rubble.material.roughness,1);assert.equal(shot.trail,undefined);
});

test("Gojo's hands pull Blue inward, recoil on Red, and drive Purple only on confirmed release",()=>{
  const cam=new PerspectiveCamera(65,16/9,.01,200), hands=new FpsHandRig(cam);
  hands.setVisible(true);
  const update=(name,stage,progress)=>{
    hands.update(.016,false,{name,stage,progress});
    return hands.right.arm.position.clone();
  };
  const blueEarly=update("sign_blue","windup",.15);
  assert.ok(update("sign_blue","windup",.85).z>blueEarly.z+.10);
  const redWindup=update("sign_red","windup",.90);
  assert.ok(update("sign_red","release",.795).z>redWindup.z+.08);
  assert.equal(hands.redOrb.visible,false);
  const purpleWindup=update("sign_purple","windup",.84);
  assert.ok(update("sign_purple","release",.79).z<purpleWindup.z-.12);
  assert.equal(hands.purpleOrb.visible,false);
  const seal=update("sign_void_seal","open",0);
  assert.ok(update("sign_void_seal","open",.99).y<seal.y-.08);
  assert.equal(hands.sealRing.visible,false);
});

test("third-person Gojo seal has one raised arm; the kickback is Gojo-specific and not sourced from windup",()=>{
  const scene=new Scene();
  const gojo=new AnimeCombatRig("gojo_satoru",scene), sukuna=new AnimeCombatRig("ryomen_sukuna",scene);
  const at=(id,preset)=>({id,preset,pos:[0,0,0],yaw:0,pose:"idle",hp:100,scale:1});
  gojo.update(at("g","gojo_satoru"),{action:"cast_void_seal",progress:.8},.05);
  sukuna.update(at("s","ryomen_sukuna"),{action:"cast_shrine_seal",progress:.8},.05);
  assert.ok(gojo.rightShoulder.rotation.x < gojo.leftShoulder.rotation.x-.7);
  assert.ok(Math.abs(sukuna.rightShoulder.rotation.x-sukuna.leftShoulder.rotation.x)<.01);
  gojo.update(at("g","gojo_satoru"),{action:"cast_red",progress:.8},.05);
  const before=gojo.spine.rotation.x;
  gojo.update(at("g","gojo_satoru"),{action:"cast_red_release",progress:.08},.05);
  assert.ok(gojo.spine.rotation.x<before-.15);
});

test("approved seven-head model moves its skin and mounts the real cast sockets at metre scale",async()=>{
  const {bindGojoVoxelActor}=await import("../gojo_voxel_adapter.js");
  const scene=new Scene(), rig=new AnimeCombatRig("gojo_satoru",scene);
  const art=bindGojoVoxelActor(rig,scene);
  const actor={id:"g",preset:"gojo_satoru",pos:[0,2,0],yaw:0,pose:"idle",hp:100,body_height:1.90};
  const action={action:"cast_blue",progress:.86};
  art.update(actor,false);
  const arms=["Forearm_R","Forearm_L"].map(n=>art.bones.get(n));
  const before=arms.map(a=>a.quaternion.clone());
  rig.update(actor,action,.05);
  art.update(actor,false);
  assert.equal(art.root.visible,true);
  assert.equal(art.root.position.y,2);
  assert.ok(Math.abs(art.model.userData.characterProfile.heads-7)<.15);
  assert.ok(Math.abs(art.root.scale.y-1)<1e-8);
  assert.ok(arms.some((a,i)=>a.quaternion.angleTo(before[i])>.1));
  assert.equal(rig.rightHandOrb.parent.parent.name.startsWith("Socket_Cast_"),true);
  art.update(actor,true); assert.equal(art.root.visible,false);
  art.dispose();assert.equal(art.root.parent,null);
});
