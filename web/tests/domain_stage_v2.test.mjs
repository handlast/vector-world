import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
registerHooks({resolve(name,ctx,next){
  if(name==='three')return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  if(name.startsWith('three/addons/'))return {url:new URL('../vendor/three/examples/jsm/'+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene,PerspectiveCamera,BackSide,FrontSide,Vector3,Raycaster}=await import('three');
const {DomainClashVfx}=await import('../domain_clash_vfx.js');
const {createAnimeSkyDome}=await import('../anime_shaders.js');
const packet=(id,owner='boss',changes={})=>({id,owner,remaining:10,center:[2,1,3],radius:26,clashing:false,...changes});
const fixture=()=>{
  const v=new DomainClashVfx(new Scene),c=new PerspectiveCamera(),sky=createAnimeSkyDome().material;
  c.position.set(2,3,16);
  return [v,c,sky,(n=100)=>{for(let i=0;i<n;i++){v.update(.04);v.updateSky(.04,c,sky);}}];
};
test('Void is a depth-tested discrete outer shell and darker far interior at authoritative radius',()=>{
 const [v,c,sky,run]=fixture();
 v.sync([packet('unlimited_void'),packet('other','skip'),packet('malevolent_shrine','invalid',{radius:NaN})],{authoritative:true});
 run();
 assert.equal(v.size,1);
 const obj=[...v.domains.values()][0],{body,rim,lens,opened}=obj.userData;
 assert.equal(opened.value,1);
 assert.deepEqual(obj.position.toArray(),[2,1,3]);
 for(const [mesh,side] of [[body,BackSide],[rim,FrontSide]]){
   assert.deepEqual(mesh.scale.toArray(),[26,26,26]);
   assert.equal(mesh.material.side,side);
   assert.equal(mesh.material.depthTest,true);
   assert.equal(mesh.material.depthWrite,false);
 }
 assert.equal(obj.children.length,3,'no old wire mesh, fog cloud, or floor compass');
 const silver=rim.material.uniforms.uEdgeColor.value;
 assert.ok(Math.max(silver.r,silver.g,silver.b)-Math.min(silver.r,silver.g,silver.b)<.14);
 assert.match(rim.material.fragmentShader,/float alpha=\(\.19\+lip/,'a broader semitransparent gray body, not a line only');
 assert.ok(sky.uniforms.uDomainMix.value>.7);
 const pos=lens.getWorldPosition(new Vector3());
 c.position.set(91,13,18);run();
 assert.ok(sky.uniforms.uDomainMix.value<.001);
 assert.deepEqual(lens.getWorldPosition(new Vector3()).toArray(),pos.toArray());
 assert.equal(lens.getObjectByName('void-event-horizon').material.depthWrite,true);
 let disposed=0;
 body.geometry.addEventListener('dispose',()=>disposed++);
 v.sync([],{authoritative:true});
 assert.equal(disposed,1,'shared shell geometry disposed exactly once');
});
test('Shrine is one open seven-batch sanctuary; its red sky applies near the actual domain, no moon billboard or loose cuts',()=>{
 const [v,c,sky,run]=fixture();v.sync([packet('malevolent_shrine','s')],{authoritative:true});
 run();
 assert.ok(sky.uniforms.uDomainMix.value>.8 && sky.uniforms.uDomainTint.value.r>.14 && sky.uniforms.uDomainTint.value.g<.01);
 assert.ok(sky.uniforms.uShrineAtmosphere.value>.9);
 const obj=[...v.domains.values()][0];
 assert.equal(obj.children.length,1);
 assert.equal(obj.children[0].children.length,7);
 assert.ok(obj.getObjectByName('shrine-carved-bone'));
 c.position.set(122,8,32);run();assert.ok(sky.uniforms.uDomainMix.value<.001);
 assert.ok(sky.uniforms.uShrineAtmosphere.value<.001);
 c.position.set(2,3,16);run();v.clear();assert.equal(sky.uniforms.uDomainMix.value,0);
});
test('Shrine holds one three-dimensional gaping jaw on each cardinal face, with the ox head lower than all openings',()=>{
 const [v,,,run]=fixture();
 v.sync([packet('malevolent_shrine','s')],{authoritative:true});run();
 const shrine=[...v.domains.values()][0].userData.shrineBody;
 assert.deepEqual(shrine.userData.mouths.map(({face,normal})=>[face,normal]),[
   ['south',[0,0,1]],['east',[1,0,0]],['north',[0,0,-1]],['west',[-1,0,0]],
 ]);
 const [oxX,oxY,oxZ]=shrine.userData.oxHeadCenter;
 assert.equal(shrine.userData.recessedThroats,4);
 assert.equal(oxX,0);
 assert.ok(oxZ>4.4 && shrine.userData.mouths.every(m=>oxY+2.4<m.center[1]));
 shrine.updateWorldMatrix(true,true);
 const ray=new Raycaster();
 for(const {face,center,normal} of shrine.userData.mouths){
   const n=new Vector3(...normal);
   const testRay=dy=>{
     const out=shrine.localToWorld(new Vector3(...center).addScaledVector(n,2.4).add(new Vector3(0,dy,0)));
     ray.set(out,n.clone().negate());
     return ray.intersectObject(shrine,true).filter(hit=>hit.distance<3.0);
   };
   assert.equal(testRay(0).length,0,face+' center is an open gap, not a painted plane');
   assert.ok(testRay(1.41).length>0 && testRay(-1.36).length>0,face+' has real upper and lower jaw depth');
 }
});
test('existing clash geometry uses server point and remains hidden for overlap without an active clash',()=>{
 const [v]=fixture();
 const state=[packet('unlimited_void'),packet('malevolent_shrine','s',{center:[12,1,3],radius:42})];
 v.sync(state,{authoritative:true});assert.equal(v.clashWallGroup.visible,false);
 const clashPoint=[7,1,4];
 v.sync(state.map(v=>({...v,clashing:true})),{authoritative:true,clashPoint});
 assert.equal(v.clashWallGroup.visible,true);
 assert.deepEqual(v.clashWallGroup.position.toArray(),clashPoint);
 assert.deepEqual([...v.domains.values()].map(o=>o.position.toArray()),[[2,1,3],[12,1,3]]);
 assert.equal([...v.domains.values()][1].rotation.y,0,'authoritative shrine mouths stay cardinal during clash');
 const voidObj=[...v.domains.values()][0];
 assert.ok(voidObj.userData.domeMat.uniforms.uCrackIntensity.value>0);
 assert.equal(voidObj.userData.body.material.uniforms.uCrackIntensity,voidObj.userData.domeMat.uniforms.uCrackIntensity);
 v.sync(state,{authoritative:true});
 assert.equal(v.clashWallGroup.visible,false);
 assert.equal(voidObj.userData.domeMat.uniforms.uCrackIntensity.value,0);
});
test('white Shrine field current is one bounded draw, does not fake hits, and yields during clash',()=>{
 const [v,,,run]=fixture();
 const active=packet('malevolent_shrine','s',{terrain_slashes:{applied:52}});
 v.sync([packet('malevolent_shrine','s')]);run(1);
 assert.equal(v.cuts.winds.size,0);
 v.sync([active]);run(1);
 const line=[...v.cuts.winds.values()][0];
 assert.ok(line.visible && line.material.depthTest);
 assert.equal(line.geometry.attributes.position.count,32);
 assert.equal(v.cuts.owners.size,0);
 v.sync([{...active,clashing:true}]);run(1);assert.equal(line.visible,false);
 v.sync([]);assert.equal(v.cuts.winds.size,0);
});
