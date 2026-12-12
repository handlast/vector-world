import assert from "node:assert/strict";
import {test} from "node:test";
import {registerHooks} from "node:module";
registerHooks({resolve(name,ctx,next){
  if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene,PerspectiveCamera}=await import("three");
const {SlashContactFx,SlashContactCursor}=await import("../slash_contact_fx.js");
const receipt={seq:2,skill:"cleave",kind:"spiderweb_actor_contact",web_seq:1,damage:0,actor_id:"s",target_id:"g",
  point:[0,1,0],direction:[1,0,0],body_part:"Shin_R",body_uv:[.5,.2,.9],body_normal:[0,0,1]};
test("only confirmed typed Spiderweb body contact paints, and never flinches or uses a free card",()=>{
  const fx=new SlashContactFx(new Scene()), camera=new PerspectiveCamera(), calls=[];
  fx.sync([{...receipt,body_part:null},{...receipt,body_normal:[0,0,0]}]);
  fx.advance(.02,camera,true,null,(...args)=>calls.push(args));
  assert.equal(calls.length,0);
  fx.sync([receipt,receipt]);
  fx.advance(.02,camera,true,null,(...args)=>(calls.push(args),true));
  assert.equal(calls.length,1);
  assert.equal(calls[0][0].bodyPart,"Shin_R");
  assert.equal(fx.impactFor("g"),null);
  assert.equal(fx.followThroughFor("s"),null);
  assert.equal(fx.pool.filter(p=>p.group.visible).length,0);
  const cursor=new SlashContactCursor();
  assert.equal(cursor.consume([{...receipt,kind:"actor_hit"}]).length,0,"ordinary zero-damage contact must not stain");
});

test("Dismantle blood consumes only typed confirmed actor hits, not terrain or blocked contacts",()=>{
  const fx=new SlashContactFx(new Scene()),camera=new PerspectiveCamera(),calls=[];
  const e={...receipt,skill:"dismantle",kind:"actor_hit",damage:8};
  fx.sync([{...e,seq:1,kind:"terrain_hit"},{...e,seq:2,kind:"blocked"},{...e,seq:3,damage:0}]);
  fx.advance(.02,camera,true,null,(...args)=>(calls.push(args),true));
  assert.equal(calls.length,0);
  fx.sync([{...e,seq:4}]);fx.advance(.02,camera,true,null,(...args)=>(calls.push(args),true));
  assert.equal(calls.length,1);
  assert.equal(calls[0][0].skill,"dismantle");
  assert.equal(calls[0][0].bodyPart,"Shin_R");
  assert.equal(fx.diagnostics.active.some(e=>e.kind==="actor_hit"&&e.onSkin),true);
});
