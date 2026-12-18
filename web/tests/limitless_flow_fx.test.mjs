import test from "node:test";
import assert from "node:assert/strict";
import {registerHooks} from "node:module";
registerHooks({resolve(s,c,next){return s==="three"?{url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true}:next(s,c);}});
const {flightKind,fieldKind,makeLimitlessFlow,syncLimitlessField,advanceLimitless,makePurpleWake,updatePurpleWake}=await import("../limitless_flow_fx.js");
const EPS=1e-4;
const vertex=(attr,i)=>[attr.getX(i),attr.getY(i),attr.getZ(i)];
function avg(p,i,j){return vertex(p,i).map((x,k)=>(x+vertex(p,j)[k])/2);}
test("Retained auxiliary contours are bounded, physical depth-tested geometry",()=>{
  assert.equal(flightKind("unlimited_void"),undefined);assert.equal(fieldKind("sukuna_domain"),undefined);
  for(const [kind,count] of [["red",6],["purple",4]]){
    const f=makeLimitlessFlow(kind),g=f.strokes.geometry,p=g.attributes.position;
    assert.equal(g.index.count,count*28*6);assert.equal(f.root.children.length,2);assert.ok(f.strokes.material.depthTest);
    const first=avg(p,0,1),last=avg(p,56,57);
    if(kind==="red"){assert.ok(Math.hypot(first[0],first[1])*4<Math.hypot(last[0],last[1]));assert.ok(first[2]>last[2]);}
    if(kind==="purple"){assert.ok(last[2]>first[2]);assert.ok(Math.hypot(...first.slice(0,2))>Math.hypot(...last.slice(0,2)));}
  }
});
test("persistent Blue uses the received focus level and radius; expanding fusion never moves the field centre",()=>{
  const f=makeLimitlessFlow(fieldKind("blue_persistent"),true);f.root.position.set(10,4,7);
  syncLimitlessField(f,{radius:2.4,level:1,influence_radius:8,remaining:8,duration:9});const low=f.reach;
  syncLimitlessField(f,{radius:2.4,level:3,influence_radius:18,remaining:5,duration:9});advanceLimitless(f,.01);
  assert.ok(f.reach>2*low);assert.deepEqual(f.root.position.toArray(),[10,4,7]);assert.equal(f.elapsed,4.01);
  const shell=makeLimitlessFlow(fieldKind("unlimited_purple"),true);
  syncLimitlessField(shell,{radius:13.5,duration:2,remaining:.5});
  assert.equal(shell.root.scale.x,13.5);assert.equal(shell.kind,'fusion');
});
test("Purple wake is absent before travel, follows curved history and does not extend a ray to a target",()=>{
  const mesh=makePurpleWake(),head=[0,0,0];
  updatePurpleWake(mesh,{pos:head,trail:[],radius:2});assert.equal(mesh.geometry.drawRange.count,0);
  updatePurpleWake(mesh,{pos:head,radius:2,trail:[[-22,0,-2],[-3,0,-2],[0,0,-2],head]});
  const p=mesh.geometry.attributes.position;assert.equal(mesh.geometry.drawRange.count,36);
  const expected=[head,[0,0,-2],[-3,0,-2],[-6.4,0,-2]];
  for(let j=0;j<4;j++){
    const ctr=vertex(p,j*4).map((_,i)=>[0,1,2,3].reduce((a,k)=>a+vertex(p,j*4+k)[i],0)/4);
    assert.ok(ctr.every((v,i)=>Math.abs(v-expected[j][i])<EPS));
  }
  updatePurpleWake(mesh,{pos:[44,2,7],trail:[],radius:2});assert.equal(mesh.geometry.drawRange.count,0);
});

test("Purple uses a depth-tested white energy kernel, narrowing as it fuses",async()=>{
  const {purpleChargeCompression}=await import("../purple_energy_fx.js");
  const flight=makeLimitlessFlow("purple");
  assert.equal(flight.core.name,"purple-open-white-kernel");
  assert.ok(flight.core.getObjectByName("purple-ripping-shear-feathers"));
  assert.equal(flight.core.getObjectByName("bounded-purple-plasma-sphere"),undefined);
  assert.equal(flight.core.material.depthWrite,false);
  assert.ok(flight.core.children.every(m=>m.material.transparent&&!m.material.depthWrite));
  advanceLimitless(flight,.04);
  assert.ok(flight.core.material.uniforms.time.value>0);
  const fusion=makeLimitlessFlow("fusion");
  assert.equal(fusion.core.getObjectByName("bounded-purple-plasma-sphere").geometry.type,"SphereGeometry");
  assert.equal(fusion.core.material.depthTest,true);
  const open=purpleChargeCompression(.64), closed=purpleChargeCompression(.99);
  assert.ok(closed.scale<open.scale/2 && closed.force>open.force);
});

