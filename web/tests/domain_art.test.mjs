import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
registerHooks({resolve(name,context,next){
  if(name==='three')return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  if(name.startsWith('three/addons/'))return {url:new URL('../vendor/three/examples/jsm/'+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,context);
}});
const {Scene,PerspectiveCamera,BackSide}=await import('three');
const {DomainClashVfx}=await import('../domain_clash_vfx.js');
const {createAnimeSkyDome}=await import('../anime_shaders.js');
const packet=(id,owner='boss',changes={})=>({id,owner,remaining:10,center:[2,1,3],radius:26,clashing:false,...changes});
const fixture=()=>{
  const v=new DomainClashVfx(new Scene),c=new PerspectiveCamera(),s=createAnimeSkyDome().material;c.position.set(2,3,16);
  return [v,c,s,(n=100)=>{for(let i=0;i<n;i++)v.update(.04,c,s);}];
};
test('Shrine is one open building, seven batches, with no dome, moon, expanding floor or slash overlay',()=>{
 const [v,c,s,run]=fixture();
 v.sync([packet('malevolent_shrine')]);v.update(.04,c,s);
 assert.ok(s.uniforms.uShrineWeight.value<.05);run();
 assert.ok(s.uniforms.uShrineWeight.value>.99); assert.equal(s.uniforms.uVoidWeight.value,0);
 const dom=[...v.domains.values()][0];assert.equal(dom.children.length,1);assert.equal(dom.children[0].children.length,7);
 c.position.set(200,3,16);run();assert.ok(s.uniforms.uShrineWeight.value<.001);
});
test('Void hugs authoritative centre and radius; actual depth is tested; unknown domains never create fake shrines',()=>{
 const [v,c,s,run]=fixture();v.sync([packet('unlimited_void'),packet('unlimited_blade_works','merlin'),packet('malevolent_shrine','bad',{radius:NaN})]);
 run();assert.equal(v.size,1);assert.ok(s.uniforms.uVoidWeight.value>.99);const obj=[...v.domains.values()][0],body=obj.children[0];
 assert.deepEqual(obj.position.toArray(),[2,1,3]);assert.deepEqual(body.scale.toArray(),[26,26,26]);assert.equal(body.material.side,BackSide);assert.equal(body.material.depthTest,true);assert.equal(body.material.depthWrite,false);
 const g=body.geometry;let disposed=false;g.addEventListener('dispose',()=>disposed=true);
 v.sync([]);run();assert.ok(disposed);assert.equal(v.size,0);assert.ok(s.uniforms.uVoidWeight.value<.00001);
});
test('Camera in overlap gets both looks; only server clash attaches seam. Exit and arena reset clear state',()=>{
 const [v,c,s,run]=fixture();
 const input=[packet('unlimited_void'),packet('malevolent_shrine','s',{center:[12,1,3],radius:42})];v.sync(input);run();
 assert.ok(s.uniforms.uShrineWeight.value>.98&&s.uniforms.uVoidWeight.value>.98);assert.equal(v.wasClashing,false);
 v.sync(input.map(o=>({...o,clashing:true})),{clashPoint:[7,1,4]}); assert.equal(v.wasClashing,true);assert.deepEqual(v.clashWallGroup.position.toArray(),[7,1,4]);
 v.sync([input[1]]);run();assert.equal(v.clashWallGroup.visible,false);assert.ok(s.uniforms.uVoidWeight.value<.00001);
 v.clear();assert.equal(v.size,0);assert.equal(s.uniforms.uShrineWeight.value,0);
});

test('crowning ox skull has open eye sockets, a solid brow, paired horns and flanking ribs with a clear gate',async()=>{
 const {Mesh,Vector3,Raycaster}=await import('three');
 const [view]=fixture();view.sync([packet('malevolent_shrine')]);
 const asset=[...view.domains.values()][0].getObjectByName('shrine-carved-bone');
 assert.ok(asset);
 const specimen=new Mesh(asset.geometry,asset.material),ray=new Raycaster(),front=new Vector3(0,0,-1);
 function hits(x,y){ray.set(new Vector3(x,y,10),front);return ray.intersectObject(specimen).map(h=>h.point.z);}
 assert.ok(hits(0,7.18).some(z=>z>4.65),'raised central brow');
 for(const side of [-1,1]){
  assert.equal(hits(side*.84,7.03).some(z=>z>4.0),false,'eye must be a cutout through the relief');
  assert.ok(hits(side*2.41,8.19).some(z=>z>4.0),'solid horn projects beyond each temple');
  assert.ok(hits(side*5.36,2.59).some(z=>z>2.0),'side rack of actual curved bone');
 }
 assert.equal(hits(0,2.).length,0,'bone ornament never occupies the open doorway');
});

test('only fresh, actual Shrine material contacts produce short depth-tested surface marks',()=>{
 const [v,c,s]=fixture(),d=(pulse,contacts,age)=>packet('malevolent_shrine','s',{age,opened_at:3,
    environment_cut:{pulse,at:3+age,contacts}});
 v.sync([d(4,[[8,1,2]],2)]);assert.equal(v.cuts.owners.size,0,'no replay after reconnect');
 v.sync([d(5,[[8,1,2],[NaN,4,1]],2.65)]);assert.equal(v.cuts.owners.size,1);
 const mesh=[...v.cuts.owners.values()][0];assert.ok(mesh.material.depthTest);assert.equal(mesh.geometry.getAttribute('position').count,6);
 for(let i=0;i<4;i++)v.update(.07,c,s);
 assert.equal(v.cuts.owners.size,0);
 v.sync([d(5,[[8,1,2]],2.65)]);assert.equal(v.cuts.owners.size,0,'no duplicate');
 v.sync([d(6,[[7,1,2]],3.3)]);v.sync([]);assert.equal(v.cuts.owners.size,0);
 v.clear();assert.equal(v.cuts.seen.size,0);
});

test('Void lens holds its world transform as camera orbits, solids occlude and its actual dielectric samples scene colour',async()=>{
 const {Raycaster,Vector3}=await import('three');const [v,c,s,run]=fixture();
 v.sync([packet('unlimited_void')]);run();
 const obj=[...v.domains.values()][0],lens=obj.userData.lens;
 const center=lens.getWorldPosition(new Vector3),horizon=lens.getObjectByName('void-event-horizon'),glass=lens.getObjectByName('void-world-lensing-rim');
 assert.ok(lens.visible&&horizon.material.depthWrite&&horizon.material.depthTest);
 assert.ok(glass.material.isMeshPhysicalMaterial&&glass.material.transmission===1&&glass.material.thickness>0);
 const disk=lens.getObjectByName('void-accretion-volume');
 for(const p of [new Vector3(12,3,23),new Vector3(23,6,-9)]){
  c.position.copy(center).add(p);run();assert.deepEqual(lens.getWorldPosition(new Vector3).toArray(),center.toArray());
  horizon.updateWorldMatrix(true,false);const ray=new Raycaster(c.position.clone(),center.clone().sub(c.position).normalize());
  assert.ok(ray.intersectObject(horizon).length);disk.updateWorldMatrix(true,false);
  const distances=[],vertex=new Vector3;
  for(let i=0;i<disk.geometry.attributes.position.count;i+=9){
   vertex.fromBufferAttribute(disk.geometry.attributes.position,i).applyMatrix4(disk.matrixWorld);
   distances.push(vertex.distanceTo(c.position)-c.position.distanceTo(center));
  }
  assert.ok(Math.min(...distances)<-1 && Math.max(...distances)>1);
 }
 v.sync([]);assert.equal(v.size,0);
});
