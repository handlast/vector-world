// Only a rectangular upper room-brush wall on one authored timber plank slab.
// Existing single-face placement and free-building rules remain unchanged.
import {floorShaftFrame,validateFloorShaftPart,deriveFloorWithShaft} from './floor_shaft.mjs';
import {deriveFloorPlanks} from './floor_planks.mjs';
const E=1e-6,near=(a,b)=>Math.abs(a-b)<=Math.max(3e-6,Math.abs(b)*2**-21);
const local=(p,x,z)=>{const c=Math.cos(p.yaw),s=Math.sin(p.yaw),dx=x-p.origin[0],dz=z-p.origin[1];return [c*dx-s*dz,s*dx+c*dz];};
const world=(p,x,z)=>{const c=Math.cos(p.yaw),s=Math.sin(p.yaw);return [p.origin[0]+c*x+s*z,p.origin[1]-s*x+c*z];};
const area=p=>Math.abs(p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-a[1]*b[0]},0))/2;
function clipRect(poly,r){for(const [k,v,plus] of [[0,r.x0,true],[0,r.x1,false],[1,r.z0,true],[1,r.z1,false]]){let out=[];const inside=p=>plus?p[k]>=v:p[k]<=v;for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],ai=inside(a),bi=inside(b);if(ai)out.push(a);if(ai!==bi){const t=(v-a[k])/(b[k]-a[k]);out.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);}}poly=out;}return poly;}