test("Purple accent appears on real contacts once, fades, and can reset between rounds",async()=>{
  const {Scene}=await import("three");
  const {PurpleContactAccent}=await import("../purple_energy_fx.js");
  const a=new PurpleContactAccent(new Scene());
  assert.equal(a.mesh.getObjectByName("bounded-purple-plasma-sphere"),undefined);
  const event={seq:7,kind:"purple_terrain_impact",skill:"hollow_purple",point:[3,1,4]};
  a.sync([{...event,kind:"miss"},{...event,skill:"reversal_red"}]);assert.equal(a.update(.02),0);
  a.sync([event]); assert.ok(a.update(.10)>.5);
  assert.deepEqual(a.mesh.position.toArray(),event.point);
  a.sync([event]); assert.equal(a.update(.54),0);
  assert.equal(a.mesh.visible,false);
  a.reset();a.sync([event]);assert.ok(a.update(.10)>.5);
});

test("Red is an oriented pressure front with a short bounded ion wake",()=>{
  const art=makeLimitlessFlow("red");
  assert.equal(art.core.name,"red-white-pressure-bolt");
  const ball=art.root.getObjectByName("red-solid-energy-sphere");
  assert.equal(ball.geometry.type,"SphereGeometry");
  assert.equal(ball.material.depthWrite,true);
  assert.equal(art.strokes.visible,false);
  advanceLimitless(art,.04);
  assert.ok(art.core.material.uniforms.uTime.value>.01);
  const mesh=makePurpleWake("red");
  updatePurpleWake(mesh,{radius:2,pos:[0,0,0],trail:[[0,0,-40],[0,0,-1]]});
  const p=mesh.geometry.attributes.position;
  const z=[8,9,10,11].reduce((a,k)=>a+p.getZ(k),0)/4;
  assert.ok(Math.abs(z+2.7)<EPS);
});

test("Blue has one real sphere and a bounded compression front without debris or gameplay mutation",()=>{
  for (const field of [false,true]) {
    const f=makeLimitlessFlow("blue",field), mat=f.core.material;
    assert.equal(f.root.children.length,3);assert.equal(f.core.geometry.type,"PlaneGeometry");
    assert.equal(f.sphere.geometry.type,"SphereGeometry");
    assert.equal(f.sphere.material.depthWrite,true);
    assert.equal(f.core.name,"cobalt-gravity-compression");
    assert.equal(mat.depthWrite,false);assert.equal(mat.depthTest,true);
    const pkt=Object.freeze({pos:Object.freeze([12,2,4]),radius:2.4,influence_radius:8,level:1,duration:9,remaining:8});
    f.root.position.fromArray(pkt.pos);syncLimitlessField(f,pkt);advanceLimitless(f,.01);
    assert.equal(f.root.scale.x,pkt.radius);assert.equal(mat.uniforms.uFocus.value,0);
    assert.ok(mat.uniforms.uTime.value>1);
    syncLimitlessField(f,{...pkt,level:3,influence_radius:1700});advanceLimitless(f,.01);
    assert.ok(Math.abs(mat.uniforms.uFocus.value-1)<EPS);assert.equal(mat.uniforms.uReach.value,1.22);
    assert.deepEqual(f.root.position.toArray(),pkt.pos);assert.equal(f.root.children.length,3);
  }
});

test("only the matched Blue uproot shock is recolored, not unrelated gold rings",async()=>{
  const {isBlueUprootRing}=await import("../impact_fx.js");
  const ring={center:[9.55,2.418,12.339],color:"#ffd278",duration:.55};
  const orbs=[{pos:[9.55,2.42,12.34],kind:"blue_persistent",remaining:8.58}];
  assert.equal(isBlueUprootRing(ring,orbs),true);
  assert.equal(isBlueUprootRing({...ring,center:[19,2.418,12.339]},orbs),false);
  assert.equal(isBlueUprootRing(ring,[{...orbs[0],remaining:0}]),false);
});


