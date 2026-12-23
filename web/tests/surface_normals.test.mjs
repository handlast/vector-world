import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({ resolve(name, context, next) {
  if (name === "three") return {
    url:new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit:true,
  };
  return next(name, context);
}});
const THREE = await import("three");
const { createSurfaceNormals, loadSurfaceNormals, normalLayer } = await import("../surface_normals.js");
const { VectorArenaRenderer } = await import("../vector_renderer.js");
const { roadSurfaceReliefMaterial } = await import("../previews/shibuya-scramble/surfaces/road_surface_relief_material.js");

const {readFile} = await import("node:fs/promises");
const {createHash} = await import("node:crypto");
const {bakeSurfaceNormals} = await import("../../tools/bake_surface_normals.mjs");
const baked = new Uint8Array(await readFile(new URL("../assets/ward-surfaces-v1.rg8",import.meta.url)));

test("five independent linear mipmapped layers, repeatable and neutral on average", () => {
  const { texture } = createSurfaceNormals(baked);
  const { data, width, height, depth } = texture.image;
  assert.deepEqual([width,height,depth], [128,128,5]);
  assert.deepEqual(data, bakeSurfaceNormals());
  assert.equal(createHash("sha256").update(data).digest("hex"),
    "601260c23cff532754c66de0279656cf28f78e34e2a315bb65f34a7ff357599e");
  assert.equal(texture.format, THREE.RGFormat);
  assert.equal(texture.colorSpace, THREE.NoColorSpace);
  assert.equal(texture.generateMipmaps, true);
  assert.equal(texture.wrapS, THREE.RepeatWrapping);
  assert.equal(texture.wrapT, THREE.RepeatWrapping);
  for (let i=0; i<depth; i++) {
    const samples = data.subarray(i*width*height*2, (i+1)*width*height*2);
    for (const axis of [0,1]) {
      const values = samples.filter((_,j) => j%2 === axis);
      const mean = values.reduce((a,b) => a+b, 0) / values.length;
      assert.ok(Math.abs(mean-128)<.25 && Math.max(...values)>130 && Math.min(...values)<126);
    }
  }
});

test("registry aliases share layers without treating similar finishes as materials", () => {
  const groups = [[0,2,7,76,91],[48,51],[24,27,88,93,102],[15,32,33,104,109],[8,11,90,106]];
  assert.equal(new Set(groups.map(row=>normalLayer(row[0]))).size, 5);
  for (const row of groups) for (const slot of row) {
    assert.ok(normalLayer(slot)>=0 && normalLayer(slot)<5);
    assert.equal(normalLayer(slot), normalLayer(row[0]));
  }
  for (const slot of [13,14,16,34,40,52,59,64,82,100,112,114,119,127,128,255]) assert.equal(normalLayer(slot),-1);
});

test("ward normals share a texture, leave raw VEC1 and unrelated layers alone", () => {
  const maps = createSurfaceNormals(baked);
  const off = new VectorArenaRenderer(new THREE.Scene());
  const on = new VectorArenaRenderer(new THREE.Scene(), maps);
  const ids = [0, 91+128, 8+1024, 24+4096, 32, 48, 114, 0xffff];
  const frame = new ArrayBuffer(24+ids.length*18);
  new Uint32Array(frame,0,6).set([0x31434556,53,ids.length,ids.length,0,0]);
  new Uint16Array(frame,24+ids.length*16).set(ids);
  for (const arena of [off,on]) {
    assert.ok(arena.applyBinaryFrame(frame, "shibuya_ward_2025"));
    assert.deepEqual([...arena.envLayer.materialArray.slice(0,ids.length)], ids);
    assert.equal(arena.stats.envTotal, ids.length);
    for (const layer of [arena.actorLayer,arena.cityLayer])
      assert.equal(layer.fillMaterial.uniforms.uSurfaceNormals, undefined);
  }
  assert.equal(off.envLayer.fillMaterial.uniforms.uSurfaceNormals, undefined);
  assert.equal(on.envLayer.fillMaterial.uniforms.uSurfaceNormals.value, maps.texture);
  assert.equal(on.envLayer.fillMaterial.vertexShader,off.envLayer.fillMaterial.vertexShader);
  const make = option => roadSurfaceReliefMaterial(new Uint8Array(4096),"asphalt",0,{value:1},option);
  const shader = {uniforms:{},vertexShader:"",fragmentShader:"#include <common>\n#include <normal_fragment_maps>"};
  const road = make(maps);
  road.onBeforeCompile(shader);
  assert.equal(shader.uniforms.uSurfaceNormals.value, maps.texture);
  assert.notEqual(road.customProgramCacheKey(),make().customProgramCacheKey());
});

test("immutable asset loads linearly; HTTP errors and truncated assets fail closed", async () => {
  const maps = await loadSurfaceNormals(async (url, init) => {
    assert.equal(url.pathname.split("/").at(-1),"ward-surfaces-v1.rg8");
    assert.equal(init.integrity,"sha256-"+createHash("sha256").update(baked).digest("base64"));
    return new Response(baked);
  });
  assert.deepEqual(maps.texture.image.data,baked);
  await assert.rejects(loadSurfaceNormals(async()=>new Response(null,{status:404})),/HTTP 404/);
  await assert.rejects(loadSurfaceNormals(async()=>new Response(baked.slice(2))),/length/);
});

test("pending, failed and successful opt-ins never install an empty GPU sampler", async () => {
  for (const ok of [false,true]) {
    let settle;
    const pending = new Promise(r => {settle=r;});
    const arena = new VectorArenaRenderer(new THREE.Scene(),pending);
    const road = roadSurfaceReliefMaterial(new Uint8Array(4096),"asphalt",0,{value:1},pending);
    const fill=arena.envLayer.fillMaterial;
    function inspect() {
      const shader={uniforms:{},vertexShader:"",fragmentShader:"#include <common>\n#include <normal_fragment_maps>"};
      road.onBeforeCompile(shader);
      return [fill.defines.SURFACE_NORMALS,road.defines.SURFACE_NORMALS,
              fill.uniforms.uSurfaceNormals?.value,shader.uniforms.uSurfaceNormals?.value];
    }
    const base=[undefined,undefined,undefined,undefined];
    assert.deepEqual(inspect(),base);
    const maps=ok?createSurfaceNormals(baked):null;
    settle(maps); await pending;
    assert.deepEqual(inspect(),ok?[1,1,maps.texture,maps.texture]:base);
  }
});
