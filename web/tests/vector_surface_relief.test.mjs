import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({ resolve(name, context, next) {
  if (name === "three") return {
    url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href,
    shortCircuit: true,
  };
  return next(name, context);
}});
const THREE = await import("three");
const { SurfaceCutFx } = await import("../surface_cut_fx.js");
const { VectorSurfaceRelief } = await import("../vector_surface_relief.js");
function layer(count=300) {
  return {
    group:new THREE.Group(), geometry:{instanceCount:count},
    posArray:new Float32Array(count*3), posAttr:{version:0}, colorAttr:{version:0},
    colorArray:new Uint8Array(count*4).fill(170),
    outerFloorArray:new Uint8Array(count), surveyCovered:new Uint8Array(count),
    fillMaterial:{uniforms:{uMaxScale:{value:6},uFlattenGround:{value:1}}},
  };
}

test("one relief draw, bounded deduplicated live slots, follows VEC1 offsets and clears",()=>{
  const world=layer();
  const fx=new VectorSurfaceRelief(world);
  const ids=Array.from({length:260},(_,i)=>i);
  const dent=["dent",[2,0,0],5,true,.8,0,ids];
  const groove=["groove",[2,0,0],5,true,.8,1.2,ids];
  fx.sync([dent,groove]);
  assert.equal(world.group.children.length,1);
  assert.equal(fx.mesh.geometry.instanceCount,192);
  assert.equal(fx.attrs[3].getX(0),0);
  assert.ok(Math.abs(fx.attrs[1].getY(0)-4*.28)<1e-5);
  const version=fx.attrs[0].version;
  fx.sync([dent,groove]);
  assert.equal(fx.attrs[0].version,version);
  world.surveyCovered[0]=1;
  world.colorArray[7]=0;
  world.posArray[7]=-1.2;
  world.posAttr.version++;
  fx.sync([groove]);
  assert.equal(fx.attrs[3].getX(0),1);
  assert.ok(Math.abs(fx.attrs[0].getY(0)+1.2)<1e-5);
  assert.equal(fx.attrs[1].getY(0),4);
  fx.clear();
  assert.equal(fx.mesh.visible,false);
});

test("scoring wraps across the real convex corner, sparks only once, and vanishes on removal",()=>{
  const wall=layer();
  wall.surveyCovered[1]=1;
  const geo=new THREE.BufferGeometry();
  const p=[];
  for (const x of [-1,0]) {
    const z=1-Math.abs(x), Z=1-Math.abs(x+1);
    p.push(x,-1,z,x+1,-1,Z,x+1,1,Z,x,-1,z,x+1,1,Z,x,1,z);
  }
  geo.setAttribute("position",new THREE.Float32BufferAttribute(p,3));
  const survey={index:{owner:[-1,0]},buildings:[new THREE.Mesh(geo)]};
  const fx=new SurfaceCutFx(null,wall,survey);
  const cut={id:1,normal:[0,0,1],profile:"blade",polygons:{1:[
    [-.75,-.2,0],[.75,-.2,0],[.75,.2,0],[-.75,.2,0],
  ]}};
  fx.sync([cut],200);
  const pos=fx.mesh.geometry.attributes.position;
  let corner=false;
  for (let i=0;i<pos.count;i++) {
    assert.ok(Math.abs(pos.getZ(i)+Math.abs(pos.getX(i))-1.012)<.001);
    if (Math.abs(pos.getX(i))<.001) corner=true;
  }
  assert.ok(corner);
  assert.ok(fx.sparks.visible);
  fx.update(600);
  fx.sync([cut],700);
  assert.equal(fx.sparks.visible,false);
  fx.sync([{...cut,id:2}],800);
  assert.ok(fx.sparks.visible);
  assert.equal(fx.marks.size,1);
  assert.equal(wall.group.children.length,2);
  wall.colorArray[7]=0;
  fx.sync([{...cut,id:2}],810);
  assert.equal(fx.mesh.visible,false);
  assert.equal(fx.sparks.visible,false);
});


test("a scale-only voxel removal retires a crater patch without waiting for displacement",()=>{
  const world=layer();
  const fx=new VectorSurfaceRelief(world);
  const cuts=[["spall",[0,0,0],6,true,1,0,[0,1]]];
  fx.sync(cuts);
  assert.equal(fx.mesh.geometry.instanceCount,2);
  world.colorArray[3]=0;
  world.colorAttr.version++;
  fx.sync(cuts);
  assert.equal(fx.mesh.geometry.instanceCount,1);
  world.colorArray[7]=0;
  world.colorAttr.version++;
  fx.sync(cuts);
  assert.equal(fx.mesh.visible,false);
});
