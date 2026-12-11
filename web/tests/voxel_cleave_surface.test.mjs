import {registerHooks} from "node:module";
import assert from "node:assert/strict";
import {test} from "node:test";
registerHooks({resolve(name,ctx,next){
  if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Vector3}=await import("three");
const {makeVoxelActor}=await import("../voxel_models/index.js");
const {bindVoxelCleaveSurface}=await import("../voxel_cleave_surface.js");

test("Cleave alters only the target skinned torso material, in its own bind space, without adding geometry",()=>{
  const model=makeVoxelActor("gojo_satoru"), other=makeVoxelActor("gojo_satoru");
  const mesh=model.getObjectByName("Torso_voxel");
  const head=model.getObjectByName("Head_voxel");
  const torso=model.getObjectByName("Torso");
  const material=mesh.material, geometry=mesh.geometry, count=model.children.length;
  assert.equal(head.material,material);
  const overlay=bindVoxelCleaveSurface(model,torso);
  assert.notEqual(mesh.material,material);
  assert.equal(head.material,material);
  assert.equal(mesh.geometry,geometry);
  assert.equal(model.children.length,count);
  assert.notEqual(mesh.material,other.getObjectByName("Torso_voxel").material);
  const shader={uniforms:{},vertexShader:"#include <begin_vertex>",fragmentShader:"#include <opaque_fragment>"};
  mesh.material.onBeforeCompile(shader);
  assert.match(shader.vertexShader,/vCleaveBody=\(position-uCleaveCenter\)/);
  assert.match(shader.fragmentShader,/gl_FragColor\.rgb\+=vec3\(2\.5/);
  assert.match(shader.fragmentShader,/distanceToEdge=length\(p-mix\(a,b,t\)\)/);
  assert.equal(shader.uniforms.uCleaveMark.value.z,0);
  const camera={position:new Vector3(0,4,3)};
  const e={seq:1,direction:[0,0,-1]};
  overlay.paint(e,.43,.028,.89,.78,camera);
  assert.deepEqual(shader.uniforms.uCleaveMark.value.toArray(),[.028,.43,.89,.78]);
  assert.ok(Math.abs(shader.uniforms.uCleaveFace.value.y-1)<1e-10);
  camera.position.x=4;
  overlay.paint(e,.43,.055,.53,.7,camera);
  assert.ok(Math.abs(shader.uniforms.uCleaveFace.value.y-1)<1e-10,"screen movement never moves a given contact cut");
  overlay.clear();
  assert.equal(shader.uniforms.uCleaveMark.value.z,0);
  overlay.paint({seq:1,direction:[-1,0,0]},0,0,1,1,camera);
  assert.ok(shader.uniforms.uCleaveFace.value.x>.85,"a new receipt after reset can reuse the same number");
});

test("a typed floor-path hit paints its actual foot face, never the torso or the camera",()=>{
  const model=makeVoxelActor("gojo_satoru");
  const foot=model.getObjectByName("Foot_L_voxel"), torso=model.getObjectByName("Torso_voxel");
  const torsoMaterial=torso.material, footMaterial=foot.material;
  const overlay=bindVoxelCleaveSurface(model,model.getObjectByName("Foot_L"),"Foot_L");
  const shader={uniforms:{},vertexShader:"#include <begin_vertex>",fragmentShader:"#include <opaque_fragment>"};
  foot.material.onBeforeCompile(shader);
  assert.equal(torso.material,torsoMaterial);
  assert.notEqual(foot.material,footMaterial);
  assert.ok(overlay.paint({seq:2,bodyUV:[.4,.0,.65],bodyNormal:[0,-1,0]},.1,.2,.8,.9,null));
  assert.equal(shader.uniforms.uCleaveTyped.value,1);
  assert.deepEqual(shader.uniforms.uCleaveNormal.value.toArray(),[0,-1,0]);
  assert.deepEqual(shader.uniforms.uCleaveAnchor.value.toArray().map(v=>Math.round(v*100)),[-20,-100,30]);
  assert.match(shader.fragmentShader,/vec3\(\.40,\.040,\.049\)/);
});

test("Dismantle uses one longer straight blood mark, while the accepted ordinary Cleave scale stays unchanged",()=>{
  const model=makeVoxelActor("gojo_satoru");
  const torso=model.getObjectByName("Torso");
  const overlay=bindVoxelCleaveSurface(model,torso);
  const shader={uniforms:{},vertexShader:"#include <begin_vertex>",fragmentShader:"#include <opaque_fragment>"};
  model.getObjectByName("Torso_voxel").material.onBeforeCompile(shader);
  const body={bodyUV:[.5,.5,1],bodyNormal:[0,0,1]};
  overlay.paint({...body,seq:1,skill:"cleave",kind:"actor_hit"},0,.1,.9,.7,null);
  assert.equal(shader.uniforms.uSlashTraceScale.value,1.05);
  overlay.paint({...body,seq:2,skill:"dismantle",kind:"actor_hit"},0,.1,.9,.7,null);
  assert.equal(shader.uniforms.uSlashTraceStyle.value,1);
  assert.equal(shader.uniforms.uSlashTraceScale.value,1.22);
  const style=shader.fragmentShader.split("if(uSlashTraceStyle>.5){")[1].split("} else {")[0];
  assert.equal((style.match(/cleaveStroke\(/g)||[]).length,1);
});
