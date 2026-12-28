import assert from 'node:assert/strict';
import {createPreviewCity} from '../creative-facade-detail-joint-1/r2/checkout/web/tw-buildings/city/render.mjs';
function bounds(c){
 const out=new Map();
 for(const {baked} of c.blockBatches)for(const r of baked.ranges){
  const ids=baked.lists[r.tier];const pos=baked.geometry.attributes.position.array;
  let a=[Infinity,Infinity,Infinity],b=[-Infinity,-Infinity,-Infinity];
  for(let i=r.start;i<r.end;i++){const j=ids[i]*3;for(let k=0;k<3;k++){a[k]=Math.min(a[k],pos[j+k]);b[k]=Math.max(b[k],pos[j+k])}}
  const q={id:r.id,a,b};assert(a.every(Number.isFinite)&&b.every(Number.isFinite));assert(!out.has(r.id));out.set(r.id,q);
 }
 return out;
}
function positive(a,b){return Math.min(a.b[0],b.b[0])>Math.max(a.a[0],b.a[0])&&Math.min(a.b[1],b.b[1])>Math.max(a.a[1],b.a[1])&&Math.min(a.b[2],b.b[2])>Math.max(a.a[2],b.a[2])}
for(const seed of [8,44,47,5,19,71,222,9007199254740991,31337,99999,1099511627791]){
 const a=createPreviewCity({seed,count:6,presetKey:'day'}),b=createPreviewCity({seed,count:6,presetKey:'day',facade:'trim'}),old=bounds(a),next=bounds(b);
 for(const [id,q] of old)assert.deepEqual(next.get(id),q);
 let accepted=[],comparisons=0,collisions=[];
 for(const [id,q] of next)if(!old.has(id)){
  assert(id.includes('/trim_reveal/'));
  for(const p of old.values()){comparisons++;if(positive(q,p))collisions.push([q.id,p.id])}
  for(const p of accepted){comparisons++;if(positive(q,p))collisions.push([q.id,p.id])}
  accepted.push(q);
 }
 console.log(JSON.stringify({seed,stock:old.size,attachments:accepted.length,comparisons,collisions}));assert.equal(collisions.length,0);
 a.dispose();b.dispose();
}
