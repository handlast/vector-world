// A bounded convex interior slab on an actual closed near-round wall loop.
// Only the canonical parent persists. Derived triangles use the ordinary bake,
// picking, material, shadow and swept body world.
import {detectDomeWallLoops} from './roof_dome.mjs';
import {extractPartFootprint} from './connection_advisor.mjs';
import {deriveFloorPlanks} from './floor_planks.mjs';
import {deriveCeramicFloor} from './floor_ceramic.mjs';
const EPS=1e-6, finite=Number.isFinite;
const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
const close=(a,b)=>Math.abs(a-b)<=EPS;
const point=p=>Array.isArray(p)&&p.length===2&&p.every(x=>finite(x)&&Math.abs(x)<=100);
const vec=(a,b)=>point(a)&&point(b)&&a.every((x,i)=>close(x,b[i]));
export function insideRoundFloor(ring,p){return point(p)&&ring.every((a,i)=>cross(a,ring[(i+1)%ring.length],p)>=-EPS);}
function validateRing(ring){
 if(!Array.isArray(ring)||ring.length<8||ring.length>64||!ring.every(point)||!ring.every((p,i)=>cross(ring.at(i-1),p,ring[(i+1)%ring.length])>EPS)||!insideRoundFloor(ring,[0,0]))throw Error('ROUND_FLOOR_INVALID_RING');
 // Strict convex all-edges test disallows self-crossing cyclic lists.
 if(ring.some((p,i)=>ring.some(q=>cross(p,ring[(i+1)%ring.length],q)<-EPS)))throw Error('ROUND_FLOOR_NONCONVEX');
 return ring;
}
const span=(ring,k)=>2*Math.max(...ring.map(p=>Math.abs(p[k])));
export function roundFloorLoops(records){
 const by=new Map();for(const r of records){if(by.has(r.id))throw Error('ROUND_FLOOR_DUPLICATE_ID');by.set(r.id,r);}
 return detectDomeWallLoops(records).filter(loop=>{
   const walls=loop.wallIds.map(id=>by.get(id));
   const fs=walls.map(r=>extractPartFootprint(r));
   return walls.every(r=>r&&['logWall','solid','runningBond'].includes(r.part.meta?.construction??'solid')&&r.part.role!=='glass')&&
    fs.every(f=>f&&Math.abs(f.tiltRad)<EPS&&Math.abs(f.baseY-.18)<EPS&&close(f.topY,fs[0].topY))&&
    fs.every((f,i)=>f.endpoints.some(p=>fs[(i+1)%fs.length].endpoints.some(q=>Math.hypot(p[0]-q[0],p[1]-q[1])<1e-5)));
 }).map(loop=>({...loop,baseY:extractPartFootprint(by.get(loop.wallIds[0])).baseY}));
}
export function roundFloorSpecAt(records,p,{id,role='wood',color=0xa87a4d,height=.12,finish=undefined}={}){
 if(!point(p)||!['wood','tile'].includes(role)||!finite(height)||height<.04||height>.16||(finish!==undefined&&finish!=='segmented')||(finish==='segmented'&&height<.055))throw Error('ROUND_FLOOR_OPTIONS');
 const hits=roundFloorLoops(records).filter(loop=>insideRoundFloor(loop.domeRing.inner,p.map((x,i)=>x-loop.center[i])));
 if(hits.length!==1)throw Error('ROUND_FLOOR_NEEDS_ONE_LIVE_INTERIOR');
 const l=hits[0],ring=validateRing(l.domeRing.inner);
 return {id,role,color,origin:[...l.center],widthM:span(ring,0),depthM:span(ring,1),height,baseY:l.baseY,yawRad:0,construction:'roundFloor',grainAxis:'x',uvAnchorMode:'local',roundFloor:{wallIds:[...l.wallIds].sort(),inner:ring.map(p=>[...p]),...(finish?{finish}:{})}};
}
export function validateRoundFloorPart(part){
 const m=part.meta??{},cfg=m.roundFloor;
 if(m.construction!=='roundFloor'&&!cfg)return part;
 if(m.construction!=='roundFloor'||!cfg||Object.keys(cfg).some(k=>!['wallIds','inner','finish'].includes(k))||(cfg.finish!==undefined&&cfg.finish!=='segmented')||(cfg.finish==='segmented'&&m.height<.055)||m.roof||m.openings?.length||m.connections?.length||!['wood','tile'].includes(part.role)||m.height<.04||m.height>.16||!close(m.baseY,.18)||!close(part.yaw,0)||!close(part.poly[0][1],part.poly[1][1]))throw Error('ROUND_FLOOR_INVALID_PARENT');
 const ring=validateRing(cfg.inner),ids=cfg.wallIds;
 if(!Array.isArray(ids)||ids.length!==ring.length||new Set(ids).size!==ids.length||ids.some((id,i)=>typeof id!=='string'||id===part.id||!id.startsWith(part.id.split('/')[0]+'/')||(i&&ids[i-1]>=id)))throw Error('ROUND_FLOOR_BAD_HOST_IDS');
 if(!close(span(ring,0),m.widthM)||!close(span(ring,1),m.depthM))throw Error('ROUND_FLOOR_EDIT_BOUNDARY');
 return part;
}
export function validateRoundFloorGroups(records){
 const floors=records.filter(r=>r.part?.meta?.roundFloor);
 if(!floors.length)return;
 const loops=roundFloorLoops(records),keys=new Set();
 for(const {part} of floors){
  validateRoundFloorPart(part);
  const {wallIds,inner}=part.meta.roundFloor,key=wallIds.join('|');
  if(keys.has(key))throw Error('ROUND_FLOOR_DUPLICATE_HOST');keys.add(key);
  const l=loops.find(l=>JSON.stringify([...l.wallIds].sort())===JSON.stringify(wallIds));
  if(!l||!vec(l.center,part.origin)||!close(l.baseY,part.meta.baseY)||!inner.every((p,i)=>vec(p,l.domeRing.inner[i])))throw Error('ROUND_FLOOR_STALE_HOST');
 }
}
function prismFaces(ring,b,h){
 const n=ring.length;
 const A=ring.map(([x,z])=>[x,b,z]),B=ring.map(([x,z])=>[x,h,z]),faces=[];
 for(let i=1;i<n-1;i++){faces.push([A[0],A[i],A[i+1]],[B[0],B[i+1],B[i]]);}
 for(let i=0;i<n;i++){const k=(i+1)%n;faces.push([A[i],B[i],B[k]],[A[i],B[k],A[k]]);}
 return faces;
}
// Real clipping in the parent's horizontal XZ plane. Never use XY wall cuts.
const CLIP_EPS=1e-10;
const area=p=>Math.abs(p.reduce((a,v,i)=>a+v[0]*p[(i+1)%p.length][1]-v[1]*p[(i+1)%p.length][0],0))*.5;
function clean(poly){
 const out=[];for(const p of poly){if(!out.length||Math.hypot(p[0]-out.at(-1)[0],p[1]-out.at(-1)[1])>.00004)out.push(p);}
 if(out.length>1&&Math.hypot(out[0][0]-out.at(-1)[0],out[0][1]-out.at(-1)[1])<=.00004)out.pop();
 // Remove numerically collinear short faces, preserving the clipped boundary.
 let changed=true;while(changed&&out.length>=3){changed=false;for(let i=0;i<out.length;i++){if(Math.abs(cross(out.at(i-1),out[i],out[(i+1)%out.length]))<=2e-10){out.splice(i,1);changed=true;break;}}}
 return out;
}
export function clipRoundFloorConvex(poly,ring){
 let out=poly;for(let i=0;i<ring.length&&out.length;i++){const a=ring[i],b=ring[(i+1)%ring.length],next=[];
  for(let j=0;j<out.length;j++){const q=out[j],r=out[(j+1)%out.length],d=cross(a,b,q),e=cross(a,b,r),ins=d>=-CLIP_EPS,rin=e>=-CLIP_EPS;
   if(ins)next.push(q);if(ins!==rin){const t=Math.max(0,Math.min(1,d/(d-e)));next.push([q[0]+(r[0]-q[0])*t,q[1]+(r[1]-q[1])*t]);}}
  out=clean(next);
 }return out;
}
function capChild(c,ring){
 const p=c.part,[x0,x1]=[Math.min(...p.poly.map(q=>q[0])),Math.max(...p.poly.map(q=>q[0]))],[z0,z1]=p.z;
 const bottom=Math.min(...p.poly.map(q=>q[1])),top=Math.max(...p.poly.map(q=>q[1]));
 let shape=[[x0,z0],[x1,z0],[x1,z1],[x0,z1]];
 if(!c.floorBase){
  // The old recipe chooses stable tool-worn nick amount/side. Keep that
  // authored imperfection as a real small corner removal in XZ, not fake noise.
  const l=p.poly.filter(q=>Math.abs(q[1]-top)<1e-8),left=Math.min(...l.map(q=>q[0]))-x0,right=x1-Math.max(...l.map(q=>q[0]));
  if(right>CLIP_EPS)shape.splice(1,1,[x1-right,z0],[x1,z0+right]);
  if(left>CLIP_EPS)shape.splice(0,1,[x0,z0+left],[x0+left,z0]);
 }
 const contour=c.floorBase?ring:clipRoundFloorConvex(shape,ring);
 // Sub-millimetre/tiny edge fragments belong to the continuous base/grout.
 // No unsupported holes and no hidden replacement with an enclosing box.
 if(contour.length<3||area(contour)<.000025)return null;
 // Use a stable fan with the greatest minimum actual triangle area; this
 // avoids near-tangent edge needles without sacrificing an entire plank.
 let fan=contour;
 if(!c.floorBase){let best=-1;for(let i=0;i<contour.length;i++){const q=contour.slice(i).concat(contour.slice(0,i));let score=Infinity;for(let j=1;j<q.length-1;j++)score=Math.min(score,Math.abs(cross(q[0],q[j],q[j+1])));if(score>best){best=score;fan=q;}}}
 const faces=prismFaces(fan,bottom,top);
 if(faces.some(t=>{const u=t[1].map((x,i)=>x-t[0][i]),v=t[2].map((x,i)=>x-t[0][i]);return Math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])<=1e-10;}))throw Error('ROUND_FLOOR_FINISH_DEGENERATE');
 return {...c,roundFloor:true,roundFloorContour:contour,part:{...p,roundFloorFaces:faces,meta:{...p.meta,construction:'roundFloor',isSubpart:true}}};
}
export function deriveRoundFloor(part,{maxChildren=256}={}){
 validateRoundFloorPart(part);
 if(!Number.isSafeInteger(maxChildren)||maxChildren<1||maxChildren>256)throw Error('ROUND_FLOOR_BUDGET_INVALID');
 const ring=part.meta.roundFloor.inner;
 if(part.meta.roundFloor.finish==='segmented'){
  const rect={...part,meta:{...part.meta,construction:part.role==='wood'?'floorPlanks':'ceramicFloor'}};delete rect.meta.roundFloor;
  const all=(part.role==='wood'?deriveFloorPlanks:deriveCeramicFloor)(rect,{maxChildren});
  const base=capChild(all[0],ring);if(!base)throw Error('ROUND_FLOOR_INVALID_BASE');
  const children=[base,...all.slice(1).map(c=>capChild(c,ring)).filter(Boolean)];
  if(children.length<2||children.length>maxChildren)throw Error('ROUND_FLOOR_FINISH_EMPTY_OR_BUDGET');
  return children;
 }
 const faces=prismFaces(ring,part.meta.baseY,part.meta.baseY+part.meta.height);
 const childId=part.id+'/derived/round_floor';
 return [{sourceId:part.id,childId,floorBase:true,roundFloor:true,part:{...part,id:childId,roundFloorFaces:faces,meta:{...part.meta,isSubpart:true,sourceId:part.id,materialChildId:'round_floor'}}}];
}
export function previewRoundFloor(board,point,options,opts){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead)throw Error('ROUND_FLOOR_STALE_PREVIEW');
 const spec=roundFloorSpecAt(board.list(),point,options);
 return board.previewCreateBatch([spec],opts);
}

