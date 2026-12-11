import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three") return {
      url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href,
      shortCircuit: true,
    };
    return next(specifier, context);
  },
});
const { Scene, Mesh, MeshBasicMaterial, Raycaster, Vector3, DoubleSide } = await import("three");
const { cutVertices, buildGouge, buildOpenedCell, SurfaceCutFx } = await import("../surface_cut_fx.js");
const tris = { 4: [[0, 0, .016], [3, 1, .016], [0, .25, .016]],
               5: [[3, 1, .016], [6, 2, .016], [3, 1.3, .016]] };


test("cavity reaches behind the wall, with bevels and lit exposed surface", () => {
  const geom=buildGouge(tris[4], [0,0,1]);
  geom.computeBoundingBox();
  assert.ok(geom.boundingBox.max.z > 0);
  assert.ok(geom.boundingBox.min.z < -.26);
  assert.equal(geom.attributes.position.count, 21);
  assert.equal(geom.attributes.color.count, geom.attributes.position.count);
});

test("ray through the carved mouth hits the recess, while adjacent wall still stops at its original face", () => {
  const normal=[0,0,1], p=[[-.7,-.30,1.016],[.65,-.2,1.016],[.62,.22,1.016],[-.68,.3,1.016]];
  const wall=buildOpenedCell([0,0,0],[1,1,1],[{cut:{normal},polygon:p}]);
  const cavity=buildGouge(p,normal);
  const meshes=[wall,cavity].map(geom=>new Mesh(geom,new MeshBasicMaterial({side:DoubleSide})));
  const z=(x,y)=>new Raycaster(new Vector3(x,y,4),new Vector3(0,0,-1))
      .intersectObjects(meshes)[0]?.point.z;
  assert.ok(Math.abs(z(0,0)-.731)<.001);
  assert.ok(Math.abs(z(.89,0)-1)<.001);
});

test("opened mesh replaces only marked cells and clears on backing cell loss", () => {
  const scene=new Scene();
  const layer={
    geometry:{instanceCount:8}, colorArray:new Uint8Array(8*4).fill(210),posArray:new Float32Array(8*3),
    wallCutSlots:new Uint8Array(16),wallCutAttr:{},maxScale:9,fillMaterial:{uniforms:{}},
  };
  const fx = new SurfaceCutFx(scene,layer);
  assert.equal(cutVertices({...tris, bad: [[0, 0, 0], null, [1, 1, 1]]}).length, 18);
  const cut = {id: 1, normal: [0, 0, 1], polygons: tris};
  fx.sync([cut], 0);
  assert.equal(scene.children.length, 4);
  assert.equal(layer.wallCutSlots[4*2], 1);
  assert.equal(layer.wallCutSlots[5*2], 1);
  assert.equal(layer.wallCutSlots[3*2], 0);
  const original = scene.children[0];
  fx.sync([cut],100);
  assert.equal(scene.children[0], original);
  fx.update(10000);
  assert.equal(original.material.color.r, 1);
  layer.colorArray[5*4+3]=0;
  fx.sync([cut]);
  assert.equal(scene.children.length,2);
  assert.equal(layer.wallCutSlots[5*2],0);
  fx.sync([]);
  assert.equal(scene.children.length,0);
  assert.equal(layer.wallCutSlots[4*2],0);
});
