import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { readFileSync } from "node:fs";
import { test } from "node:test";
registerHooks({resolve(name,context,next) {
  if(name==="three") return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  return next(name,context);
}});
const THREE=await import("three");
const {attachFacadeCornerNormals}=await import("../previews/shibuya-scramble/facades/facade_corner_normals.js");
const {facadeProfileFor}=await import("../previews/shibuya-scramble/facades/facade_profiles.js");
const layout=JSON.parse(readFileSync(new URL("../previews/shibuya-scramble/scramble_source_layout.json",import.meta.url)));

function geometry([outer,...holes],h) {
  const coords=ring=>ring.map(([x,z])=>new THREE.Vector2(x,-z));
  const shape=new THREE.Shape(coords(outer));
  shape.holes=holes.map(ring=>new THREE.Path(coords(ring)));
  const g=new THREE.ExtrudeGeometry(shape,{depth:h,bevelEnabled:false});
  g.rotateX(-Math.PI/2);
  return g;
}

test("corner shading leaves every exact vertex and original hard normal unchanged",()=>{
  for(const asset of layout.buildings.filter(({source_key})=>facadeProfileFor(source_key))){
    const g=geometry(asset.rings,asset.height);
    const p=g.getAttribute("position"),n=g.getAttribute("normal");
    const oldP=p.array.slice(), oldN=n.array.slice();
    attachFacadeCornerNormals(g,asset.rings);
    assert.deepEqual(p.array,oldP);
    assert.deepEqual(n.array,oldN);
    const range=g.getAttribute("facadeEdgeRange");
    let walls=0;
    for(let i=0;i<p.count;i++){
      if(Math.abs(n.getY(i))>.5) assert.equal(range.getY(i),0);
      else {
        walls++;
        assert.ok(range.getY(i)>0);
        assert.ok(range.getX(i)>-.001 && range.getX(i)<range.getY(i)+.001);
      }
    }
    assert.ok(walls>0);
  }
});

test("two walls share a bisector exactly at a rectangular corner",()=>{
  const rings=[[[0,0],[8,0],[8,4],[0,4]]],g=geometry(rings,10);
  attachFacadeCornerNormals(g,rings);
  const p=g.getAttribute("position"), r=g.getAttribute("facadeEdgeRange"),t=g.getAttribute("facadeCornerTurns");
  const bs=[];
  for(let i=0;i<p.count;i++){
    if(p.getX(i)===0 && p.getZ(i)===0 && r.getY(i)>0){
      bs.push(r.getX(i)<.001?[t.getX(i),t.getY(i)]:[t.getZ(i),t.getW(i)]);
    }
  }
  assert.ok(bs.length>=2);
  for(const v of bs) assert.deepEqual(v,bs[0]);
  assert.ok(Math.abs(bs[0][0])>.7 && Math.abs(bs[0][1])>.7);
});
