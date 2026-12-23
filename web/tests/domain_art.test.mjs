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
test('Shrine condenses out of red mist in place, behind the caster',()=>{
 const [v,c,s,run]=fixture(), actor={id:"boss",yaw:Math.PI/2,pos:[2,1,3]};
 const packet1=packet("malevolent_shrine","boss",{opened_at:2});
 v.sync([packet1],{actors:[actor]});v.update(.04,c,s);
 const obj=[...v.domains.values()][0], body=obj.userData.body, fog=obj.userData.fog;
 assert.ok(fog.visible&&!body.visible&&s.uniforms.uShrineWeight.value<.05);
 assert.deepEqual(body.position.toArray(),[0,-1.5,-5.2]);
 const expectedY=body.position.y;
 run(8);assert.ok(body.visible&&fog.visible&&body.userData.condense.value>0&&body.userData.condense.value<1);
 v.sync([{...packet1,center:[20,1,80]}],{actors:[{...actor,yaw:0}]});run();
 assert.deepEqual(obj.position.toArray(),[2,1,3]);
 assert.equal(body.position.y,expectedY);assert.equal(obj.rotation.y,Math.PI/2);
 assert.equal(body.userData.condense.value,1);assert.equal(fog.visible,false);
 assert.ok(body.getObjectByName("shrine-four-maws"));assert.ok(body.getObjectByName("shrine-carved-bone"));
 assert.ok(s.uniforms.uShrineWeight.value>.99);assert.equal(s.uniforms.uVoidWeight.value,0);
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

test('first live typed pulse makes a straight, depth-tested strip and only real dust',()=>{
 const [v,c,s]=fixture(),d=(pulse,extras={},age=.65)=>packet("malevolent_shrine","s",{age,opened_at:3,
    environment_cut:{pulse,at:3+age,contacts:[[8,1,2]],...extras}});
 const line={a:[7,1,2],b:[10,2,2],normal:[0,0,1]};
 v.sync([d(1,{segments:[line],dust_samples:[[9,1,2]]})],{authoritative:true});
 assert.equal(v.cuts.owners.size,1);assert.equal(v.cuts.dusts.size,1);
 const mesh=[...v.cuts.owners.values()][0];assert.ok(mesh.material.depthTest);
 const a=mesh.geometry.getAttribute("position");
 assert.equal(a.count,6);
 assert.ok(Math.abs((a.getX(0)+a.getX(5))/2-line.a[0])<1e-6);
 assert.ok(Math.abs((a.getY(1)+a.getY(2))/2-line.b[1])<1e-6);
 // Identical repeat with the typed fields omitted cannot reset or replay the pulse.
 v.sync([d(1)],{authoritative:true});assert.equal([...v.cuts.owners.values()][0],mesh);
 for(let i=0;i<4;i++)v.update(.07,c,s);
 assert.equal(v.cuts.owners.size,0);
 v.sync([d(1,{segments:[line]})],{authoritative:true});assert.equal(v.cuts.owners.size,0);
 v.sync([d(2,{segments:[],dust_samples:[]},1.30)],{authoritative:true});
 assert.equal(v.cuts.owners.size,0);assert.equal(v.cuts.dusts.size,0);
 v.sync([]);assert.equal(v.cuts.storms.size,0);assert.equal(v.cuts.seen.size,0);
});
test('clashing cuts exclude the full Void volume and opening instances reset',()=>{
 const [v,c,s,run]=fixture();
 const shrine=packet("malevolent_shrine","s",{opened_at:1,clashing:true});
 v.sync([shrine,packet("unlimited_void","g",{clashing:true,center:[3,4,5]})]);
 run(9);const fx=[...v.cuts.storms.values()][0];
 assert.equal(fx.material.uniforms.voidRadius.value,26);
 assert.deepEqual(fx.material.uniforms.voidCenter.value.toArray(),[1,3,2]);
 assert.match(fx.material.fragmentShader,/distance\(local,voidCenter\)/);
 assert.equal(fx.count,160);
 const tier=fx.geometry.getAttribute("bladeTier");
 assert.deepEqual([0,1,2,3].map(n=>Array.from(tier.array).filter(v=>v===n).length),[40,40,40,40]);
 assert.match(fx.material.vertexShader,/if\(phase>=1\.\)/);
 assert.equal(fx.geometry.getAttribute("bladeFlip"),undefined);
 v.sync([{...shrine,opened_at:4}]);assert.equal(v.cuts.storms.size,1);assert.ok(!fx.parent);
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

test('rear Shrine staging selects a side pocket when the central slot is occupied',async()=>{
 const {VectorArenaRenderer}=await import('../vector_renderer.js');
 const view={envLayer:{
   geometry:{instanceCount:3},
   posArray:new Float32Array([0,0,-7,-7,0,-7,0,4,-7]),
   colorArray:new Uint8Array([0,0,0,180,0,0,0,180,0,0,0,20]),
   outerFloorArray:new Uint8Array(3),
 }};
 const spot=VectorArenaRenderer.prototype.shrineFooting.call(view,[0,1,0],0,7);
 assert.equal(spot.x,-7);assert.equal(spot.z,-7); assert.ok(spot.y>0&&spot.y<1);
});


test('each depth band mixes short, medium and scarce long cuts deterministically',async()=>{
 const {shrineBladeLength,SHRINE_SWEEP_LAYERS}=await import("../shrine_cut_marks.js");
 let start=0;
 for (const count of Object.values(SHRINE_SWEEP_LAYERS)) {
   const values=Array.from({length:count},(_,i)=>shrineBladeLength(start+i,3));
   const buckets=[values.filter(v=>v<.5),values.filter(v=>v>=.5&&v<1.1),values.filter(v=>v>=1.1)];
   assert.ok(buckets.every(v=>v.length>0)); assert.ok(buckets[2].length<buckets[0].length);
   assert.ok(Math.max(...values)/Math.min(...values)>4);
   assert.deepEqual(values,Array.from({length:count},(_,i)=>shrineBladeLength(start+i,3)));
   assert.notDeepEqual(values,Array.from({length:count},(_,i)=>shrineBladeLength(start+i,4)));
   start+=count;
 }
});


test("an orbit cannot move the world-fixed bank; straight axes align with one direction of flow",async()=>{
 const {Matrix4,Vector3}=await import("three");
 const [v,c,s]=fixture();
 v.sync([packet("malevolent_shrine","s",{opened_at:1})]);
 for(let i=0;i<14;i++)v.update(.04,c,s);
 const fx=[...v.cuts.storms.values()][0], m=new Matrix4();
 const original=Array.from(fx.instanceMatrix.array);
 let rising=0,falling=0,oblique=0;
 for(let j=0;j<16;j++){
   const a=j*Math.PI/8;c.position.set(2+16*Math.cos(a),6,3+16*Math.sin(a));c.lookAt(2,1,3);
   // Force a rebirth from the same time; old camera-facing spawning would fail.
   fx.userData.buckets.fill(-1);v.update(0,c,s);
   assert.deepEqual(Array.from(fx.instanceMatrix.array),original);
 }
 for(let i=0;i<fx.count;i++){
   fx.getMatrixAt(i,m);
   const p=new Vector3().setFromMatrixPosition(m);
   const along=new Vector3().setFromMatrixColumn(m,0).normalize();
   const expected=new Vector3(-p.z,0,p.x).normalize();
   assert.ok(along.dot(expected)>.50);
   rising+=along.y>.28;falling+=along.y<-.28;
   oblique+=Math.abs(new Vector3(p.x,0,p.z).normalize().dot(along))>.4;
 }
 assert.ok(rising>12&&falling>12&&oblique>30);
 const powers=fx.geometry.getAttribute("bladePower").array;
 assert.ok(Math.min(...powers)<.48&&Math.max(...powers)>.91);
 assert.match(fx.material.fragmentShader,/vec3\(1\.,\.978,\.947\)/);
 assert.match(fx.material.fragmentShader,/fwidth\(uvBlade\.y\)/);
 v.sync([]);assert.equal(v.cuts.storms.size,0);
});


test('moving blade heads cross the cut instead of blinking a full segment',async()=>{
 const {shrineSweepTravel,shrineReverseBlade}=await import("../shrine_cut_marks.js");
 const [v,c,s]=fixture();
 v.sync([packet("malevolent_shrine","s",{opened_at:1,age:1})]);
 v.update(.02,c,s);
 const fx=[...v.cuts.storms.values()][0];
 const heads=fx.geometry.getAttribute("bladeHead"),phases=fx.geometry.getAttribute("bladePhase");
 assert.ok(shrineSweepTravel(0)<0&&shrineSweepTravel(1)>1.2);
 assert.ok(shrineSweepTravel(.25)<shrineSweepTravel(.55)&&shrineSweepTravel(.55)<shrineSweepTravel(.8));
 const tail=fx.material.fragmentShader;
 assert.match(tail,/float leading=smoothstep\(-\.004,\.018,lag\)/);
 assert.match(tail,/float sweep=leading\*smoothstep\(\.011,\.076,lag\)/);
 for(let i=0;i<fx.count;i++){
   assert.ok(Math.abs(heads.getX(i)-shrineSweepTravel(phases.getX(i)))<1e-6);
   assert.equal(fx.geometry.getAttribute("bladeReverse").getX(i),Number(shrineReverseBlade(i)));
 }
 assert.equal(shrineReverseBlade(6),true);assert.equal(shrineReverseBlade(7),false);
});


test("world-space storm repeatedly fills all eight directions at street, roof and sky heights",async()=>{
 const {Matrix4,Vector3}=await import("three");
 const [v,c,s]=fixture();
 v.sync([packet("malevolent_shrine","s",{radius:42,opened_at:3,age:.7})]);
 const view=[...v.cuts.storms.values()][0], m=new Matrix4(),p=new Vector3();
 let top=0,inner=1,outer=0;
 for(let tick=0;tick<12;tick++){
   v.update(.047,c,s);
   const buckets=[new Set(),new Set(),new Set(),new Set()];
   for(let i=0;i<view.count;i++){
     view.getMatrixAt(i,m);p.setFromMatrixPosition(m);
     const band=Math.floor(i/40);
     assert.ok(p.length()<42&&p.y>0);
     top=Math.max(top,p.y/42);
     const planar=Math.hypot(p.x,p.z)/42;inner=Math.min(inner,planar);outer=Math.max(outer,planar);
     const phase=view.userData.phase.getX(i);
     if(phase>.02&&phase<.91)buckets[band].add(Math.floor((Math.atan2(p.z,p.x)+Math.PI)*4/Math.PI)%8);
   }
   assert.ok(buckets.every(octants=>octants.size>=7));
 }
 assert.ok(top>.78&&inner<.2&&outer>.82);
});

test("shrine film uses the visual footing, not the damage centre or camera, and clears immediately", async () => {
  const { VectorArenaRenderer } = await import("../vector_renderer.js");
  const { fillMaterial } = new VectorArenaRenderer(new Scene()).envLayer;
  const [v,c,s]=fixture();
  const d=packet("malevolent_shrine","boss",{radius:200});
  v.sync([d],{actors:[{id:"boss",yaw:Math.PI/2,pos:d.center}]});
  const tick=()=>v.update(.04,c,s,fillMaterial,null,()=>({x:0,y:7,z:-7}));
  for(let n=0;n<20;n++)tick();
  const {uShrinePool:pool,uShrineAxis:axis}=fillMaterial.uniforms;
  assert.ok(Math.abs(pool.value.x+5)<1e-6 && Math.abs(pool.value.z-3)<1e-6);
  assert.equal(pool.value.y,7);assert.equal(pool.value.w,1);
  assert.ok(Math.abs(axis.value.x)<1e-6 && Math.abs(axis.value.y-1)<1e-6);
  const anchored=pool.value.clone();
  c.position.set(12,6,4);tick();
  assert.ok(pool.value.equals(anchored));
  v.clear();
  assert.deepEqual(pool.value.toArray(),[0,0,0,0]);
});

test('roof samples and visual footing follow the owner basis, never a neighbour frame',async()=>{
 const {VectorArenaRenderer}=await import('../vector_renderer.js');
 const c=Math.SQRT1_2,palette=new Float32Array([1,0,0,0,1,0,0,0,1, c,0,c,0,1,0,-c,0,c]);
 const layer={geometry:{instanceCount:1},posArray:new Float32Array([0,2,0]),
  colorArray:new Uint8Array([0,0,0,85]),outerFloorArray:new Uint8Array(1),
  frameKeys:new Uint8Array([1]),fillMaterial:{uniforms:{uBuildingFrame:{value:palette}}}};
 const view={envLayer:layer};
 const roof=(x,z)=>VectorArenaRenderer.prototype.supportBelow.call(view,x,z,4);
 const spot=(x,z)=>VectorArenaRenderer.prototype.shrineFooting.call(view,[x,3,z+7],0,7);
 assert.equal(roof(1.2,0),3);assert.equal(roof(.9,.9),null);
 assert.deepEqual(spot(1.2,0),{x:0,z:-7,y:3});assert.equal(spot(.9,.9),null);
 layer.frameKeys[0]=0;assert.equal(roof(1.2,0),null);assert.equal(roof(.9,.9),3);
 const plain=spot(.9,.9);layer.frameKeys=null;assert.deepEqual(spot(.9,.9),plain);
});

test('a rotated wall corner blocks a visual staging box even when its centre is outside legacy extent',async()=>{
 const {VectorArenaRenderer}=await import('../vector_renderer.js');
 const c=Math.SQRT1_2, b=new Float32Array([1,0,0,0,1,0,0,0,1,c,0,c,0,1,0,-c,0,c]);
 // The candidate at (0,-7) is supported; wall centre +7.8 leaves a 0.2
 // gap for an unrotated 1m half-width, but the rotated corner reaches it.
 const layer={geometry:{instanceCount:2},posArray:new Float32Array([0,0,-7,7.8,3,-7]),
 colorArray:new Uint8Array([0,0,0,85,0,0,0,85]),outerFloorArray:new Uint8Array(2),
 frameKeys:new Uint8Array([0,1]),fillMaterial:{uniforms:{uBuildingFrame:{value:b}}}};
 const spot=()=>VectorArenaRenderer.prototype.shrineFooting.call({envLayer:layer},[0,1,0],0,7);
 assert.equal(spot(),null);layer.frameKeys[1]=0;assert.equal(spot().x,0);
});
