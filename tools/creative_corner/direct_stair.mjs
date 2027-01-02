import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {floorShaftFrame,deriveFloorWithShaft,validateFloorShaftPart} from './floor_shaft.mjs';
import {deriveFloorPlanks} from './floor_planks.mjs';
// Bounded straight stairs between actual ground and a live upright solid
// landing. One authored parent, real convex solid steps, no invisible ramp.
import {manualTiltFrame} from './manual_tilt.mjs';
import {readBeamSupport} from './beam_span.mjs';
import {compileWalkWorld,RAT_WALK_BODY,supportHeight} from './walk_collision.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const MAX_STORY_H=2.65,MAX_STORY_STEPS=17;
const SWITCH_GAP=.08,SWITCH_PLATFORM=.76,SWITCH_DEPTH=2*.82+SWITCH_GAP;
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
 const story=part.meta?.stair?.story===true,base=f.lowestY;
 if(part.meta?.stair?.lowerId ? (!story||base<.5-EPS) : !near(base,FLOOR))throw Error('STAIR_BASE_LEVEL');
 if(part.meta?.stair?.turn==='u')return switchFrame(part,f,u,v);
 if(Math.abs(f.angleRad)>EPS||!near(W,WIDTH)||H<.30-EPS||H>(story?MAX_STORY_H:MAX_H)+EPS||n<2||n>(story?MAX_STORY_STEPS:12)||t<MIN_TREAD-EPS||t>.85+EPS)throw Error('STAIR_DIMENSIONS');
 if(story&&(!near(part.poly[0][0],-L/2)||!near(part.poly[1][0],L/2)||!near(part.z[0],-W/2)||!near(part.z[1],W/2)))throw Error('STAIR_STORY_LOCAL_FRAME');
 const start=world(part.origin,u,v,-L/2,0),end=world(part.origin,u,v,L/2,0);
 for(const x of [-L/2-LANDING,L/2])for(const z of [-W/2,W/2])if(world(part.origin,u,v,x,z).some(c=>Math.abs(c)>4.62+EPS))throw Error('STAIR_OUTSIDE_GROUND');
 return {f,u,v,L,H,W,n,t,start,end,base};
}
export function validateStairPart(part){
 const m=part.meta??{},cfg=m.stair;
 if(m.construction!=='stair'&&!cfg)return part;
 if(m.construction!=='stair'||!cfg||Object.keys(cfg).some(k=>!['upperId','story','turn','hand','lowerId'].includes(k))||(cfg.story!==undefined&&cfg.story!==true)||(cfg.turn!==undefined&&(cfg.turn!=='u'||cfg.story!==true||![1,-1].includes(cfg.hand)))||(cfg.turn===undefined&&cfg.hand!==undefined)||(cfg.lowerId!==undefined&&(cfg.story!==true||typeof cfg.lowerId!=='string'||cfg.lowerId===cfg.upperId||cfg.lowerId===part.id||!cfg.lowerId.startsWith(part.id.split('/')[0]+'/')))||typeof cfg.upperId!=='string'||cfg.upperId===part.id||!cfg.upperId.startsWith(part.id.split('/')[0]+'/')||part.role!=='wood'||m.roof||m.openings?.length||m.connections?.length||m.roundFloor)throw Error('STAIR_INVALID_PARENT');
 stairFrame(part);return part;
}
// Paired equal flights, full platform, one canonical part. No elevated-start or
// arbitrary doglegs in this bounded first release; same actual tread limit.
function switchFrame(p,f,u,v){
 const {widthM:L,height:H,depthM:W}=f.dimensions,n=count(H),half=n/2,run=L-SWITCH_PLATFORM,t=run/half,hand=p.meta.stair.hand,base=f.lowestY;
 if(!p.meta.stair.story||![1,-1].includes(hand)||Math.abs(f.angleRad)>EPS||!near(W,SWITCH_DEPTH)||H<=MAX_H+EPS||H>MAX_STORY_H+EPS||n%2||n<12||n>16||t<MIN_TREAD-EPS||t>.40+EPS||!near(p.poly[0][0],-L/2)||!near(p.poly[1][0],L/2)||!near(p.z[0],-W/2)||!near(p.z[1],W/2))throw Error('STAIR_SWITCH_DIMENSIONS');
 const z=(WIDTH+SWITCH_GAP)/2,lower=z*hand,upper=-lower,x=-L/2,start=world(p.origin,u,v,x,lower),end=world(p.origin,u,v,x,upper),middle=world(p.origin,u,v,x+run+SWITCH_PLATFORM/2,0);
 for(const a of [x-LANDING,L/2])for(const b of [-W/2,W/2])if(world(p.origin,u,v,a,b).some(c=>Math.abs(c)>4.62+EPS))throw Error('STAIR_OUTSIDE_GROUND');
 return {f,u,v,L,H,W,n,t,start,end,middle,lower,upper,half,run,x,turn:'u',hand,base};
}
function switchBinding(p,s,l){
 const [a,b]=localXZ(s.end,l),[c,d]=localXZ(s.start,l),dx=dot(s.u,l.u),dz=dot(s.u,l.v),h=l.c;
 let lat,lo,hi,run,span;
 if(near(Math.abs(dx),1)&&near(dz,0)&&near(a,dx>0?h.x0:h.x1)){lat=b;lo=h.z0;hi=h.z1;run=dx>0?h.x0-l.x0:l.x1-h.x1;span=h.x1-h.x0;}
 else if(near(Math.abs(dz),1)&&near(dx,0)&&near(b,dz>0?h.z0:h.z1)){lat=a;lo=h.x0;hi=h.x1;run=dz>0?h.z0-l.z0:l.z1-h.z1;span=h.z1-h.z0;}
 else throw Error('STAIR_SWITCH_ALIGNMENT');
 // The selected physical shaft must expose the complete ascending upper lane,
 // and preserve real top landing and both floor-side approach lanes.
 if(lat-WIDTH/2<lo+.02-EPS||lat+WIDTH/2>hi-.02+EPS||run<LANDING-EPS||span<s.run-EPS)throw Error('STAIR_SWITCH_SHAFT');
 for(const x of [s.x-LANDING,s.L/2])for(const z of [-s.W/2,s.W/2]){const q=localXZ(world(p.origin,s.u,s.v,x,z),l);if(q[0]<l.x0-EPS||q[0]>l.x1+EPS||q[1]<l.z0-EPS||q[1]>l.z1+EPS)throw Error('STAIR_SWITCH_ROOM_FIT');}
 return s;
}
function storyFrame(host,base=FLOOR){
 validateFloorShaftPart(host);if(!host?.meta?.floorShaft)throw Error('STAIR_REQUIRES_SHAFT');
 const f=floorShaftFrame(host),a=axes(host),c=host.meta.floorShaft;
 if(f.top-base<=MAX_H+EPS||f.top-base>MAX_STORY_H+EPS)throw Error('STAIR_STORY_HEIGHT');
 return {...f,u:a.u,v:a.v,c,origin:host.origin};
}
function localXZ(p,l){const q=sub(p,l.origin);return [dot(q,l.u),dot(q,l.v)];}
function storySide(l,start,end,dir){
 const [a,b]=localXZ(end,l),dx=dot(dir,l.u),dz=dot(dir,l.v),c=l.c;
 let lat,lo,hi,run;
 if(near(Math.abs(dx),1)&&near(dz,0)&&near(a,dx>0?c.x1:c.x0)){lat=b;lo=c.z0;hi=c.z1;run=dx>0?l.x1-c.x1:c.x0-l.x0;}
 else if(near(Math.abs(dz),1)&&near(dx,0)&&near(b,dz>0?c.z1:c.z0)){lat=a;lo=c.x0;hi=c.x1;run=dz>0?l.z1-c.z1:c.z0-l.z0;}
 else throw Error('STAIR_SHAFT_ALIGNMENT');
 if(lat-WIDTH/2<lo+.02-EPS||lat+WIDTH/2>hi-.02+EPS||run<LANDING-EPS)throw Error('STAIR_SHAFT_LANDING_WIDTH');
 const q=localXZ(start,l);
 if(q[0]>c.x0&&q[0]<c.x1&&q[1]>c.z0&&q[1]<c.z1)throw Error('STAIR_SHAFT_START_IN_HOLE');
 return true;
}
// Upper stair base requires a complete real timber floor source, not any
// overlapping projected rectangle, stair top, beam, roof or shallow sliver.
// Each rectangle is convex and checked in the actual lower source local frame.
function lowerFrame(p){
 if(!p)throw Error('STAIR_LOWER_MISSING');validateFloorShaftPart(p);
 const f=floorShaftFrame(p),a=axes(p);return {...f,u:a.u,v:a.v,c:p.meta.floorShaft??null,origin:p.origin};
}
function lowerPolygons(p,s){
 // Separate actual full support footprint and the necessary approach. For
 // folded stair the lower approach exists on only the lower lane.
 const lower= s.turn==='u'?s.lower:0,x=-s.L/2;
 return [[x,s.L/2,-s.W/2,s.W/2],[x-LANDING,x,lower-WIDTH/2,lower+WIDTH/2]];
}
function lowerBinding(p,s,lower){
 const l=lowerFrame(lower);
 if(!near(l.top,s.base))throw Error('STAIR_LOWER_HEIGHT_CHANGED');
 for(const [a,b,c,d] of lowerPolygons(p,s)){
  const poly=[[a,c],[b,c],[b,d],[a,d]].map(([x,z])=>localXZ(world(p.origin,s.u,s.v,x,z),l));
  if(poly.some(q=>q[0]<l.x0-EPS||q[0]>l.x1+EPS||q[1]<l.z0-EPS||q[1]>l.z1+EPS))throw Error('STAIR_LOWER_SUPPORT_FOOTPRINT');
  if(l.c){
   const q=l.c,hole=[[q.x0,q.z0],[q.x1,q.z0],[q.x1,q.z1],[q.x0,q.z1]],normals=[[1,0],[0,1],unit(sub(poly[1],poly[0])),unit(sub(poly[3],poly[0]))];
   if(normals.every(n=>{const a=poly.map(p=>dot(p,n)),b=hole.map(p=>dot(p,n));return Math.min(Math.max(...a),Math.max(...b))-Math.max(Math.min(...a),Math.min(...b))>EPS;}))throw Error('STAIR_LOWER_SHAFT_UNSUPPORTED');
  }
 }
 return l;
}
function binding(part,host,lower){
 validateStairPart(part);const s=stairFrame(part);
 if(part.meta.stair.story===true){const l=storyFrame(host,s.base);if(!near(s.H,l.top-s.base))throw Error('STAIR_LANDING_HEIGHT_CHANGED');if(part.meta.stair.lowerId)lowerBinding(part,s,lower);if(s.turn==='u')return switchBinding(part,s,l);storySide(l,s.start,s.end,s.u);return s;}
 const l=landingFrame(host);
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
 for(const r of records){const p=r.part;if(p.meta?.stair||p.meta?.construction==='stair'){const h=by.get(p.meta?.stair?.upperId);if(!h)throw Error('STAIR_MISSING_LANDING');binding(p,h,p.meta.stair.lowerId?by.get(p.meta.stair.lowerId):null);}}
}
export function deriveStair(part){
 validateStairPart(part);const s=stairFrame(part),[x0,y0]=part.poly[0];
 if(s.turn==='u')return deriveSwitch(part,s);
 return Array.from({length:s.n},(_,i)=>{
  const a=x0+i*s.t,b=i===s.n-1?part.poly[1][0]:x0+(i+1)*s.t,y=y0+s.H*(i+1)/s.n,id=part.id+'/step/'+i;
  const poly=[[a,y0],[b,y0],[b,y],[a,y]],seed=stableSubpartSeed(part.id,id,'stair');
  return {sourceId:part.id,childId:id,stairStep:i,part:{...part,id,poly,seedVal:seed,meta:{widthM:b-a,height:y-y0,depthM:s.W,baseY:y0,yawRad:part.yaw,origin:part.origin,construction:'solid',grainAxis:'x',uvAnchorMode:'local',surfaceFinish:part.meta.surfaceFinish??defaultSurfaceFinish('wood'),sourceId:part.id,materialChildId:id,isSubpart:true}}};
 });
}
function deriveSwitch(p,s){
 const row=(id,a,b,z0,z1,y,step,landing=false)=>{const childId=p.id+'/'+id,poly=[[a,s.base],[b,s.base],[b,y],[a,y]];return {sourceId:p.id,childId,stairStep:step,...(landing?{stairLanding:true}:{}),part:{...p,id:childId,poly,z:[z0,z1],seedVal:stableSubpartSeed(p.id,childId,'stair_u'),meta:{widthM:b-a,height:y-s.base,depthM:z1-z0,baseY:s.base,yawRad:p.yaw,origin:p.origin,construction:'solid',grainAxis:'x',uvAnchorMode:'local',surfaceFinish:p.meta.surfaceFinish??defaultSurfaceFinish('wood'),sourceId:p.id,materialChildId:childId,isSubpart:true}}};};
 const a=[];for(let i=0;i<s.half;i++){const lo=s.x+s.t*i,hi=s.x+s.t*(i+1);a.push(row('lower/'+i,lo,hi,s.lower-WIDTH/2,s.lower+WIDTH/2,s.base+s.H*(i+1)/s.n,i));a.push(row('upper/'+i,lo,hi,s.upper-WIDTH/2,s.upper+WIDTH/2,s.base+s.H*(s.n-i)/s.n,s.n-1-i));}
 a.push(row('middle-platform',s.x+s.run,s.L/2,-s.W/2,s.W/2,s.base+s.H/2,s.half,true));return a;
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
  const s=stairFrame(p),boxes=[],top=s.base+s.H,free=RAT_WALK_BODY.height+.06;
  if(s.turn==='u'){
   for(let i=0;i<s.half;i++){boxes.push(box(s.start,s.u,s.v,s.t*i,s.t*(i+1),s.base,s.base+s.H*(i+1)/s.n+free,WIDTH));boxes.push(box(s.end,s.u,s.v,s.t*i,s.t*(i+1),s.base,s.base+s.H*(s.n-i)/s.n+free,WIDTH));}
   const center=world(s.start,s.u,s.v,0,-s.lower);boxes.push(box(center,s.u,s.v,s.run,s.L,s.base,s.base+s.H/2+free,s.W),box(s.start,s.u,s.v,-LANDING,0,s.base,s.base+free,WIDTH),box(s.end,s.u,s.v,-LANDING,0,top,top+free,WIDTH));
  }else{
   for(let i=0;i<s.n;i++)boxes.push(box(s.start,s.u,s.v,s.t*i,s.t*(i+1),s.base,s.base+s.H*(i+1)/s.n+free,s.W));
   boxes.push(box(s.start,s.u,s.v,-LANDING,0,s.base,s.base+free,s.W),box(s.start,s.u,s.v,s.L,s.L+LANDING,top,top+free,s.W));
  }
  // Reject actual interfering geometry, not AABB-only broad phase. Own
  // stairs ignored; the landing only touches the corridor at allowed planes.
  for(const b of boxes)for(const solid of w.query(b.lo[0],b.lo[2],b.hi[0],b.hi[2]))if(owner.get(solid.id)!==p.id&&overlap(b,solid))throw Error('STAIR_OBSTRUCTED');
  if(p.meta.stair.lowerId){
   const selected={...w,query:(...a)=>w.query(...a).filter(x=>owner.get(x.id)===p.meta.stair.lowerId)};
   // Central/rim sample network, including every step base station, platform
   // and approach. The canonical polygon/hole test in group binding proves the
   // continuous footprint; these sample actual baked wood and substrate.
   for(const [a,b,c,d] of lowerPolygons(p,s))for(let i=0;i<=Math.ceil((b-a)/.25);i++)for(const v of [c+.16,(c+d)/2,d-.16]){
    const u=a+.16+(b-a-.32)*i/Math.ceil((b-a)/.25),[x,z]=world(p.origin,s.u,s.v,u,v);
    const h=supportHeight(selected,{x,z},Math.atan2(-s.u[0],-s.u[1]),s.base+.003);
    if(!Number.isFinite(h)||h<s.base-.035-EPS||h>s.base+.003)throw Error('STAIR_REAL_LOWER_SUPPORT_REQUIRED');
   }
  }
  // Landing surface must actually exist as a genuine flat top from the bake.
  if(p.meta.stair.story===true){
   const selected={...w,query:(...a)=>w.query(...a).filter(x=>owner.get(x.id)===p.meta.stair.upperId)};
   for(const u of [.22,.40,.48])for(const v of [-.22,0,.22]){
    const [x,z]=world(s.end,s.u,s.v,s.turn==='u'?-u:u,v),h=supportHeight(selected,{x,z},Math.atan2(-s.u[0],-s.u[1]),top+.003);
    if(!Number.isFinite(h)||h<top-.035-EPS||h>top+.003)throw Error('STAIR_REAL_SHAFT_LANDING_REQUIRED');
   }
  }else{
   const landing=w.solids.find(x=>x.id===p.meta.stair.upperId);
   if(!landing||!landing.convex||!landing.triangles.some(t=>t.n[1]>.999999&&t.v.every(v=>near(v[1],top))))throw Error('STAIR_REAL_LANDING_REQUIRED');
  }
 }
}
export function planDirectStair(board,baked,start,upper,{id,expectedRevision,turn=null}){
 if(board.revision!==expectedRevision||!start?.host||!finite2(start.pointXZ)||!upper?.host||!finite2(upper.pointXZ))throw Error('STAIR_GROUND_AND_LANDING_REQUIRED');
 const sh=start.host,ground=sh.kind==='platform'&&sh.id==='platform'&&near(sh.topY,FLOOR),elevated=sh.kind==='member'&&board.has(sh.id);if(!ground&&!elevated)throw Error('STAIR_GROUND_AND_LANDING_REQUIRED');
 if(baked.counts.size!==board.list().length||board.list().some(r=>!baked.counts.has(r.id)))throw Error('STAIR_STALE_BAKE');
 const a=start.pointXZ,b=upper.pointXZ;
 if(board.has(id)||a.some(x=>Math.abs(x)>4.62))throw Error('STAIR_INVALID_START');
 if(upper.host.kind==='member'&&board.has(upper.host.id)&&board.get(upper.host.id).part.meta?.floorShaft)return planStoryStair(board,baked,start,upper,{id,expectedRevision,turn});
 if(turn!==null||elevated)throw Error('STAIR_SWITCH_REQUIRES_SHAFT');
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

function planStoryStair(board,baked,start,upper,{id,expectedRevision,turn=null}){
 const h=upper.host,r=board.get(h.id),p=r.part,sh=start.host;
 let lowerId=null,base=FLOOR;
 if(sh.kind==='member'){
  if(sh.id===h.id)throw Error('STAIR_SAME_LEVEL');
  const lr=board.get(sh.id),lf=lowerFrame(lr.part);verifyFloorHit(lr,baked,start,lf.top);lowerId=lr.id;base=lf.top;
 }
 const l=storyFrame(p,base);verifyFloorHit(r,baked,upper,l.top);

 if(start.projectedFrom&&(start.projectedFrom.id!==h.id||start.projectedFrom.version!==h.version||start.projectedFrom.generation!==h.generation||!near(start.projectedFrom.topY,l.top)))throw Error('STAIR_SWITCH_WRONG_PROJECTED_HOST');
 if(turn==='u'){return planSwitch(r,l,start,upper,id,base,lowerId);}if(turn!==null)throw Error('STAIR_UNKNOWN_TURN');
 const a=localXZ(start.pointXZ,l),b=localXZ(upper.pointXZ,l),c=l.c,candidates=[];
 for(const k of [0,1])for(const sign of [-1,1]){
  const lo=k===0?c.x0:c.z0,hi=k===0?c.x1:c.z1,latLo=k===0?c.z0:c.x0,latHi=k===0?c.z1:c.x1,bound=sign>0?hi:lo,lat=a[1-k],t=(bound-a[k])*sign;
  if(t<.01||lat-WIDTH/2<latLo+.02||lat+WIDTH/2>latHi-.02||Math.abs(b[1-k]-lat)>.42||(b[k]-bound)*sign<.025||(b[k]-bound)*sign>1.3)continue;
  const dir=(k===0?l.u:l.v).map(v=>v*sign),v=[-dir[1],dir[0]],end=world(start.pointXZ,dir,v,t,0);
  try{storySide(l,start.pointXZ,end,dir);}catch{continue;}
  candidates.push({dir,v,end,run:t,score:Math.abs((b[k]-bound)*sign-.3)});
 }
 if(candidates.length!==1)throw Error('STAIR_SHAFT_TARGET_ALIGNMENT');
 const {dir,v,end,run}=candidates[0],H=l.top-base,n=count(H);
 const spec={id,role:'wood',color:0xa4774c,construction:'stair',stair:{upperId:p.id,story:true,...(lowerId?{lowerId}:{})},widthM:run,depthM:WIDTH,height:H,baseY:base,origin:world(start.pointXZ,dir,v,run/2,0),yawRad:Math.atan2(-dir[1],dir[0])||0,uvAnchorMode:'local',grainAxis:'x'};
 if(run/n<MIN_TREAD||run/n>.85||end.some(c=>Math.abs(c)>4.62))throw Error('STAIR_STORY_DIMENSIONS');
 return {spec,start:[...start.pointXZ],end,levels:n,rise:H/n,tread:run/n,story:true};
}

function planSwitch(r,l,start,upper,id,base=FLOOR,lowerId=null){
 const a=localXZ(start.pointXZ,l),b=localXZ(upper.pointXZ,l),H=l.top-base,n=count(H),half=n/2,run=half*MIN_TREAD,L=run+SWITCH_PLATFORM,c=l.c,found=[];
 if(n%2||n<12||n>16)throw Error('STAIR_SWITCH_EVEN_STEPS');
 for(const k of [0,1])for(const sign of [-1,1]){
  const lo=k===0?c.x0:c.z0,hi=k===0?c.x1:c.z1,bound=sign>0?lo:hi,latLo=k===0?c.z0:c.x0,latHi=k===0?c.z1:c.x1,lat=(latLo+latHi)/2;
  const roomRun=k===0?(sign>0?bound-l.x0:l.x1-bound):(sign>0?bound-l.z0:l.z1-bound);
  if(hi-lo<run-EPS||latHi-latLo<WIDTH+.04-EPS||roomRun<LANDING-EPS||Math.abs(a[k]-bound)>.42||(bound-b[k])*sign<.025||(bound-b[k])*sign>.8||Math.abs(b[1-k]-lat)>.42)continue;
  const dir=(k===0?l.u:l.v).map(v=>v*sign),v=[-dir[1],dir[0]],upperPoint=k===0?world(l.origin,l.u,l.v,bound,lat):world(l.origin,l.u,l.v,lat,bound);
  for(const hand of [-1,1]){
   const offset=(WIDTH+SWITCH_GAP)*hand,lowerPoint=world(upperPoint,dir,v,0,offset);
   if(Math.hypot(...sub(lowerPoint,start.pointXZ))>.42)continue;
   const org=world(upperPoint,dir,v,L/2,offset/2);
   found.push({spec:{id,role:'wood',color:0xa4774c,construction:'stair',stair:{upperId:r.id,story:true,turn:'u',hand,...(lowerId?{lowerId}:{})},widthM:L,depthM:SWITCH_DEPTH,height:H,baseY:base,origin:org,yawRad:Math.atan2(-dir[1],dir[0])||0,uvAnchorMode:'local',grainAxis:'x'},start:lowerPoint,end:upperPoint,levels:n,rise:H/n,tread:MIN_TREAD,story:true,turn:'u',middle:world(org,dir,v,L/2-SWITCH_PLATFORM/2,0)});
  }
 }
 if(found.length!==1)throw Error('STAIR_SWITCH_TARGET_ALIGNMENT');return found[0];
}

function verifyFloorHit(r,baked,point,top){
 const h=point.host,p=r.part;
 if(r.version!==h.version||r.generation!==h.generation||!near(h.topY,top))throw Error('STAIR_STALE_STORY_HOST');
 const current=(p.meta.floorShaft?deriveFloorWithShaft(p):deriveFloorPlanks(p)).find(c=>c.childId===h.childId),shown=baked.children.find(c=>c.childId===h.childId&&c.sourceId===r.id);
 if(!current||!shown||JSON.stringify(current.part)!==JSON.stringify(shown.part))throw Error('STAIR_STALE_STORY_BAKE');
 const mesh=new Mesh(baked.geometry,new MeshBasicMaterial({side:DoubleSide}));let hit;
 try{mesh.updateMatrixWorld(true);hit=new Raycaster(new Vector3(point.pointXZ[0],top+.004,point.pointXZ[1]),new Vector3(0,-1,0),0,.008).intersectObject(mesh)[0];}finally{mesh.material.dispose();}
 if(!hit||baked.childAt(hit)?.childId!==h.childId||hit.face.normal.y<.999999||!near(hit.point.y,top))throw Error('STAIR_REAL_SHAFT_TARGET');
}
