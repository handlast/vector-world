// Node >=22.15. Resolve 'three' to the same bundled source as the HTML import map.
// CPU-side Three scene and renderer upload/cull checks; not a GPU or nav test.
import test from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const web=new URL('../web/',import.meta.url);
registerHooks({resolve(s,c,next){return s==='three'?{url:new URL('vendor/three/build/three.module.min.js',web).href,shortCircuit:true}:next(s,c)}});
const THREE=await import('three');
const {VectorArenaRenderer}=await import(new URL('vector_renderer.js',web));
const base=new URL('tw-buildings/',web), manifest=JSON.parse(await readFile(new URL('manifest.json',base)));
test('5 distinct authored examples, real VEC1 consumer, no fabricated collision/marker evidence',async()=>{
  const scene=new THREE.Scene(), world=new VectorArenaRenderer(scene), cam=new THREE.PerspectiveCamera(55,1,.01,800);
  assert.deepEqual(manifest.map(x=>x.voxels),[360,471,427,410,174]);
  assert.equal(new Set(manifest.map(x=>x.id)).size,5);
  for (const item of manifest) {
    const data=await readFile(new URL(item.id+'.vec1',base));
    assert.equal(createHash('sha256').update(data).digest('hex'),item.sha256);
    const bytes=data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);
    assert.deepEqual([...new Uint32Array(bytes,0,6)],[0x31434556,21,item.voxels,item.voxels,0,0]);
    assert.equal(world.applyBinaryFrame(bytes,'tw-building-preview'),true);
    assert.equal(world.stats.envTotal,item.voxels);
    assert.equal(world.stats.actorPoints,0); assert.equal(world.stats.outerGroundPoints,0);
    const c=new THREE.Vector3(...item.bounds.min).add(new THREE.Vector3(...item.bounds.max)).multiplyScalar(.5);
    cam.position.copy(c).add(new THREE.Vector3(46,36,53)); cam.lookAt(c); world.prepareView(cam);
    assert.equal(world.envLayer.fillMesh.geometry.instanceCount,item.voxels);
    const p=world.envLayer.posArray, bounds=new THREE.Box3(), pt=new THREE.Vector3(),seen=new Set();
    for(let i=0;i<item.voxels;i++){pt.fromArray(p,i*3);bounds.expandByPoint(pt);seen.add(pt.toArray().join(','));}
    assert.deepEqual(bounds.min.toArray(),item.bounds.min); assert.deepEqual(bounds.max.toArray(),item.bounds.max);
    assert.equal(seen.size,item.voxels);
    assert.equal(world.applyBinaryFrame(bytes.slice(0,-1),'tw-building-preview'),false);
  }
});
