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

// Independent oracle on actual shoe mesh vertices (not the proxy ankles).
function visibleSole(art) {
  art.root.updateMatrixWorld(true);
  const feet=["L","R"].map(s=>art.model.getObjectByName("Foot_"+s));
  const skins=[];
  art.model.traverse(mesh=>{
    if(!mesh.isSkinnedMesh || mesh.name.endsWith("_voxel")&&!feet.some(f=>mesh.name===f.name+"_voxel")) return;
    const {position,skinIndex,skinWeight}=mesh.geometry.attributes;
    for (const foot of feet) {
      const joint=mesh.skeleton.bones.indexOf(foot);
      if(joint<0)continue;
      const local=new T.Matrix4().copy(foot.matrixWorld).invert().multiply(mesh.matrixWorld);
      const point=new T.Vector3();
      const xyz=[];
      for(let i=0;i<position.count;i++){
        if(skinIndex.getX(i)===joint&&skinWeight.getX(i)>.99)xyz.push(...point.fromBufferAttribute(position,i).applyMatrix4(local).toArray());
      }
      if(xyz.length)skins.push({foot,xyz});
    }
  });
  assert.equal(skins.length,2);
  return ()=>{
    let low=Infinity;
    for(const {foot,xyz} of skins){
      const m=foot.matrixWorld.elements;
      for(let i=0;i<xyz.length;i+=3)low=Math.min(low,m[1]*xyz[i]+m[5]*xyz[i+1]+m[9]*xyz[i+2]+m[13]);
    }
    return low;
  };
}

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
    const footLow=visibleSole(art);
    step(0,0);
    const ground=footLow();
    const values=["UpperArm_R","Forearm_L","Thigh_L","Shin_R","Torso"].map(name=>({name,angles:[]}));
    for(let i=0;i<90;i++){
      step(.12,0);
      if(i<35) continue;
      assert.ok(yaw()>1.25,"pelvis faces travel, not target");
      assert.equal(actor.yaw,0);
      assert.equal(rig.root.rotation.y,0);
      const cut=footLow()-ground-2*bone("Hips").position.y*rig.stride.flight*art.root.scale.y;
      assert.ok(Math.abs(cut)<.02,"contact still reaches the visible sole");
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

for (const preset of ["gojo_satoru","ryomen_sukuna"]) {
  for (const speed of [.013175, .01646875]) test(preset+" sprint "+(speed*1000)+" m/s advances legs between 60 Hz packets, drives the knee and has a flight phase",()=>{
    const scene=new T.Scene(), rig=new AnimeCombatRig(preset,scene);
    const art=preset==="gojo_satoru" ? bindGojoVoxelActor(rig,scene) : bindVoxelRosterActor(preset,rig,scene);
    const actor={id:preset,preset,body_height:1.9,body_radius:.34,pos:[0,.557,0],pose:"run",yaw:0};
    const bone=name=>art.model.getObjectByName(name);
    const steps=[], knees=[], soles=[], head=[], rolls=[];
    const footLow=visibleSole(art);
    for(let i=0;i<480;i++) {
      const ms=i*1000/240;
      if(i%4===0) {
        actor.pos[2]=ms*speed;
        rig.stride.path.push(actor,{server_time:ms/1000,tick:i},ms);
      }
      const before=rig.stride.phase;
      rig.update(actor,null,1/240,null,true,{frameStart:ms});
      art.update(actor,false,ms/1000,1/240);
      art.root.updateMatrixWorld(true);
      if(i<240) continue;
      const gap=actor.pos[2]-art.root.position.z;
      assert.ok(gap>=0 && gap<=.24+1e-6,"never predict or trail outside actor");
      steps.push(rig.stride.phase-before);
      knees.push(bone("Shin_R").rotation.x);
      head.push(bone("Head").getWorldPosition(new T.Vector3()).y);
      soles.push(footLow());
      rolls.push(...rig.stride.rolls);
    }
    assert.ok(Math.min(...steps)>.04 && Math.max(...steps)<.09);
    assert.ok(Math.max(...knees)>1.85 && Math.min(...knees)<.2);
    const low=Math.min(...soles), lift=Math.max(...soles)-low;
    assert.ok(lift>.04 && lift<.07);
    assert.ok(Math.max(...head)-Math.min(...head)<.16,"bounded vertical bob");
    assert.ok(soles.filter(y=>y<low+.001).length>65);
    assert.ok(Math.min(...rolls)<-.12&&Math.max(...rolls)>.18,"both visible heel-strike and toe-off");
    assert.equal(rig.afterimages.length,0);
    art.dispose(); rig.dispose();
  });
}

test("no old pose trailing through a hit, a blink, a floor change or a new scene",()=>{
  const rig=new AnimeCombatRig("gojo_satoru",new T.Scene());
  const path=rig.stride.path;
  const point=new T.Vector3();
  const push=(t,x,changes={},scene_id="tokyo")=>{
    const actor=Object.freeze({id:"a",pose:"run",pos:Object.freeze([x,0,0]),...changes});
    path.push(actor,{server_time:t/1000,scene_id,tick:t},t);
    path.present(point,actor,t+2);
    return actor;
  };
  for(const [x,changes,scene] of [[15], [.3,{pose:"hit"}],[.3,{pose:"dash"}],
    [.3,{skill_windup:{}}],[.3,{void_controlled:true}],[.3,{vertical_speed:2}],
    [.3,{pos:[.3,.3,0]}],[.3,{},"station"]]) {
    push(0,0);
    const a=push(16,.15);
    assert.ok(point.x<.15);
    path.present(point,a,35);
    assert.equal(point.x,.15);
    const next=push(32,x,changes,scene);
    assert.deepEqual(point.toArray(),next.pos);
  }
  rig.dispose();
});

test("real travel reclaims the legs during a confirmed release, not its windup",()=>{
  const scene=new T.Scene(), rig=new AnimeCombatRig("gojo_satoru",scene);
  const art=bindGojoVoxelActor(rig,scene);
  const actor={id:"g",preset:"gojo_satoru",body_height:1.9,body_radius:.34,pos:[0,.557,0],pose:"run",yaw:0};
  const step=(action,p,dz=.09,context={})=>{
    actor.pos[2]+=dz;
    rig.update(actor,{action,progress:p},1/60,null,false,context);
    art.update(actor,false);
  };
  for(let i=0;i<45;i++)step("cast_red",i/45);
  assert.equal(rig.stride.phase,0);
  assert.equal(rig.stride.weight,0);
  const release=()=>art.bones.get("UpperArm_R").quaternion.clone();
  step("cast_red_release",.01);const early=release();
  step("cast_red_release",.10);
  assert.ok(rig.stride.weight<.005,"the contact beat keeps its stance");
  for(let i=0;i<20;i++)step("cast_red_release",.14 + i*.019,.09,{handChant:{caster_id:"g",skill:"reversal_red",released:true}});
  assert.ok(rig.stride.phase>2&&rig.stride.weight>.8,"legs move while the Red release is still present");
  assert.ok(early.angleTo(release())>.35);
  for(let i=0;i<75;i++)step("run",0,0);
  assert.ok(rig.stride.weight<.005,"holding a motion tag cannot create imaginary steps");
  actor.combat_motion={stage:"windup",skill:"reversal_red",p:.5};
  step("run",0);
  assert.equal(rig.stride.weight,0,"own authoritative windup wins");
  art.dispose();rig.dispose();
});

test("close lateral circling preserves aim silhouette, sprint and withdrawal still turn into travel",()=>{
  const rig=new AnimeCombatRig("gojo_satoru",new T.Scene());
  const actor={id:"g",preset:"gojo_satoru",body_height:1.9,pos:[0,.56,0],pose:"run",yaw:0};
  const drive=(n,x,z,targetRange)=>{for(let i=0;i<n;i++){
    actor.pos[0]+=x;actor.pos[2]+=z;
    rig.update(actor,null,1/60,null,false,{targetRange});
  }};
  drive(45,.115,0,2.8);
  assert.ok(Math.abs(rig.stride.turn)<.86,"stay in guard while stepping near the target");
  assert.ok(rig.stride.weight>.9);
  actor.locomotion_mode="sprint";
  drive(45,.22,0,2.8);
  assert.ok(rig.stride.turn>1.3,"committed sprint follows the path");
  assert.equal(rig.root.rotation.y,0,"never change authority-facing yaw");
  rig.dispose();
});

test("a legal .33m sprint sample never resets locomotion on a 20ms display interval",()=>{
  const rig=new AnimeCombatRig("gojo_satoru",new T.Scene());
  const actor={id:"g",preset:"gojo_satoru",body_height:1.9,pos:[0,.6,0],pose:"run",yaw:Math.PI/2,locomotion_mode:"sprint"};
  for(let i=0;i<80;i++){
    actor.pos[2]-=.329375;
    rig.update(actor,null,.02);
  }
  assert.ok(rig.stride.phase>20);
  assert.ok(rig.stride.weight>.97);
  assert.ok(Math.abs(rig.stride.turn)>1.3);
  rig.dispose();
});

test("a levitating director release is not treated as pavement mobility",()=>{
  const rig=new AnimeCombatRig("gojo_satoru",new T.Scene());
  const actor={id:"g",preset:"gojo_satoru",body_height:1.9,pos:[0,3.2,0],pose:"run",yaw:0};
  for(let i=0;i<25;i++){
    actor.pos[1]-=.08;actor.pos[2]+=.09;
    rig.update(actor,{action:"cast_red_release",progress:.1+i*.027,airborne:true},1/60);
  }
  assert.equal(rig.stride.phase,0);
  assert.equal(rig.stride.weight,0);
  for(let i=0;i<24;i++){
    actor.pos[2]+=.09;
    rig.update(actor,{action:"idle"},1/60);
  }
  assert.ok(rig.stride.weight>.95);
  rig.dispose();
});
