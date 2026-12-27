import * as THREE from 'three';
import {resolve} from 'node:path';
const load = file => import(resolve(file));
const {createSharedResourceRegistry} = await load('research/preview/vw582_shared_ownership/shared_ownership.mjs');
const {createCapacityLifecycleManager} = await load('web/tw-buildings/research/vw-565/capacity_lifecycle.mjs');
const {createConfigPublisher} = await load('research/preview/vw606_config_publication/config_publisher.mjs');
const {captureRendererInfo} = await load('research/preview/vw585_renderer_info/renderer_info.mjs');
const {planDistrict} = await load('web/tw-buildings/city/district.mjs');
const {generateBuilding} = await load('web/tw-buildings/city/grammar.mjs');
const {bakeSector} = await load('web/tw-buildings/city/bake.mjs');
for (const [k,r] of Object.entries({material:new THREE.MeshBasicMaterial(),texture:new THREE.DataTexture(),geometry:new THREE.BufferGeometry()})) {
  const a=createSharedResourceRegistry(), b=createSharedResourceRegistry();
  let n=0;
  r.addEventListener('dispose',()=>++n);
  for (const reg of [a,b]) { reg.register('x',r,k); reg.acquire('owner','x'); }
  a.release('owner','x');
  const early=n;
  b.release('owner','x');
  console.log(k,{early,final:n});
}
for (const seed of [11,17,23]) {
  const mgr=createCapacityLifecycleManager({buildFn:({i})=>{
    const b=generateBuilding(planDistrict(seed,2).lots[i],seed);
    return bakeSector(b.parts,{keyColors:b.paletteColors,owner:b.id});
  }});
  let n=0;
  const {id}=mgr.swap({i:0});
  mgr.getActive().sector.geometry.addEventListener('dispose',()=>++n);
  mgr.acquireReader(id);
  mgr.swap({i:1});
  const early=n;
  mgr.releaseReader(id);
  console.log(seed,{early,final:n});
  mgr.dispose?.();
}
const pub=createConfigPublisher({scene:new THREE.Scene()});
pub.publish({count:1,shadowSize:128});
console.log('shadow',pub.publish({shadowSize:256}).deduplicated,pub.getCity().info().shadowSize);
pub.dispose();
for (const generation of [NaN,-1,'fake',1]) for (const lost of [false,true]) {
  const r=captureRendererInfo({info:{memory:{geometries:3,textures:4}},getContext:()=>({isContextLost:()=>lost})},{contextId:'a',generation});
  console.log('generation',generation,'lost',lost,r.status,r.code);
}
