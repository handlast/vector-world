import assert from 'node:assert/strict';
import * as T from 'three';
import {createCity,createPreviewCity} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/render.mjs';
import {planDistrict} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/district.mjs';
import {generateStockFacades,stockFacade} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/stockFacade.mjs';
import {generateBuilding} from '../creative-facade-detail-joint-1/checkout/web/tw-buildings/city/grammar.mjs';
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
function shape(p) {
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
 let originals=a.buildings.flatMap(n=>n.parts.map(p=>[n.id,p,shape(p)])),added=0,center=0,edge=0,edgeOld=0,clash=0;
 for(let i=0;i<a.buildings.length;i++){
   const orig=a.buildings[i],newB=b.buildings[i];
   assert.deepEqual(newB.parts.slice(0,orig.parts.length),orig.parts);
   const {facadeSource,parts,...old}=newB;assert.deepEqual(old,Object.fromEntries(Object.entries(orig).filter(([k])=>k!=='parts')));
   assert.deepEqual(stockFacade(newB,seed,'remove'),orig);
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
     for(const [id,p,o] of originals)if(overlap(tb,o)){clash++;console.log('clash',seed,t.id,p.id)}
     if(t.id.endsWith('/sill')){
       let ha=rayHit(a,orig,src),hb=rayHit(b,newB,src);assert.equal(ha,src.id);assert.equal(hb,src.id);center++;
       const oldRay=rayHit(a,orig,src,true),newRay=rayHit(b,newB,src,true);
       if(oldRay===src.id)edgeOld++;if(newRay===t.id)edge++;
       assert.equal(oldRay,src.id);assert.equal(newRay,t.id);
     }
   }
 }
 assert(!clash);console.log(JSON.stringify({seed,added,center,edge,edgeOld,clash,originals:originals.length}));
 a.dispose();b.dispose();
}
for(const s of [8,44,47]){try{check(s)}catch(e){console.log('EXPECTED BLOCKING GEOMETRY FAILURE',s,e.message)}}
// Negative input: original producer requires no new preview field.
let reads=0;
try{const c=createCity({seed:11,count:6,get facade(){reads++;throw Error('PREVIEW_FIELD_READ')}});c.dispose();console.log('createCity ignores facade getter')}catch(e){console.log('createCity preview getter read',reads,e.message)}
const clone=generateStockFacades(planDistrict(19,6).lots,19).buildings[0]; const forged=structuredClone(clone);forged.parts.at(-1).sourceWindowId='wrong';
try{stockFacade(forged,19,'remove');throw Error('accepted fake')}catch(e){assert(e.message==='TRIM_SOURCE_MISMATCH');console.log('rejected forged source id',e.message)}
const {createCity:originalCity}=await import('../creative-sound-joint-1/checkout/web/tw-buildings/city/render.mjs');
let oldReads=0;
const old=originalCity({seed:11,count:6,get facade(){oldReads++;throw Error('PREVIEW_FIELD_READ')}});old.dispose();assert.equal(oldReads,0);
console.log('old createCity preview getter ignored',oldReads);
const fromProto=Object.assign(Object.create({facade:'trim'}),{seed:11,count:6,presetKey:'day'});
const inherited=createPreviewCity(fromProto);const attachments=inherited.buildings.flatMap(b=>b.parts.filter(p=>p.sourceWindowId)).length;inherited.dispose();console.log('inherited facade enables visual mode',attachments);assert(attachments>0);
