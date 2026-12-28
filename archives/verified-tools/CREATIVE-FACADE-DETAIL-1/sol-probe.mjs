import assert from 'node:assert/strict';
import * as T from 'three';
import {createCity,createPreviewCity} from '../creative-facade-detail-joint-1/r2/checkout/web/tw-buildings/city/render.mjs';
import {planDistrict} from '../creative-facade-detail-joint-1/r2/checkout/web/tw-buildings/city/district.mjs';
import {generateStockFacades,stockFacade} from '../creative-facade-detail-joint-1/r2/checkout/web/tw-buildings/city/stockFacade.mjs';
import {generateBuilding} from '../creative-facade-detail-joint-1/r2/checkout/web/tw-buildings/city/grammar.mjs';
import {generateStockFacades as buildR1} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/stockFacade.mjs';
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
function shape(p) {
 assert(Number.isInteger(p.yaw/(Math.PI/2)) && p.poly.length===4);
 assert(p.poly[0][0]===p.poly[3][0] && p.poly[1][0]===p.poly[2][0] && p.poly[0][1]===p.poly[1][1] && p.poly[2][1]===p.poly[3][1]);
 const x=p.poly.map(a=>a[0]), y=p.poly.map(a=>a[1]);
 let X=[Math.min(...x),Math.max(...x)],Y=[Math.min(...y),Math.max(...y)],Z=p.z;
 let c=Math.cos(p.yaw),s=Math.sin(p.yaw);
 let axes=[[c,-s],[s,c]],origin=p.origin,vertices=p.poly.flatMap(([u,v])=>Z.map(z=>[origin[0]+c*u+s*z,v,origin[1]-s*u+c*z]));
 // All generation stock rectangular prisms here; for nonrectangular, enclosing box errs conservatively.
 return {X,Y,Z,axes,origin,vertices};
}
function overlap(a,b) {
 let ix=Math.min(a.Y[1],b.Y[1])-Math.max(a.Y[0],b.Y[0]); if(ix<=1e-8)return false;
 for(const axis of [...a.axes,...b.axes]) {
  const range=v=>{const q=v.vertices.map(p=>dot(axis,[p[0],p[2]]));return [Math.min(...q),Math.max(...q)]};
  const [x,y]=range(a),[u,v]=range(b);
  if(Math.min(y,v)-Math.max(x,u)<=1e-8)return false;
 }
 return true;
}
function world(p,x,y,z) {let c=Math.cos(p.yaw),s=Math.sin(p.yaw);return new T.Vector3(p.origin[0]+c*x+s*z,y,p.origin[1]-s*x+c*z)}
function rayHit(city,b,p,top=false) {
 const [x0,y0]=p.poly[0],[x1,y1]=p.poly[2],face=p.id.split('/')[3];
 let x=(x0+x1)/2,z=(p.z[0]+p.z[1])/2,y=top?y0+.045:(y0+y1)/2;
 let from=world(p,x,y,z),to=world(p,x,y,z),normal;
 if(face==='back'){normal=world(p,x,y,z-1).sub(to);from=world(p,x,y,p.z[0]-.25)}
 else if(face==='left'){normal=world(p,x-1,y,z).sub(to);from=world(p,x0-.25,y,z)}
 else {normal=world(p,x+1,y,z).sub(to);from=world(p,x1+.25,y,z)}
 let ray=new T.Raycaster(from,normal.negate().normalize(),0,.5);
 const batch=city.blockBatches.find(bb=>bb.id===b.block);
 let hits=ray.intersectObject(batch.mesh,false);return hits.length?batch.baked.memberAt(hits[0]):null;
}
function check(seed) {
 const a=createPreviewCity({seed,count:6,presetKey:'day'}),b=createPreviewCity({seed,count:6,presetKey:'day',facade:'trim'});
 const replay=generateStockFacades(planDistrict(seed,6).lots,seed), oldR1=buildR1(planDistrict(seed,6).lots,seed);
 let accepted=[];let originals=a.buildings.flatMap(n=>n.parts.map(p=>[n.id,p,shape(p)])),added=0,center=0,edge=0,edgeOld=0,clash=0;
 for(let i=0;i<a.buildings.length;i++){
   const orig=a.buildings[i],newB=b.buildings[i];
   assert.deepEqual(newB.parts.slice(0,orig.parts.length),orig.parts);
   const {facadeSource,parts,...old}=newB;assert.deepEqual(old,Object.fromEntries(Object.entries(orig).filter(([k])=>k!=='parts')));
   assert.equal(stockFacade(newB,seed,'cancel'),newB);assert.deepEqual(stockFacade(newB,seed,'remove'),orig);assert.deepEqual(stockFacade(orig,seed,'apply'),newB);assert.equal(stockFacade(orig,seed,'cancel'),orig);
   const byId=new Map(orig.parts.map(p=>[p.id,p]));
   for(const t of newB.parts.slice(orig.parts.length)){
     added++;const src=byId.get(t.sourceWindowId);assert(src&&src.role==='glass'&&src.lod==='macro');
     const tb=shape(t),sb=shape(src);assert.equal(t.yaw,src.yaw);assert.deepEqual(t.origin,src.origin);assert.equal(t.lod,'detail');assert(!overlap(tb,sb));
     const face=src.id.split('/')[3];let [u0,u1]=face==='back'?sb.X:sb.Z;
     let [tu0,tu1]=face==='back'?tb.X:tb.Z;
     assert(tu0>=u0-1e-8&&tu1<=u1+1e-8&&tb.Y[0]>=sb.Y[0]-1e-8&&tb.Y[1]<=sb.Y[1]+1e-8);
     const pre=src.id.replace(/win\d+$/,'');const lower=byId.get(pre+'spB'),upper=byId.get(pre+'spT');assert(lower&&upper);
     const band=shape(lower),up=shape(upper);
     if(face==='back'){assert(tb.Z[0]>=band.Z[0]-1e-8&&tb.Z[1]<=sb.Z[0]+1e-8)}
     else if(face==='left'){assert(tb.X[0]>=band.X[0]-1e-8&&tb.X[1]<=sb.X[0]+1e-8)}
     else {assert(tb.X[1]<=band.X[1]+1e-8&&tb.X[0]>=sb.X[1]-1e-8)}
     for(const [id,p,o] of [...originals,...accepted])if(overlap(tb,o)){clash++;console.log('clash',seed,t.id,p.id)}
     accepted.push([newB.id,t,tb]);
     if(t.id.endsWith('/sill')){
       let ha=rayHit(a,orig,src),hb=rayHit(b,newB,src);assert.equal(ha,src.id);assert.equal(hb,src.id);center++;
       const oldRay=rayHit(a,orig,src,true),newRay=rayHit(b,newB,src,true);
       if(oldRay===src.id)edgeOld++;if(newRay===t.id)edge++;
       assert.equal(oldRay,src.id);assert.equal(newRay,t.id);
     }
   }
 }
 assert(!clash);
 const r1=oldR1.buildings.flatMap(b=>b.parts.filter(p=>p.sourceWindowId));
 const kept=b.buildings.flatMap(b=>b.parts.filter(p=>p.sourceWindowId)), keptIds=new Set(kept.map(p=>p.id)), skipped=r1.filter(p=>!keptIds.has(p.id));
 for(const t of skipped){assert(replay.skipped.some(s=>s.sourceWindowId===t.sourceWindowId&&s.reason==='BLOCKED'));const source=originals.find(p=>p[1].id===t.sourceWindowId)[1];const oldB=a.buildings.find(b=>b.id===source.id.split('/')[0]);const newB=b.buildings.find(b=>b.id===oldB.id);assert.equal(rayHit(a,oldB,source),source.id);assert.equal(rayHit(b,newB,source),source.id);assert.equal(rayHit(a,oldB,source,true),rayHit(b,newB,source,true));}
 for(const t of kept)assert.deepEqual(t,r1.find(x=>x.id===t.id));
 console.log(JSON.stringify({seed,added,center,edge,edgeOld,clash,originals:originals.length,removed:skipped.map(p=>p.id),blocked:replay.skipped}));

 a.dispose();b.dispose();
}

