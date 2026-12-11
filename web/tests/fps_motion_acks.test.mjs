import test from "node:test";
import assert from "node:assert/strict";
import { FpsMotionAcks } from "../fps_gestures.js";

test("one physical input consumes exactly one matching reply, preserves all four steps",()=>{
  const a=new FpsMotionAcks(),who="gojo";
  for(const [i,expected] of ["punch_r","hook_l","brace_kick","uppercut_r"].entries()){
    const motion_request_id=a.issue(who,"melee",0);
    const r={motion_request_id,ok:true,actor:who,combo_step:i+1};
    assert.equal(a.consume(r,who,10).name,expected);
    assert.equal(a.consume(r,who,11),null);
  }
});

test("whiffs are not hits; a blocked cast, duplicate or wrong actor never plays a hand seal",()=>{
  const m=new FpsMotionAcks();
  const request=kind=>({motion_request_id:m.issue("gojo",kind,10)});
  assert.deepEqual(m.consume({...request("melee"),ok:false,reason:"miss"},"gojo",20),
    {name:"whiff_r",duration:.22,contact:false});
  assert.equal(m.consume({...request("skill"),ok:true,skill_result:{ok:false,skill:"reversal_red"}},"gojo",30),null);
  assert.equal(m.consume({...request("skill"),ok:true,skill:"magic_missile"},"rival",30),null);
  assert.equal(m.consume({...request("skill"),ok:true,skill:"magic_missile"},"gojo",3000),null);
  assert.equal(m.consume({...request("skill"),ok:true,skill:"magic_missile"},"gojo",40).name,"sign_missile");
});

test("World Slash chants do not start a local release timer; the range launch points immediately",()=>{
  const a=new FpsMotionAcks(), who="sukuna", skill="world_cutting_slash";
  const confirm=(extras)=>a.consume({
    motion_request_id:a.issue(who,"skill",0), ok:true, actor:who,
    skill_result:{ok:true, skill, ...extras},
  },who,10);
  assert.equal(confirm({chant_started:true}),null);
  assert.equal(confirm({projectile_ids:[]}),null);
  assert.equal(confirm({projectile_ids:["shot:1"]}).releaseOnly,true);
});

test("accepted native chants never run a second first-person release timer",()=>{
  const ack=new FpsMotionAcks(), who="caster";
  for(const skill of ["fuga_flame","lapse_blue","reversal_red","hollow_purple"]){
    const id=ack.issue(who,"skill",0);
    assert.equal(ack.consume({motion_request_id:id,actor:who,ok:true,
      skill_result:{skill,ok:true,chant_started:true}},who,4),null);
  }
});
