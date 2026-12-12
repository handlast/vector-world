import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({resolve(name,context,next){
  if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  if(name.startsWith("three/addons/"))return {url:new URL("../vendor/three/examples/jsm/"+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,context);
}});
const {Raycaster,Vector3,Box3}=await import("three");
const {makeShrine}=await import("../shrine_model.js");
const {body}=makeShrine().userData;
body.updateMatrixWorld(true);

test("each cardinal view sees a recessed throat between prominent upper and lower teeth",()=>{
  for(const [x,z] of [[0,1],[1,0],[0,-1],[-1,0]]){
    const pick=(y,offset=0)=>{
      const ray=new Raycaster(new Vector3(x*15+offset*z,y,z*15-offset*x),new Vector3(-x,0,-z));
      const hit=ray.intersectObjects(body.children,false)[0];
      assert.ok(hit,"hole through the mouth at "+[x,z,y,offset]);
      return hit;
    };
    const upper=pick(4.66,.035),lower=pick(1.4,.035),tongue=pick(1.76);
    assert.equal(upper.object.name,"shrine-carved-bone");
    assert.equal(lower.object.name,"shrine-carved-bone");
    assert.equal(tongue.object.name,"shrine-four-maws");
    for(const h of [2.26,3.06,4.01])for(const dx of [-.75,0,.75]){
      const throat=pick(h,dx);
      assert.equal(throat.object.name,"shrine-recesses");
      assert.ok(throat.distance>Math.max(upper.distance,lower.distance)+.5);
    }
  }
});

test("all architectural detail remains in nine static opaque batches on the support plane",()=>{
  assert.equal(body.children.length,9);
  let triangles=0;
  for(const mesh of body.children){
    assert.ok(mesh.isMesh&&!mesh.material.transparent&&mesh.material.depthWrite);
    const pos=mesh.geometry.attributes.position;
    assert.ok(pos.array.every(Number.isFinite));
    triangles+=pos.count/3;
  }
  assert.ok(triangles<21000);
  const bounds=new Box3().setFromObject(body);
  assert.ok(Math.abs(bounds.min.y)<.001,bounds.min.y);
  assert.ok(bounds.max.x<=7&&bounds.max.z<=6&&bounds.max.y<11.5);
});
