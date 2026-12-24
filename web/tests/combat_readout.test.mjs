import test from "node:test";
import assert from "node:assert/strict";
import {createObserver} from "../arena/combat_readout.mjs";
const base=(n,change={})=>({scene_id:"ward",combat_session:{conn:1,round:1},tick:n,actors:[{id:"a",player_controlled:true,fps_hit:n?{seq:n,tier:"guarded"}:null,fps_contact:n?{seq:n,tier:"guarded",source:"a",target:"b"}:null}],...change});
test("only own exact source/target/sequence, one high-water mark; round baselines",()=>{
 const o=createObserver();assert.equal(o.frame(base(0),"a").hit,null);
 for(const [n,mutation] of [[1,{source:"other"}],[2,{target:""}],[3,{target:"a"}],[4,{seq:3}],[5,{tier:"crit"}]]){
  const s=base(n);Object.assign(s.actors[0].fps_contact,mutation);assert.equal(o.frame(s,"a").hit,null);
 }
 assert.equal(o.frame(base(6),"a").hit.seq,6);
 assert.equal(o.frame(base(2),"a"),null);assert.equal(o.frame(base(6),"a").hit.seq,6);
 assert.equal(o.frame(base(0,{combat_session:{conn:1,round:2}}),"a").hit,null);
 assert.equal(o.frame(base(7),"a"),null);
 o.reset();assert.equal(o.frame(base(7),"a").hit,null);
});
test("ACK/missing actor never becomes a skill; real snapshot charge and named cooldowns only",()=>{
 const o=createObserver(),s=base(1),a=s.actors[0]; a.gojo_technique={cooldowns:{hollow_purple:2,fake:NaN,other:false}};
 a.slash_charge={skill:"dismantle",progress:0};s.director={chant:{id:5,caster_id:"b",skill:"decoy",released:false}};
 let v=o.frame(s,"a");assert.deepEqual(v.phases,["蓄力 dismantle"]);assert.deepEqual(v.cooldowns,[["hollow_purple",2]]);
 assert.equal(o.frame({type:"ack",skill:"fake",ok:true},"a"),null);
 delete a.gojo_technique;delete a.slash_charge;a.pair={cooldowns:{}};
 v=o.frame(s,"a");assert.deepEqual(v.phases,[]);assert.deepEqual(v.cooldowns,[]);
 a.player_controlled=false;assert.equal(o.frame(s,"a"),null);
});

test("pair actor true pending skill is not release or a ready timer",()=>{
 const o=createObserver(),s=base(1),a=s.actors[0];
 a.pair_windup={skill:"rika_link",remaining:.2};a.pair={cooldowns:{}};
 let v=o.frame(s,"a");assert.deepEqual(v.phases,["前摇 rika_link"]);assert.deepEqual(v.cooldowns,[]);
 delete a.pair_windup; v=o.frame(s,"a");assert.deepEqual(v.phases,[]);
});
