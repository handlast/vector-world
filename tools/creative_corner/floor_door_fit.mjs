// Explicit rectangular room fitted floor + existing single leaf. Canonical
// reciprocal identity, exact wall planes, visible real threshold. No collision proxy.
import {detectClosedWallLoops} from './roof_generator.mjs';
import {extractPartFootprint,yawAxesXZ} from './connection_advisor.mjs';
import {wallLocalBasis} from './wall_openings.mjs';
import {floorRecipeForRole,deriveCeramicFloor} from './floor_ceramic.mjs';
import {deriveFloorPlanks} from './floor_planks.mjs';
import {deriveStoneFloor} from './floor_stone.mjs';
import {defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {compileWalkWorld,walkBoxAgainstWorld,walkBoxAgainstBody} from './walk_collision.mjs';
const E=2e-5,close=(a,b)=>Math.abs(a-b)<E,finite=Number.isFinite,dot=(a,b)=>a[0]*b[0]+a[1]*b[1],sub=(a,b)=>a.map((v,i)=>v-b[i]),pt=(x)=>Array.isArray(x)&&x.length===2&&x.every(finite);
const roles=['wood','tile','stone'],wallRoles=['wood','tile','stone','concrete'];
function frame(origin,yaw){const axes=yawAxesXZ(yaw);return {axes,local:p=>axes.map(a=>dot(sub(p,origin),a)),world:p=>origin.map((v,i)=>v+axes[0][i]*p[0]+axes[1][i]*p[1])};}
function layout(records,loop){
 if(loop.footprintKind!=='rectangle'||loop.wallIds.length!==4)throw Error('FLOOR_FIT_RECTANGLE_ONLY');
 const byId=new Map(records.map(r=>[r.id,r])),walls=loop.wallIds.map(id=>byId.get(id));
 if(walls.some(r=>!r||!wallRoles.includes(r.part.role)||!['solid','logWall','runningBond','stoneWall'].includes(r.part.meta?.construction??'solid')))throw Error('FLOOR_FIT_WALL_UNSUPPORTED');
 const f=frame(loop.center,loop.yaw),fps=walls.map(extractPartFootprint);
 if(fps.some(q=>!q||Math.abs(q.tiltRad)>1e-7||!close(q.topY,loop.eaveY)||!close(q.baseY,.18)))throw Error('FLOOR_FIT_WALL_LEVEL');
 const sides=fps.map(q=>{const loc=f.local(q.center),dir=q.axes[q.longAxisIdx],along=Math.abs(dot(dir,f.axes[0]))>.99999?0:Math.abs(dot(dir,f.axes[1]))>.99999?1:-1;if(along<0)throw Error('FLOOR_FIT_NONORTHOGONAL');
  const axis=1-along,sign=Math.sign(loc[axis]),half=q.half[q.shortAxisIdx],ends=q.endpoints.map(f.local).map(p=>p[along]);if(!sign||half<.04)throw Error('FLOOR_FIT_THIN_HOST');
  return {id:q.id,axis,sign,inner:loc[axis]-sign*half,outer:loc[axis]+sign*half,lo:Math.min(...ends),hi:Math.max(...ends)};});
 if(new Set(sides.map(q=>q.axis+':'+q.sign)).size!==4)throw Error('FLOOR_FIT_SIDES');
 const at=(a,s)=>sides.find(x=>x.axis===a&&x.sign===s);
 for(const s of sides){const a=1-s.axis;if(s.lo>at(a,-1).inner+E||s.hi<at(a,1).inner-E)throw Error('FLOOR_FIT_OPEN_CORNER');}
 const a=[at(0,-1).inner,at(1,-1).inner],b=[at(0,1).inner,at(1,1).inner],size=sub(b,a);
 if(size.some(v=>v<.9||v>8))throw Error('FLOOR_FIT_ROOM_SIZE');
 const doors=walls.flatMap(r=>(r.part.meta?.openings??[]).filter(o=>o.kind==='door').map(o=>({r,o})));
 if(doors.length!==1||!doors[0].o.leaf||doors[0].o.shared||doors[0].o.v0!==0)throw Error('FLOOR_FIT_ONE_EXISTING_LEAF');
 const {r,o}=doors[0],p=r.part,side=sides.find(s=>s.id===r.id),basis=wallLocalBasis(p),frameWidth=o.frameStyle==='frame'?(o.frameWidthM??.045):0;
 const width=o.u1-o.u0-2*frameWidth,depth=basis.depth;
 if(width<.5||width>1.3||depth<.08||depth>.55)throw Error('FLOOR_FIT_THRESHOLD_SIZE');
 const t=frame(p.origin,p.yaw),x=basis.toLocalXY((o.u0+o.u1)/2,0)[0],z=(p.z[0]+p.z[1])/2,center=t.world([x,z]);
 const roomCenter=f.world(a.map((x,i)=>(x+b[i])/2));
 // The actual threshold interior edge coincides with the near room boundary.
 const end=t.world([x,z+depth/2]),end2=t.world([x,z-depth/2]);
 if(![end,end2].some(v=>close(f.local(v)[side.axis],side.inner)))throw Error('FLOOR_FIT_THRESHOLD_MISMATCH');
 return {wallIds:loop.wallIds.slice().sort(),hostId:r.id,openingId:o.id,door:r,op:o,center:roomCenter,yaw:loop.yaw,width:size[0],depth:size[1],threshold:{origin:center,yaw:p.yaw,width,depth}};
}
function layouts(records){return detectClosedWallLoops(records).filter(l=>l.footprintKind==='rectangle').flatMap(l=>{try{return [layout(records,l)];}catch{return [];}});}
function inside(l,point){const q=frame(l.center,l.yaw).local(point);return Math.abs(q[0])<l.width/2-E&&Math.abs(q[1])<l.depth/2-E;}
const data=l=>({wallIds:l.wallIds,hostId:l.hostId,openingId:l.openingId,threshold:l.threshold});
export function floorDoorPlan(records,point,{id,role='stone',color=0x9c9b8c,height=.12}={}){
 if(!pt(point)||!roles.includes(role)||!Number.isInteger(color)||color<0||color>0xffffff||!finite(height)||height<.055||height>.18)throw Error('FLOOR_FIT_OPTIONS');
 const hit=layouts(records).filter(l=>inside(l,point));if(hit.length!==1)throw Error('FLOOR_FIT_NEEDS_ONE_ROOM');
 const l=hit[0];if(l.op.leaf.fit||records.some(r=>r.part.meta?.floorFit?.wallIds.join('|')===l.wallIds.join('|')))throw Error('FLOOR_FIT_ALREADY_PRESENT');
 const spec={id,role,color,origin:l.center,yawRad:l.yaw,widthM:l.width,depthM:l.depth,height,baseY:.18,construction:floorRecipeForRole(role),grainAxis:'x',uvAnchorMode:'local',floorFit:data(l)};
 const p=l.door.part,openings=p.meta.openings.map(o=>o.id===l.openingId?{...o,leaf:{...o.leaf,fit:{floorId:id,riseM:height}}}:o);
 return {spec,host:l.door,door:{...p,meta:{...p.meta,openings}}};
}
export function validateFloorFitPart(p){
 const m=p.meta,c=m?.floorFit;if(c===undefined)return p;
 if(!c||Object.keys(c).some(k=>!['wallIds','hostId','openingId','threshold'].includes(k))||!roles.includes(p.role)||m.construction!==floorRecipeForRole(p.role)||!close(m.baseY,.18)||m.height<.055||m.height>.18||!close(p.poly[0][1],p.poly[1][1])||m.openings?.length||m.roundFloor||m.stair||m.ceiling||m.roof||m.connections?.length)throw Error('FLOOR_FIT_INVALID_PART');
 if(!Array.isArray(c.wallIds)||c.wallIds.length!==4||new Set(c.wallIds).size!==4||c.wallIds.some((x,i)=>typeof x!=='string'||!x.startsWith(p.id.split('/')[0]+'/')||x===p.id||(i&&c.wallIds[i-1]>=x))||!c.wallIds.includes(c.hostId)||typeof c.openingId!=='string'||!c.openingId)throw Error('FLOOR_FIT_IDS');
 const canonical=[[-m.widthM/2,m.baseY],[m.widthM/2,m.baseY],[m.widthM/2,m.baseY+m.height],[-m.widthM/2,m.baseY+m.height]];
 if(!p.poly.every((q,i)=>q.every((v,j)=>close(v,canonical[i][j])))||!close(p.z[0],-m.depthM/2)||!close(p.z[1],m.depthM/2))throw Error('FLOOR_FIT_LOCAL_OFFSETS');
 const t=c.threshold;if(!t||Object.keys(t).some(k=>!['origin','yaw','width','depth'].includes(k))||!pt(t.origin)||!finite(t.yaw)||!(t.width>=.5&&t.width<=1.3&&t.depth>=.08&&t.depth<=.55))throw Error('FLOOR_FIT_THRESHOLD_INVALID');
 return p;
}
export function validateFloorFitGroups(records){
 const floors=records.filter(r=>r.part.meta?.floorFit),fits=records.flatMap(r=>(r.part.meta?.openings??[]).filter(o=>o.leaf?.fit).map(o=>({r,o})));
 if(!floors.length&&!fits.length)return;
 if(floors.length!==fits.length)throw Error('FLOOR_FIT_ORPHAN');
 const ls=layouts(records),seen=new Set();
 for(const {part:p} of floors){validateFloorFitPart(p);const c=p.meta.floorFit,key=c.wallIds.join('|'),l=ls.find(l=>l.wallIds.join('|')===key);
  if(seen.has(key)||!l||l.hostId!==c.hostId||l.openingId!==c.openingId||l.op.leaf.fit?.floorId!==p.id||!close(l.op.leaf.fit.riseM,p.meta.height))throw Error('FLOOR_FIT_HOST_DRIFT');
  seen.add(key);const t=c.threshold,q=l.threshold;
  if(!p.origin.every((v,i)=>close(v,l.center[i]))||!close(p.yaw,l.yaw)||!close(p.meta.widthM,l.width)||!close(p.meta.depthM,l.depth)||!t.origin.every((v,i)=>close(v,q.origin[i]))||!close(t.yaw,q.yaw)||!close(t.width,q.width)||!close(t.depth,q.depth))throw Error('FLOOR_FIT_GEOMETRY_DRIFT');
 }
}
export function deriveFittedFloor(p,{maxChildren=256}={}){
 validateFloorFitPart(p);const m=p.meta,t=m.floorFit.threshold,base={...p,meta:{...m}};delete base.meta.floorFit;
 const cs=(p.role==='wood'?deriveFloorPlanks:p.role==='tile'?deriveCeramicFloor:deriveStoneFloor)(base,{maxChildren:maxChildren-1});
 const id=p.id+'/threshold',poly=[[-t.width/2,m.baseY],[t.width/2,m.baseY],[t.width/2,m.baseY+m.height],[-t.width/2,m.baseY+m.height]],z=[-t.depth/2,t.depth/2];
 return [...cs,{sourceId:p.id,childId:id,floorThreshold:true,part:{id,role:p.role,color:p.color,poly,z,origin:t.origin,yaw:t.yaw,lod:p.lod,seedVal:p.seedVal,meta:{widthM:t.width,depthM:t.depth,height:m.height,baseY:m.baseY,yawRad:t.yaw,origin:t.origin,construction:'solid',surfaceFinish:m.surfaceFinish??defaultSurfaceFinish(p.role),uvAnchorMode:'local',grainAxis:'x',sourceId:p.id,materialChildId:'threshold',isSubpart:true}}}];
}
function box(origin,yaw,width,depth,height,baseY){const [x,z]=yawAxesXZ(yaw);return {center:[origin[0],baseY+height/2,origin[1]],axes:[[x[0],0,x[1]],[0,1,0],[z[0],0,z[1]]],half:[width/2-.0001,height/2-.0001,depth/2-.0001]};}
export function validateFloorFitClearance(records,baked,player=null){
 const fs=records.filter(r=>r.part.meta?.floorFit);if(!fs.length)return;
 const world=compileWalkWorld(baked),ids=new Set(baked.children.map(c=>c.childId));if(ids.size!==baked.children.length)throw Error('FLOOR_FIT_DUPLICATE_CHILD');
 for(const {part:p} of fs){const m=p.meta,c=m.floorFit,owned=baked.children.filter(x=>x.sourceId===p.id),own=new Set(owned.map(x=>x.childId)),pieces=world.solids.filter(s=>own.has(s.id));
  const threshold=pieces.find(s=>s.id===p.id+'/threshold'),baseId=owned.find(c=>c.floorBase)?.childId,base=pieces.find(s=>s.id===baseId),finish=pieces.filter(s=>s!==threshold&&s!==base);
  if(pieces.length!==owned.length||!threshold?.convex||!base?.convex||!finish.length||!close(Math.max(...threshold.vertices.map(v=>v[1])),.18+m.height)||!close(Math.max(...finish.flatMap(s=>s.vertices.map(v=>v[1]))),.18+m.height))throw Error('FLOOR_FIT_REAL_SURFACE_MISSING');
  const f=frame(p.origin,p.yaw),foot=base.vertices.map(v=>f.local([v[0],v[2]]));
  if(!close(Math.min(...foot.map(q=>q[0])),-m.widthM/2)||!close(Math.max(...foot.map(q=>q[0])),m.widthM/2)||!close(Math.min(...foot.map(q=>q[1])),-m.depthM/2)||!close(Math.max(...foot.map(q=>q[1])),m.depthM/2)||!close(Math.min(...base.vertices.map(q=>q[1])),.18))throw Error('FLOOR_FIT_REAL_BASE_DRIFT');
  const t=c.threshold,boxes=[box(p.origin,p.yaw,m.widthM,m.depthM,m.height,.18),box(t.origin,t.yaw,t.width,t.depth,m.height,.18)];
  for(const b of boxes){const hit=walkBoxAgainstWorld(world,b,id=>own.has(id));if(hit)throw Error('FLOOR_FIT_BLOCKED:'+hit);if(player&&walkBoxAgainstBody(b,player))throw Error('FLOOR_FIT_PLAYER_BLOCKED');}
 }
}