// Exact planar union of the clipped physical triangles. Midpoint interval
// lengths are affine between vertex/intersection event coordinates.
function unionArea(polys){
 const xs=[],edges=[];
 for(const p of polys)for(let i=0;i<p.length;i++){const a=p[i],b=p[(i+1)%p.length];xs.push(a[0]);if(Math.abs(a[0]-b[0])>1e-10){const m=(b[1]-a[1])/(b[0]-a[0]);edges.push({lo:Math.min(a[0],b[0]),hi:Math.max(a[0],b[0]),m,q:a[1]-m*a[0]});}}
 for(let i=0;i<edges.length;i++)for(let j=i+1;j<edges.length;j++){const a=edges[i],b=edges[j];if(Math.abs(a.m-b.m)<1e-10)continue;const x=(b.q-a.q)/(a.m-b.m);if(x>Math.max(a.lo,b.lo)&&x<Math.min(a.hi,b.hi))xs.push(x);}
 const x=xs.sort((a,b)=>a-b).filter((v,i,a)=>!i||v-a[i-1]>1e-10);
 function length(t){const spans=[];for(const p of polys){const y=[];for(let i=0;i<p.length;i++){const a=p[i],b=p[(i+1)%p.length];if(Math.abs(a[0]-b[0])<1e-12||t<Math.min(a[0],b[0])||t>Math.max(a[0],b[0]))continue;y.push(a[1]+(t-a[0])/(b[0]-a[0])*(b[1]-a[1]));}if(y.length>=2)spans.push([Math.min(...y),Math.max(...y)]);}spans.sort((a,b)=>a[0]-b[0]);let total=0,end=-Infinity;for(const [a,b] of spans){if(b<=end)continue;total+=b-Math.max(a,end);end=b;}return total;}
 let a=0;for(let i=1;i<x.length;i++)a+=(x[i]-x[i-1])*length((x[i]+x[i-1])/2);return a;
}
function realFloorTriangles(baked,id,top,subTop){
 const geom=baked.geometry,ix=geom.index,pos=geom.attributes.position,out={plank:[],substrate:[]};
 for(let k=0;k<ix.count;k+=3){const c=baked.childAt({faceIndex:k/3});if(!c||c.sourceId!==id||c.shaftRail||(!c.floorBase&&!c.floorPlank))continue;
  const v=[0,1,2].map(i=>{const j=ix.getX(k+i);return [pos.getX(j),pos.getY(j),pos.getZ(j)]}),y=c.floorBase?subTop:top;
  if(!v.every(q=>near(q[1],y)))continue;
  const [a,b,d]=v,ny=(b[2]-a[2])*(d[0]-a[0])-(b[0]-a[0])*(d[2]-a[2]);if(ny<=1e-10)continue;
  out[c.floorBase?'substrate':'plank'].push(v.map(q=>[q[0],q[2]]));
 }
 return out;
}
const cache=new WeakMap();
export function upperRoomWallSupport(board,baked,spec,host){
 if(host?.kind!=='member'||typeof host.id!=='string'||!board.has(host.id))throw Error('UPPER_WALL_HOST_REQUIRED');
 const rec=board.get(host.id),p=rec.part;
 if(p?.meta?.construction!=='floorPlanks')throw Error('UPPER_WALL_NOT_PLANK_FLOOR');
 validateFloorShaftPart(p);const f=floorShaftFrame(p);
 // Only source-bound actual upper-level planks at the authoritative top,
 // never railing, stair, roof, other parent, or stale/falsely elevated hit.
 const chosen=baked.children.find(c=>c.childId===host.childId&&c.sourceId===host.id&&c.floorPlank&&!c.shaftRail);
 if(!chosen||rec.version!==host.version||rec.generation!==host.generation||!near(host.topY,f.top)||!near(spec.baseY,f.top))throw Error('UPPER_WALL_STALE_OR_WRONG_HOST');
 if(!['solid','slats','runningBond','precast','thinRibs','openFrame','glazedFrame','logWall'].includes(spec.construction)||!Array.isArray(spec.origin)||spec.origin.length!==2||!spec.origin.every(Number.isFinite)||![spec.widthM,spec.depthM,spec.height,spec.yawRad].every(Number.isFinite)||spec.widthM<.5||spec.depthM<.04||spec.depthM>.55||spec.height<1||spec.height>5)throw Error('UPPER_WALL_SPEC');
 const part={yaw:spec.yawRad,origin:spec.origin},r={x0:-spec.widthM/2,x1:spec.widthM/2,z0:-spec.depthM/2,z1:spec.depthM/2};
 const corners=[[r.x0,r.z0],[r.x1,r.z0],[r.x1,r.z1],[r.x0,r.z1]].map(q=>local(p,...world(part,...q)));
 if(corners.some(q=>q[0]<f.x0-E||q[0]>f.x1+E||q[1]<f.z0-E||q[1]>f.z1+E))throw Error('UPPER_WALL_OUTSIDE_FLOOR');
 if(p.meta.floorShaft&&area(clipRect(corners,p.meta.floorShaft))>1e-8)throw Error('UPPER_WALL_OVER_SHAFT');
 let map=cache.get(baked);if(!map){map=new Map();cache.set(baked,map);}
 const subTop=f.top-Math.min(.027,(f.top-f.base)*.42),key=host.id+'@'+f.top;
 const stamp=JSON.stringify(p)+'/'+baked.geometry.attributes.position.version+'/'+baked.geometry.index.version,old=map.get(key);
 if(!old||old.stamp!==stamp){
  const current=(p.meta.floorShaft?deriveFloorWithShaft(p):deriveFloorPlanks(p)).filter(c=>c.floorBase||c.floorPlank),actual=baked.children.filter(c=>c.sourceId===host.id&&(c.floorBase||c.floorPlank));
  if(JSON.stringify(current.map(c=>c.part))!==JSON.stringify(actual.map(c=>c.part)))throw Error('UPPER_WALL_STALE_BAKE');
  map.set(key,{stamp,tris:realFloorTriangles(baked,host.id,f.top,subTop)});
 }
 const tris=map.get(key).tris,A=spec.widthM*spec.depthM;
 // The floor compiler emits disjoint real horizontal plank/continuous
 // substrate top triangles. Area sum is exact because shared boundaries
 // have zero area; reject excess area (duplicated or invalid source).
 const coverage=kind=>{const clips=tris[kind].map(t=>clipRect(t.map(q=>local(part,...q)),r)).filter(q=>q.length>=3&&area(q)>1e-12),u=unionArea(clips),sum=clips.reduce((n,q)=>n+area(q),0);if(sum-u>A*2e-5)throw Error('UPPER_WALL_DUPLICATED_SUPPORT');return u/A;};
 const substrate=coverage('substrate'),planks=coverage('plank');
 if(substrate<1-2e-5||substrate>1+2e-5||planks<.90-E||planks>1+2e-5)throw Error('UPPER_WALL_REAL_SUPPORT_REQUIRED');
 return Object.freeze({sourceId:host.id,top:f.top,substrate,planks});
}
