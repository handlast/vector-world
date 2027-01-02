// Bounded straight stairs between actual ground and a live upright solid
// landing. One authored parent, real convex solid steps, no invisible ramp.
import {manualTiltFrame} from './manual_tilt.mjs';
import {readBeamSupport} from './beam_span.mjs';
import {compileWalkWorld,RAT_WALK_BODY} from './walk_collision.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const EPS=2e-5,FLOOR=.18,WIDTH=.82,MIN_TREAD=.32,MAX_RISE=.16,LANDING=.58,MAX_H=1.92;
const finite2=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),sub=(a,b)=>a.map((v,i)=>v-b[i]),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=a=>{const n=Math.hypot(...a);return n>1e-9?a.map(x=>x/n):null};
const near=(a,b)=>Math.abs(a-b)<=EPS;
const count=h=>Math.ceil((h-1e-9)/MAX_RISE);
const axisXZ=(f,k)=>[f.axis[k][0],f.axis[k][2]];
const axes=p=>{const f=manualTiltFrame(p);return {f,u:axisXZ(f,'x'),v:axisXZ(f,'z')}};
const world=(p,u,v,x,z)=>p.map((a,i)=>a+u[i]*x+v[i]*z);
function landingFrame(p){
 if(!p||p.role==='glass'||p.meta?.roof||p.meta?.openings?.length||!['solid',undefined].includes(p.meta?.construction)||p.meta?.stair)throw Error('STAIR_LANDING_UNSUPPORTED');
 const {f,u,v}=axes(p),{widthM:w,depthM:d,height:h}=f.dimensions;
 if(Math.abs(f.angleRad)>EPS||!near(f.lowestY,FLOOR)||h<.30-EPS||h>MAX_H+EPS||w<LANDING-EPS||d<LANDING-EPS)throw Error('STAIR_LANDING_GEOMETRY');
 return {f,u,v,w,d,h};
}
function stairFrame(part){
 const {f,u,v}=axes(part),{widthM:L,height:H,depthM:W}=f.dimensions,n=count(H),t=L/n;
 if(Math.abs(f.angleRad)>EPS||!near(f.lowestY,FLOOR)||!near(W,WIDTH)||H<.30-EPS||H>MAX_H+EPS||n<2||n>12||t<MIN_TREAD-EPS||t>.85+EPS)throw Error('STAIR_DIMENSIONS');
 const start=world(part.origin,u,v,-L/2,0),end=world(part.origin,u,v,L/2,0);
 for(const x of [-L/2-LANDING,L/2])for(const z of [-W/2,W/2])if(world(part.origin,u,v,x,z).some(c=>Math.abs(c)>4.62+EPS))throw Error('STAIR_OUTSIDE_GROUND');
 return {f,u,v,L,H,W,n,t,start,end};
}
export function validateStairPart(part){
 const m=part.meta??{},cfg=m.stair;
 if(m.construction!=='stair'&&!cfg)return part;
 if(m.construction!=='stair'||!cfg||Object.keys(cfg).length!==1||typeof cfg.upperId!=='string'||cfg.upperId===part.id||!cfg.upperId.startsWith(part.id.split('/')[0]+'/')||part.role!=='wood'||m.roof||m.openings?.length||m.connections?.length||m.roundFloor)throw Error('STAIR_INVALID_PARENT');
 stairFrame(part);return part;
}
function binding(part,host){
 validateStairPart(part);const s=stairFrame(part),l=landingFrame(host);
 if(!near(s.H,l.h))throw Error('STAIR_LANDING_HEIGHT_CHANGED');
 const rel=sub(s.end,host.origin),a=dot(rel,l.u),b=dot(rel,l.v),dx=dot(s.u,l.u),dz=dot(s.u,l.v);
 let lat,half,run;
 if(near(Math.abs(dx),1)&&near(dz,0)&&near(a,-Math.sign(dx)*l.w/2)){lat=b;half=l.d/2;run=l.w;}
 else if(near(Math.abs(dz),1)&&near(dx,0)&&near(b,-Math.sign(dz)*l.d/2)){lat=a;half=l.w/2;run=l.d;}
 else throw Error('STAIR_LANDING_ALIGNMENT_CHANGED');
 if(Math.abs(lat)+s.W/2>half-EPS||run<LANDING-EPS)throw Error('STAIR_LANDING_WIDTH');
 for(const z of [-s.W/2,s.W/2])if(world(s.end,s.u,s.v,LANDING,z).some(c=>Math.abs(c)>4.62+EPS))throw Error('STAIR_OUTSIDE_LANDING');
 return s;
}
export function validateStairGroups(records){
 const by=new Map(records.map(r=>[r.id,r.part]));
 for(const r of records){const p=r.part;if(p.meta?.stair||p.meta?.construction==='stair'){const h=by.get(p.meta?.stair?.upperId);if(!h)throw Error('STAIR_MISSING_LANDING');binding(p,h);}}
}
export function deriveStair(part){
 validateStairPart(part);const s=stairFrame(part),[x0,y0]=part.poly[0];
 return Array.from({length:s.n},(_,i)=>{
  const a=x0+i*s.t,b=i===s.n-1?part.poly[1][0]:x0+(i+1)*s.t,y=y0+s.H*(i+1)/s.n,id=part.id+'/step/'+i;
  const poly=[[a,y0],[b,y0],[b,y],[a,y]],seed=stableSubpartSeed(part.id,id,'stair');
  return {sourceId:part.id,childId:id,stairStep:i,part:{...part,id,poly,seedVal:seed,meta:{widthM:b-a,height:y-y0,depthM:s.W,baseY:y0,yawRad:part.yaw,origin:part.origin,construction:'solid',grainAxis:'x',uvAnchorMode:'local',surfaceFinish:part.meta.surfaceFinish??defaultSurfaceFinish('wood'),sourceId:part.id,materialChildId:id,isSubpart:true}}};
 });
}
function box(origin,u,v,a,b,y0,y1,w){
 const vertices=[];for(const x of [a,b])for(const z of [-w/2,w/2])for(const y of [y0,y1]){const [X,Z]=world(origin,u,v,x,z);vertices.push([X,y,Z]);}
 return {vertices,lo:[0,1,2].map(i=>Math.min(...vertices.map(p=>p[i]))),hi:[0,1,2].map(i=>Math.max(...vertices.map(p=>p[i]))),axes:[[...u.slice(0,1),0,u[1]],[0,1,0],[...v.slice(0,1),0,v[1]]]};
}
function overlap(b,s){
 if([0,1,2].some(i=>Math.min(b.hi[i],s.box.hi[i])-Math.max(b.lo[i],s.box.lo[i])<=EPS))return false;
 if(!s.convex)throw Error('STAIR_COMPLEX_CLEARANCE_WAIT');
 const candidates=[...b.axes,...s.faces];
 for(const a of b.axes)for(const e of s.edges){const n=unit(cross(a,e));if(n)candidates.push(n);}
 for(const a of candidates){const x=b.vertices.map(p=>dot(a,p)),y=s.vertices.map(p=>dot(a,p));if(Math.min(Math.max(...x),Math.max(...y))-Math.max(Math.min(...x),Math.min(...y))<=EPS)return false;}
 return true;
}
export function validateStairClearance(records,baked){
 if(!records.some(r=>r.part.meta?.stair))return;
 const w=compileWalkWorld(baked),owner=new Map(baked.children.map(c=>[c.childId,c.sourceId]));
 for(const r of records){const p=r.part;if(!p.meta?.stair)continue;
  const s=stairFrame(p),boxes=[],top=FLOOR+s.H,free=RAT_WALK_BODY.height+.06;
  for(let i=0;i<s.n;i++)boxes.push(box(s.start,s.u,s.v,s.t*i,s.t*(i+1),FLOOR,FLOOR+s.H*(i+1)/s.n+free,s.W));
  boxes.push(box(s.start,s.u,s.v,-LANDING,0,FLOOR,FLOOR+free,s.W),box(s.start,s.u,s.v,s.L,s.L+LANDING,top,top+free,s.W));
  // Reject actual interfering geometry, not AABB-only broad phase. Own
  // stairs ignored; the landing only touches the corridor at allowed planes.
  for(const b of boxes)for(const solid of w.query(b.lo[0],b.lo[2],b.hi[0],b.hi[2]))if(owner.get(solid.id)!==p.id&&overlap(b,solid))throw Error('STAIR_OBSTRUCTED');
  // Landing surface must actually exist as a genuine flat top from the bake.
  const landing=w.solids.find(x=>x.id===p.meta.stair.upperId);
  if(!landing||!landing.convex||!landing.triangles.some(t=>t.n[1]>.999999&&t.v.every(v=>near(v[1],top))))throw Error('STAIR_REAL_LANDING_REQUIRED');
 }
}
export function planDirectStair(board,baked,start,upper,{id,expectedRevision}){
 if(board.revision!==expectedRevision||!start?.host||start.host.kind!=='platform'||start.host.id!=='platform'||!near(start.host.topY,FLOOR)||!finite2(start.pointXZ)||!upper?.host||!finite2(upper.pointXZ))throw Error('STAIR_GROUND_AND_LANDING_REQUIRED');
 if(baked.counts.size!==board.list().length||board.list().some(r=>!baked.counts.has(r.id)))throw Error('STAIR_STALE_BAKE');
 const a=start.pointXZ,b=upper.pointXZ;
 if(board.has(id)||a.some(x=>Math.abs(x)>4.62))throw Error('STAIR_INVALID_START');
 const support=readBeamSupport(board,baked,upper.host,b,expectedRevision),h=support.record.part,l=landingFrame(h);
 const realHost=baked.children.find(c=>c.childId===h.id&&c.sourceId===h.id);if(!realHost||JSON.stringify(realHost.part)!==JSON.stringify(h))throw Error('STAIR_STALE_BAKE');
 const d=sub(a,h.origin),e=sub(b,h.origin),A=dot(d,l.u),B=dot(d,l.v),E=dot(e,l.u),F=dot(e,l.v);
 const outsideX=Math.abs(A)>l.w/2+EPS,outsideZ=Math.abs(B)>l.d/2+EPS;
 if(outsideX===outsideZ)throw Error('STAIR_STRAIGHT_ALIGNMENT');
 const sign=outsideX?Math.sign(A):Math.sign(B),u=(outsideX?l.u:l.v).map(v=>-sign*v),v=[-u[1],u[0]],lat=outsideX?B:A,upperLat=outsideX?F:E;
 if(Math.abs(lat-upperLat)>.42)throw Error('STAIR_END_NOT_ALIGNED');
 const run=outsideX?Math.abs(A)-l.w/2:Math.abs(B)-l.d/2;
 const end=world(a,u,v,run,0),origin=world(a,u,v,run/2,0);
 const spec={id,role:'wood',color:0xa4774c,construction:'stair',stair:{upperId:h.id},widthM:run,depthM:WIDTH,height:l.h,baseY:FLOOR,origin,yawRad:Math.atan2(-u[1],u[0])||0,uvAnchorMode:'local',grainAxis:'x'};
 return {spec,start:[...a],end,levels:count(l.h),rise:l.h/count(l.h),tread:run/count(l.h)};
}