// Actual visible indexed geometry must be the identical parent stream after
// the full-board bake. 'color' is a preview-only alias of native aCol;
// aLogSurface may be implicitly zero in the isolated preview.
export function assertRoundFloorGeometry(ghost,baked,parentId){
 const actual=baked.geometry,keys=[...new Set([...Object.keys(ghost.attributes),...Object.keys(actual.attributes)])].filter(k=>k!=='color').sort();
 if(keys.some(k=>(!ghost.attributes[k]||!actual.attributes[k])&&k!=='aLogSurface'))throw Error('ROUND_FLOOR_GHOST_ATTRIBUTE_DRIFT');
 let n=0;
 for(let i=0;i<actual.index.count;i+=3){
  if(baked.childAt({faceIndex:i/3})?.sourceId!==parentId)continue;
  for(let k=0;k<3;k++){
   if(n>=ghost.index.count)throw Error('ROUND_FLOOR_GHOST_INDEX_DRIFT');
   const x=ghost.index.getX(n++),y=actual.index.getX(i+k);
   for(const key of keys){const a=ghost.attributes[key],b=actual.attributes[key],size=a?.itemSize??b?.itemSize;
    if(a&&b&&a.itemSize!==b.itemSize)throw Error('ROUND_FLOOR_GHOST_ATTRIBUTE_DRIFT');
    for(let q=0;q<size;q++)if(!Object.is(a?a.array[x*size+q]:0,b?b.array[y*size+q]:0))throw Error('ROUND_FLOOR_GHOST_BUFFER_DRIFT');}
  }
 }
 if(n!==ghost.index.count||n<3)throw Error('ROUND_FLOOR_GHOST_INDEX_DRIFT');
 return {same:true,triangles:n/3};
}
