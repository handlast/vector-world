// One authored table, five actual wood solids. No parallel object store.
// Only this small furniture recipe needs a bound floor and actual four-foot
// support. Ordinary building pieces retain their existing placement rules.
import {manualTiltFrame} from './manual_tilt.mjs';
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
import {cutExposedCorner} from './handcraft_geometry.mjs';
import {compileWalkWorld,walkBoxAgainstWorld} from './walk_collision.mjs';
const E=1e-6,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),near=(a,b)=>Math.abs(a-b)<=Math.max(3e-6,Math.abs(b)*2**-21);
const local=(p,x,z)=>{const c=Math.cos(p.yaw),s=Math.sin(p.yaw),dx=x-p.origin[0],dz=z-p.origin[1];return [c*dx-s*dz,s*dx+c*dz];};
const world=(p,x,z)=>{const c=Math.cos(p.yaw),s=Math.sin(p.yaw);return [p.origin[0]+c*x+s*z,p.origin[1]-s*x+c*z];};
const area=p=>Math.abs(p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-a[1]*b[0]},0))/2;
function clipRect(poly,r){for(const [k,v,plus] of [[0,r.x0,true],[0,r.x1,false],[1,r.z0,true],[1,r.z1,false]]){let out=[];const inside=p=>plus?p[k]>=v:p[k]<=v;for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],ai=inside(a),bi=inside(b);if(ai)out.push(a);if(ai!==bi){const t=(v-a[k])/(b[k]-a[k]);out.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);}}poly=out;}return poly;}
export const isFurnitureRecipe=id=>id==='woodTable'||id==='woodStool';
export function validateFurniturePart(part){
 const m=part?.meta??{},is=isFurnitureRecipe(m.construction);
 if(!is&&m.furnitureHost===undefined)return part;
 if(!is||part.role!=='wood'||typeof m.furnitureHost!=='string'||!m.furnitureHost||m.furnitureHost===part.id||(m.furnitureHost!=='platform'&&!m.furnitureHost.startsWith(part.id.split('/')[0]+'/'))||m.openings!==undefined||m.roof||m.floorFit||m.floorShaft||m.roundFloor||m.stair||m.ceiling||m.logJoint||m.connections)throw Error('FURNITURE_INVALID_SOURCE');
 const f=manualTiltFrame(part),{widthM:w,height:h,depthM:d}=m;
 const stool=m.construction==='woodStool',bounds=stool?[.28,.62,.28,.55,.12,.28]:[.55,1.50,.42,1.05,.48,.90];
 if(![w,h,d,m.baseY].every(Number.isFinite)||w<bounds[0]||w>bounds[1]||d<bounds[2]||d>bounds[3]||h<bounds[4]||h>bounds[5]||Math.abs(f.angleRad)>1e-8||!near(f.lowestY,m.baseY))throw Error('FURNITURE_DIMENSIONS_WAIT');
 return part;
}
function metrics(p){
 const {widthM:w,height:h,depthM:d,baseY:y}=p.meta,stool=p.meta.construction==='woodStool',thick=stool?clamp(h*.22,.028,.046):clamp(h*.105,.045,.075),leg=stool?clamp(Math.min(w,d)*.14,.039,.065):clamp(Math.min(w,d)*.145,.070,.105),inset=stool?clamp(Math.min(w,d)*.11,.032,.065):clamp(Math.min(w,d)*.14,.065,.125),feet=[];
 for(const z of [-1,1])for(const x of [-1,1]){
  const cx=x*(w/2-inset-leg/2),cz=z*(d/2-inset-leg/2),half=leg*.46;
  feet.push({x0:cx-half,x1:cx+half,z0:cz-half,z1:cz+half,cx,cz,leg});
 }
 return {w,h,d,y,thick,feet};
}
export function tableFootprints(p){validateFurniturePart(p);return metrics(p).feet.map(({x0,x1,z0,z1})=>({x0,x1,z0,z1}));}
function tone(color,k){const rgb=[(color>>>16)&255,(color>>>8)&255,color&255].map(x=>Math.round(clamp(x*k,0,255)));return (rgb[0]<<16)|(rgb[1]<<8)|rgb[2];}
export function deriveFurnitureTable(p){
 validateFurniturePart(p);const {w,h,d,y,thick,feet}=metrics(p),out=[],stool=p.meta.construction==='woodStool',rnd=k=>stableSubpartSeed(p.id,k,stool?'furniture_stool':'furniture_table');
 const add=(name,poly,z,grain,brightness,extra={})=>{
  const id=p.id+'/furniture/'+name,xs=poly.map(v=>v[0]),ys=poly.map(v=>v[1]),m={...p.meta,construction:'solid',sourceId:p.id,materialChildId:id,isSubpart:true,grainAxis:grain,uvAnchorMode:'local',widthM:Math.max(...xs)-Math.min(...xs),height:Math.max(...ys)-Math.min(...ys),depthM:z[1]-z[0],baseY:Math.min(...ys)};delete m.furnitureHost;
  out.push({sourceId:p.id,childId:id,part:{...p,id,poly,z,color:tone(p.color,brightness),seedVal:rnd(name),meta:m},furniturePart:name,...extra});
 };
 let top=[[-w/2,y+h-thick],[w/2,y+h-thick],[w/2,y+h],[-w/2,y+h]];
 top=cutExposedCorner(top,rnd('corner')>.5?2:3,.005+.006*rnd('corner-depth'));
 add(stool?'seat':'top',top,[-d/2,d/2],'x',1.04);
 // Tapered legs, broad at the tabletop and subtly slimmer at the floor.
 // Actual bottom footprint is exactly the rectangle returned above.
 for(let i=0;i<feet.length;i++){const f=feet[i],t=f.leg*.5,shift=(rnd('taper'+i)-.5)*.006;
  add('leg'+i,[[f.x0,y],[f.x1,y],[f.cx+t+shift,y+h-thick],[f.cx-t+shift,y+h-thick]],[f.z0,f.z1],'y',.83+.09*rnd('leg-tone'+i),{furnitureFoot:i});}
 return out;
}
export function furnitureHostEligible(p){
 if(!p||p.role!=='wood'||isFurnitureRecipe(p.meta?.construction)||p.meta?.roof||p.meta?.stair||p.meta?.ceiling||p.meta?.roundFloor||p.meta?.floorFit||p.meta?.openings?.length||!['solid','floorPlanks'].includes(p.meta?.construction??'solid'))return false;
 try{const f=manualTiltFrame(p),m=p.meta;return Math.abs(f.angleRad)<1e-8&&m.height>=.025&&m.height<=.35&&m.widthM>=.42&&m.depthM>=.42&&near(f.topY,m.baseY+m.height);}catch{return false;}
}
export function validateFurnitureGroups(records){
 const by=new Map(records.map(r=>[r.id,r.part]));
 for(const r of records){const p=r.part;if(!isFurnitureRecipe(p.meta?.construction)&&p.meta?.furnitureHost===undefined)continue;validateFurniturePart(p);const id=p.meta.furnitureHost;
  if(id==='platform'){if(!near(p.meta.baseY,.18))throw Error('FURNITURE_PLATFORM_HEIGHT');}
  else {const host=by.get(id);if(!furnitureHostEligible(host)||!near(p.meta.baseY,host.meta.baseY+host.meta.height))throw Error('FURNITURE_HOST_MISSING_OR_MOVED');}
 }
}
// Exact union area of clipped convex top triangles. Pairwise boundary
// intersections are events; interval union lengths are affine between them.
function unionArea(polys){
 const xs=[],edges=[];
 for(const p of polys){for(let i=0;i<p.length;i++){const a=p[i],b=p[(i+1)%p.length];xs.push(a[0]);if(Math.abs(a[0]-b[0])>1e-10){const m=(b[1]-a[1])/(b[0]-a[0]);edges.push({lo:Math.min(a[0],b[0]),hi:Math.max(a[0],b[0]),m,q:a[1]-m*a[0]});}}}
 for(let i=0;i<edges.length;i++)for(let j=i+1;j<edges.length;j++){const a=edges[i],b=edges[j];if(Math.abs(a.m-b.m)<1e-10)continue;const x=(b.q-a.q)/(a.m-b.m);if(x>Math.max(a.lo,b.lo)&&x<Math.min(a.hi,b.hi))xs.push(x);}
 const x=xs.sort((a,b)=>a-b).filter((v,i,a)=>i===0||v-a[i-1]>1e-10);
 const length=t=>{const spans=[];for(const p of polys){const y=[];for(let i=0;i<p.length;i++){const a=p[i],b=p[(i+1)%p.length];if(Math.abs(a[0]-b[0])<1e-12||t<Math.min(a[0],b[0])||t>Math.max(a[0],b[0]))continue;y.push(a[1]+(t-a[0])/(b[0]-a[0])*(b[1]-a[1]));}if(y.length>=2)spans.push([Math.min(...y),Math.max(...y)]);}
  spans.sort((a,b)=>a[0]-b[0]);let total=0,end=-Infinity;for(const [a,b] of spans){if(b<=end)continue;total+=b-Math.max(a,end);end=b;}return total;};
 let a=0;for(let i=1;i<x.length;i++)a+=(x[i]-x[i-1])*length((x[i]+x[i-1])/2);return a;
}
const topCache=new WeakMap(),worldCache=new WeakMap();
// A shaft guard belongs to the same authored floor, but is not a load-bearing
// floor slab or plank. Resolve actual child identities, never the host prefix.
function actualSupportIds(baked,hostId){
 return new Set(baked.children.filter(c=>c.sourceId===hostId&&!c.shaftRail&&(c.childId===hostId||c.floorBase===true||!!c.floorPlank)).map(c=>c.childId));
}
function topTriangles(baked,hostId,y,p,exactChild=null){
 let map=topCache.get(baked);if(!map){map=new Map();topCache.set(baked,map);}const key=hostId+'@'+y+(exactChild?'@'+exactChild:'');if(map.has(key))return map.get(key).map(t=>t.map(q=>local(p,q[0],q[1])));
 const g=baked.geometry,idx=g.index,pos=g.attributes.position,out=[],supportIds=exactChild?new Set(baked.children.filter(c=>c.sourceId===hostId&&c.childId===exactChild&&c.furniturePart==='top').map(c=>c.childId)):actualSupportIds(baked,hostId);
 for(let k=0;k<idx.count;k+=3){if(!supportIds.has(baked.childAt({faceIndex:k/3})?.childId))continue;
  const vs=[0,1,2].map(i=>idx.getX(k+i)),v=vs.map(i=>[pos.getX(i),pos.getY(i),pos.getZ(i)]);
  if(!v.every(q=>near(q[1],y)))continue;const a=v[0],b=v[1],c=v[2],ny=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]);if(ny<=1e-10)continue;
  out.push(v.map(q=>[q[0],q[2]]));
 }
 map.set(key,out);return out.map(t=>t.map(q=>local(p,q[0],q[1])));
}
export function coverageOfFurnitureTop(baked,hostId,childId,y,p,r){const tris=topTriangles(baked,hostId,y,p,childId),clips=tris.map(t=>clipRect(t,r)).filter(q=>q.length>=3&&area(q)>1e-12);return unionArea(clips)/((r.x1-r.x0)*(r.z1-r.z0));}
export function cachedFurnitureWorld(baked){let w=worldCache.get(baked);if(!w){w=compileWalkWorld(baked);worldCache.set(baked,w);}return w;}
export function tableSupport(p,records,baked){
 validateFurniturePart(p);const id=p.meta.furnitureHost,host=records.find(r=>r.id===id)?.part,feet=tableFootprints(p),coverage=[];
 if(id==='platform'){
  if(!near(p.meta.baseY,.18))throw Error('FURNITURE_PLATFORM_HEIGHT');
  for(const r of feet){for(const x of [r.x0,r.x1])for(const z of [r.z0,r.z1])if(world(p,x,z).some(v=>Math.abs(v)>5+E))throw Error('FURNITURE_FOOT_OUTSIDE');coverage.push(1);}return coverage;
 }
 if(!furnitureHostEligible(host)||!near(p.meta.baseY,host.meta.baseY+host.meta.height))throw Error('FURNITURE_HOST_MISSING_OR_MOVED');
 const tris=topTriangles(baked,id,p.meta.baseY,p),outer={x0:Math.min(...host.poly.map(q=>q[0])),x1:Math.max(...host.poly.map(q=>q[0])),z0:host.z[0],z1:host.z[1]},shaft=host.meta.floorShaft;
 for(const r of feet){
  const corners=[[r.x0,r.z0],[r.x1,r.z0],[r.x1,r.z1],[r.x0,r.z1]].map(q=>local(host,...world(p,...q)));
  if(corners.some(q=>q[0]<outer.x0-E||q[0]>outer.x1+E||q[1]<outer.z0-E||q[1]>outer.z1+E))throw Error('FURNITURE_FOOT_OUTSIDE');
  if(shaft&&area(clipRect(corners,shaft))>1e-8)throw Error('FURNITURE_FOOT_IN_SHAFT');
  const a=(r.x1-r.x0)*(r.z1-r.z0),clips=tris.map(t=>clipRect(t,r)).filter(q=>q.length>=3&&area(q)>1e-12),ratio=unionArea(clips)/a;
  if(ratio<.80-1e-6||ratio>1.0001)throw Error('FURNITURE_FOOT_UNSUPPORTED');
  coverage.push(Math.min(1,ratio));
 }
 return coverage;
}
export function validateFurnitureClearance(records,baked){
 for(const r of records)if(isFurnitureRecipe(r.part.meta?.construction))validateTableAgainst(r.part,records,baked);
}
export function validateTableAgainst(p,records,baked){
 const hostId=p.meta.furnitureHost;tableSupport(p,records,baked);const supportIds=actualSupportIds(baked,hostId);
 let worldBake=worldCache.get(baked);if(!worldBake){worldBake=compileWalkWorld(baked);worldCache.set(baked,worldBake);}
  const c=Math.cos(p.yaw),s=Math.sin(p.yaw),axes=[[c,0,-s],[0,1,0],[s,0,c]];
  // Conservative boxes for our five actual convex solids, shrunk only to
  // ignore exact face contact. Furniture never turns into one filled AABB.
  for(const q of deriveFurnitureTable(p)){
   const part=q.part,xs=part.poly.map(v=>v[0]),ys=part.poly.map(v=>v[1]),x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys),z0=part.z[0],z1=part.z[1],xz=world(p,(x0+x1)/2,(z0+z1)/2);
   const box={center:[xz[0],(y0+y1)/2,xz[1]],half:[(x1-x0)/2-.0006,(y1-y0)/2-.0006,(z1-z0)/2-.0006],axes};
   const hit=walkBoxAgainstWorld(worldBake,box,id=>id===p.id||id.startsWith(p.id+'/furniture/')||supportIds.has(id));
   if(hit)throw Error('FURNITURE_OBSTRUCTED:'+hit);
  }
}