test("Blue streams taper inward and Red's animated pressure arcs remain behind its sphere",()=>{
  const blue=makeLimitlessFlow("blue",true),red=makeLimitlessFlow("red");
  const b=blue.streams,g=red.core.userData.streams;
  const p=b.geometry.attributes.position,q=g.geometry.attributes.position;
  for(let i=0;i<6;i++){
    const start=i*58,end=start+56;
    assert.ok(Math.hypot(...avg(p,start,start+1))>2*Math.hypot(...avg(p,end,end+1)));
    assert.ok(avg(q,start,start+1)[2]<-.25 && avg(q,end,end+1)[2]<-.25);
  }
  const quadrants=new Set();
  for(let i=6;i<11;i++){
    const [x,y,z]=avg(q,i*58+28,i*58+29);
    assert.ok(z>.25 && z<.75);
    assert.ok(Math.hypot(x,y)>.48);
    quadrants.add((x>0?1:0)+(y>0?2:0));
  }
  assert.equal(quadrants.size,4);
  assert.ok(b.material.depthTest && g.material.depthTest);
  advanceLimitless(blue,.063);advanceLimitless(red,.063);
  assert.ok(b.material.uniforms.time.value>.06 && g.material.uniforms.time.value>.06);
});

test("Purple burst expands to authoritative radius and ignores replayed receipts on reset", async () => {
  const {Scene}=await import("three");
  const {PurpleContactAccent}=await import("../purple_energy_fx.js");
  const art=new PurpleContactAccent(new Scene());
  const receipt={seq:9,kind:"purple_burst",skill:"unlimited_purple",point:[1,2,3],radius:24,speed:32};
  art.reset([receipt]);
  art.sync([receipt]);
  assert.equal(art.update(.1),0);
  art.sync([{...receipt,seq:10}]);
  assert.ok(art.update(.08)>.6);
  const first=art.mesh.scale.x;
  art.update(.22);
  assert.ok(art.mesh.scale.x>first*2.5);
  const expanded=art.mesh.scale.x;
  art.sync([{...receipt,seq:10}]);
  art.update(.2);
  assert.ok(art.mesh.scale.x>=expanded);
  assert.equal(art.update(1),0);
});

test("Purple contact follows simulated terrain time, not browser time or duplicate receipts", async () => {
  const {Scene}=await import("three");
  const {PurpleContactAccent}=await import("../purple_energy_fx.js");
  const fx=new PurpleContactAccent(new Scene());
  const e={seq:11,kind:"purple_burst",skill:"hollow_purple",point:[1,2,3],radius:12,speed:32,at:3};
  fx.sync([e],3.10);
  assert.ok(fx.update(.4)>0);
  assert.ok(Math.abs(fx.age-.10)<1e-9);
  const size=fx.mesh.scale.x;
  fx.sync([e,e],3.10);
  fx.update(.8);
  assert.equal(fx.mesh.scale.x,size);
  // A missed packet jumps directly to the current front; the hot centre
  // clears before the terrain wave has finished.
  fx.sync([],3.37);
  fx.update(.01);
  assert.equal(fx.mesh.material.uniforms.visibility.value,0);
  assert.ok(fx.shell.material.uniforms.gain.value>0);
  fx.sync([e],3.42);
  assert.ok(fx.update(.01)>0);
  assert.equal(fx.shell.material.uniforms.live.value,0);
  fx.sync([e],3.61);
  assert.equal(fx.update(.01),0);
  fx.reset([e]);
  fx.sync([e],3.1);
  assert.equal(fx.update(.03),0);
});

test("Purple shows an immediate contact, but never replays a skipped terrain sweep", async () => {
  const {Scene}=await import("three");
  const {PurpleContactAccent}=await import("../purple_energy_fx.js");
  const fx=new PurpleContactAccent(new Scene());
  const e={seq:20,kind:"purple_burst",skill:"hollow_purple",point:[1,2,3],radius:12,speed:32,at:3};
  fx.sync([e],3);
  assert.ok(fx.update(.01)>0);
  assert.equal(fx.shell.material.uniforms.gain.value,0);
  fx.sync([{...e,seq:21,at:5}],5);
  fx.sync([],5.7); // no renders while the real wave passed
  assert.ok(fx.update(.05)<.12);
  assert.ok(fx.mesh.visible);
  assert.equal(fx.shell.material.uniforms.live.value,0);
  assert.equal(fx.update(.01),0);
  fx.sync([{...e,seq:22,at:5}],5.7); // stale on receipt
  assert.equal(fx.update(.01),0);
});
