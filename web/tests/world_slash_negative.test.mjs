import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({resolve(s,c,next){
  if(s==="three") return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  if(s.startsWith("three/addons/")) return {url:new URL("../vendor/three/examples/jsm/"+s.slice(13),import.meta.url).href,shortCircuit:true};
  return next(s,c);
}});
const {WorldSlashNegative,isWorldSlashShot,WorldSlashOutputPass,preserveCutMask}=await import("../world_slash_negative.js");
const {WorldSlashFx}=await import("../world_slash_fx.js");
const THREE=await import("three");
const shot={
  id:"p1",skill:"world_cutting_slash",pos:[5,8,1],velocity:[1,0,0],radius:2.6,
  world_slash_lock:[[1,8,1],[11,8,1]]
};
test("only authoritative World Slash projectiles invert along the released path",()=>{
  const fx=new WorldSlashNegative(()=>false);
  for(const wrong of [null,{}, {...shot,skill:"cleave"},{...shot,skill:"dismantle"},{...shot,world_slash_lock:null},
    {...shot,pos:[NaN,1,2]},{...shot,velocity:[0,0,0]}]){
    assert.equal(isWorldSlashShot(wrong),false);
    fx.sync(wrong);assert.equal(fx.mesh.visible,false);
  }
  fx.sync(shot);assert.equal(fx.mesh.visible,true);assert.deepEqual(fx.mesh.position.toArray(),shot.pos);
  assert.deepEqual(fx.mesh.scale.toArray(),[2.6,2.6,2.6]);
  assert.ok(new THREE.Vector3(0,0,1).applyQuaternion(fx.mesh.quaternion).distanceTo(new THREE.Vector3(1,0,0))<1e-6);
  fx.update(.25);const halfway=fx.mesh.material.uniforms.strength.value;
  assert.ok(halfway>0 && halfway<.93);
  fx.sync({...shot,pos:[7,8,1]});assert.equal(fx.mesh.material.uniforms.strength.value,halfway);
  fx.update(.2);assert.equal(fx.mesh.visible,false);
  fx.sync(shot);assert.equal(fx.mesh.visible,false);
  fx.sync({...shot,id:"p2"});assert.equal(fx.mesh.visible,true);
  fx.sync(null);fx.sync(null);fx.update(.05);
  assert.equal(fx.mesh.visible,true);assert.deepEqual(fx.mesh.position.toArray(),shot.pos);
  fx.update(.08);assert.equal(fx.mesh.visible,false);
});
test("negative uses one local, depth-tested draw with bounded geometry and reduced-motion contrast",()=>{
  const fx=new WorldSlashNegative(()=>true),mat=fx.mesh.material;
  assert.equal(mat.depthTest,true);assert.equal(mat.depthWrite,false);assert.equal(mat.forceSinglePass,true);
  assert.equal(mat.blendSrc,THREE.ZeroFactor);assert.equal(mat.blendDst,THREE.OneFactor);
  assert.equal(mat.blendSrcAlpha,THREE.OneFactor);assert.equal(mat.blendDstAlpha,THREE.ZeroFactor);
  fx.sync(shot);assert.ok(mat.uniforms.strength.value<=.33);fx.update(.19);assert.equal(fx.mesh.visible,false);
  const geometry=fx.mesh.geometry;geometry.computeBoundingBox();
  assert.equal(geometry.boundingBox.max.x-geometry.boundingBox.min.x,2);
  assert.ok(geometry.boundingBox.max.y-geometry.boundingBox.min.y<.82);
  assert.match(mat.fragmentShader,/areaGate/);
});
test("tell, Blue step and miss never create an inversion or a target hit marker",()=>{
  globalThis.document={querySelector:()=>({dataset:{}})};
  try {
    const fx=new WorldSlashFx(new THREE.Scene());
    const actors=[{id:'g',preset:'gojo_satoru',pos:[12,3,1]}];
    const packet=(s={})=>fx.sync({actors,projectiles:[],world_slash_events:[],...s});
    packet({world_slash_windup:{target:"g",origin:[1,8,1],aim:[11,8,1]}});
    assert.equal(fx.flight.visible,false);assert.equal(fx.guide.visible,true);
    packet({projectiles:[shot],world_slash_events:[{seq:1,kind:"blue_step",start:[11,1,1],end:[13,1,1]}]});
    assert.deepEqual(fx.flight.position.toArray(),shot.pos);assert.equal(fx.burst.visible,false);
    packet({world_slash_events:[{seq:2,kind:"miss"}]});fx.update(.13);assert.equal(fx.flight.visible,false);assert.equal(fx.burst.visible,false);
    packet({world_slash_events:[{seq:3,kind:"hit",damage:0,target:"g",point:[9,2,1]}]});
    assert.equal(fx.burst.visible,false);
    packet({world_slash_events:[{seq:4,kind:"hit",damage:4,target:"g",point:[9,2,1]}]});
    assert.deepEqual(fx.burst.position.toArray(),[9,2,1]);assert.equal(fx.burst.visible,true);
    fx.reset();assert.equal(fx.burst.visible,false);assert.equal(fx.flight.visible,false);
  } finally {delete globalThis.document;}
});

test("final output inverts display luminance in neutral grayscale, not complementary RGB, preserving downstream output alpha and bloom RGB",()=>{
  const pass=new WorldSlashOutputPass(),glsl=pass.material.fragmentShader;
  assert.ok(glsl.indexOf("cutCoverage")>glsl.indexOf("sRGBTransferOETF( gl_FragColor )"));
  assert.match(glsl,/sceneLuma=dot\(clamp\(gl_FragColor.rgb,0.,1.\),vec3\(.2126,.7152,.0722\)/);
  assert.match(glsl,/negativeLuma=mix\(sceneLuma,1.-sceneLuma,cutCoverage\)/);
  assert.match(glsl,/vec3\(negativeLuma\),smoothstep\(0.,.30,cutCoverage\)/);
  assert.doesNotMatch(glsl,/vec3\(1.\)-gl_FragColor.rgb/);
  const bloom=preserveCutMask({blendMaterial:{}});
  assert.equal(bloom.blendMaterial.blendSrc,THREE.SrcAlphaFactor);
  assert.equal(bloom.blendMaterial.blendSrcAlpha,THREE.ZeroFactor);
  assert.equal(bloom.blendMaterial.blendDstAlpha,THREE.OneFactor);
});
