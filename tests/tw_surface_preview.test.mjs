import test from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
const web=new URL('../web/',import.meta.url);
registerHooks({resolve(s,c,next){return s==='three'?{url:new URL('vendor/three/build/three.module.min.js',web).href,shortCircuit:true}:next(s,c)}});
const THREE=await import('three'), {VectorArenaRenderer}=await import(new URL('vector_renderer.js',web));
const {surfaceData,installSurface}=await import(new URL('tw-buildings/surface-preview.js',web));
const dir=new URL('tw-buildings/',web), read=p=>readFile(new URL(p,dir));
const items=JSON.parse(await read('manifest.json')),table=JSON.parse(await read('surface-roles.json'));
const axes=[[-1,0,0],[1,0,0],[0,-1,0],[0,1,0],[0,0,-1],[0,0,1]];
for(const item of items) test(item.id+' / per-face seams, authoritative openings and compacted A/B/A',async()=>{
 const world=new VectorArenaRenderer(new THREE.Scene()), layer=world.envLayer, cam=new THREE.PerspectiveCamera(45,1,.02,800);
 const data=await read(item.id+'.vec1'), sha=createHash('sha256').update(data).digest('hex');
 assert(world.applyBinaryFrame(data.buffer.slice(data.byteOffset,data.byteOffset+data.length),'tw-building-preview'));
 const originals=[layer.posArray,layer.colorArray,layer.materialArray].map(x=>Buffer.from(x.buffer).toString('base64'));
 const originalMat=layer.fillMesh.material, n=item.voxels;
 const a=surfaceData(layer,item,table,sha);
 assert.throws(()=>surfaceData(layer,item,table,'x')); assert.throws(()=>surfaceData(layer,item,{...table,roles:[]},sha));
 const s=installSurface(layer,item,a), keys=new Map(); let healed=0, preserved=0;
 for(let i=0;i<n;i++) keys.set(layer.posArray.slice(3*i,3*i+3).join(','),i);
 for(const [key,i] of keys){const p=key.split(',').map(Number);
  axes.forEach((d,k)=>{const neighbor=keys.get(d.map((x,l)=>x+p[l]).join(','));
  const stitched=Boolean(a[2*i+1]&(1<<k));assert.equal(stitched,neighbor!==undefined);
  if(stitched){assert(a[2*neighbor+1]&(1<<(k^1)));healed++}else preserved++;});}
 assert(healed>0&&preserved>0);
 const states=[];
 for(const [pos,target] of [[[22,17,23],[0,3,0]],[[0,2,5],[0,2,0]],[[0,2,5],[20,3,5]]]){
  cam.position.fromArray(pos);cam.lookAt(...target);world.prepareView(cam);
  s.set(true);s.afterPrepare();const g=layer.fillMesh.geometry;
  const actual=g.getAttribute('twFinishMask'), p=g.getAttribute('instancePos').array;
  for(let j=0;j<g.instanceCount;j++){const i=keys.get(p.slice(j*3,j*3+3).join(','));assert.notEqual(i,undefined);
    assert.equal(actual.array[2*j],a[i*2]);assert.equal(actual.array[2*j+1],a[i*2+1]);}
  assert.equal(layer.outlineMesh.visible,false);states.push(g.instanceCount);
  s.set(false);assert.equal(layer.fillMesh.material,originalMat);assert.equal(layer.outlineMesh.visible,true);
 }
 assert(states[1]>0&&states[1]<n);
 s.dispose();
 assert.deepEqual([layer.posArray,layer.colorArray,layer.materialArray].map(x=>Buffer.from(x.buffer).toString('base64')),originals);
});