for(const s of [8,44,47,5,19,71,222,9007199254740991,31337,99999,1099511627791])check(s);
for(const [label,f] of [
 ['getter prod',()=>{let reads=0;return [createCity({seed:11,count:6,get facade(){reads++;throw Error('PREVIEW_FIELD_READ')}}),()=>reads]}],
 ['getter preview',()=>{let reads=0;return [createPreviewCity({seed:11,count:6,get facade(){reads++;throw Error('PREVIEW_FIELD_READ')}}),()=>reads]}],
 ['inherited value',()=>[createPreviewCity(Object.assign(Object.create({facade:'trim'}),{seed:11,count:6})),()=>0]],
 ['null facade',()=>[createPreviewCity({seed:11,count:6,facade:null}),()=>0]],
 ['object spoof',()=>[createPreviewCity({seed:11,count:6,facade:{toString(){throw Error('COERCE')}}}),()=>0]],
 ['invalid near miss',()=>[createPreviewCity({seed:11,count:6,facade:'TRIM'}),()=>0]],
 ['wrong count getter',()=>{let reads=0;return [createPreviewCity({seed:11,count:5,get facade(){reads++;throw Error('ACCESS')}}),()=>reads]}]
]){
 const [city,reads]=f();assert.equal(reads(),0);const n=city.buildings.flatMap(b=>b.parts.filter(p=>p.sourceWindowId)).length;assert.equal(n,0);city.dispose();console.log('PASS option',label,n,reads());
}
const old=buildR1(planDistrict(8,6).lots,8).buildings.find(b=>b.id==='nw_03');
for(const mode of ['apply','cancel','remove'])assert.throws(()=>stockFacade(old,8,mode),/TRIM_SOURCE_MISMATCH/);
console.log('PASS obsolete R1 overlapping tail rejected all 3 modes');
const current=generateStockFacades(planDistrict(8,6).lots,8).buildings.find(b=>b.id==='nw_03');
const forged=structuredClone(current);forged.parts.at(-1).sourceWindowId='wrong';
assert.throws(()=>stockFacade(forged,8,'remove'),/TRIM_SOURCE_MISMATCH/);
assert.throws(()=>generateStockFacades(planDistrict(9,6).lots,8),/LOT_SOURCE_MISMATCH/);
console.log('PASS forged source and wrong district');
