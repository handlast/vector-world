// A bounded low stool interaction in the existing continuously swept walk
// world. No placement proxy, no teleport, and no persistent seat ledger.
import {RAT_WALK_BODY,resolveWalk,bodyOverlaps,supportHeight,walkBoxAgainstWorld} from './walk_collision.mjs';
import {furnitureHostEligible,deriveFurnitureTable,validateFurniturePart} from './furniture_table.mjs';
import {seatedEyeHeight} from '../fancy_rat_step14/rat_seat_pose.mjs';
const E=1e-6,NEAR=.003,STEP=.030,DT=.05;
const near=(a,b,t=NEAR)=>Number.isFinite(a)&&Math.abs(a-b)<=t;
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),sub=(a,b)=>a.map((v,i)=>v-b[i]),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const axes=yaw=>[[Math.cos(yaw),0,-Math.sin(yaw)],[0,1,0],[Math.sin(yaw),0,Math.cos(yaw)]];
const localWorld=(p,yaw,x,z)=>[p.x+Math.cos(yaw)*x+Math.sin(yaw)*z,p.z-Math.sin(yaw)*x+Math.cos(yaw)*z];
const worldOnly=(w,ids)=>({...w,query:(...q)=>w.query(...q).filter(s=>ids.has(s.id))});
const angle=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));
export const LOW_SEAT_MAX=.18;
// Measured actual rigid rat geometry (all fur/limbs/head/ears, not soft tail
// and whiskers), conservative envelope across the entire 0..1 sit blend.
// Slightly enlarged compared with actual measured bounds, never used to
// reduce standing locomotion collision.
export const SEAT_TRANSITION_BODY=Object.freeze({minX:-.118,maxX:.118,minY:.0005,maxY:.380,minZ:-.306,maxZ:.180});
export const SEATED_BODY=Object.freeze({minX:-.118,maxX:.118,minY:.0005,maxY:.377,minZ:-.263,maxZ:.163});
export function seatBodyBox(p,yaw=p.bodyYaw??0,transition=false){
 const b=transition?SEAT_TRANSITION_BODY:SEATED_BODY,a=axes(yaw),cx=(b.minX+b.maxX)/2,cy=(b.minY+b.maxY)/2,cz=(b.minZ+b.maxZ)/2;
 return {center:[p.x+cx*a[0][0]+cz*a[2][0],p.footY+cy,p.z+cx*a[0][2]+cz*a[2][2]],half:[(b.maxX-b.minX)/2,(b.maxY-b.minY)/2,(b.maxZ-b.minZ)/2],axes:a};
}
function cast(w,a,b){
 const d=sub(b,a),dist=Math.hypot(...d);if(!(dist>E))return null;const dir=d.map(v=>v/dist);let best=null;
 for(const s of w.query(Math.min(a[0],b[0])-.001,Math.min(a[2],b[2])-.001,Math.max(a[0],b[0])+.001,Math.max(a[2],b[2])+.001))for(const t of s.triangles){
  const [v0,v1,v2]=t.v,e1=sub(v1,v0),e2=sub(v2,v0),h=cross(dir,e2),den=dot(e1,h);if(Math.abs(den)<1e-10)continue;
  const q=sub(a,v0),u=dot(q,h)/den;if(u<-E||u>1+E)continue;const c=cross(q,e1),v=dot(dir,c)/den;if(v<-E||u+v>1+E)continue;const f=dot(e2,c)/den;
  if(f>=-E&&f<=dist+E&&(!best||f<best.distance))best={id:s.id,distance:f,normal:t.n,point:a.map((x,i)=>x+dir[i]*f)};
 }return best;
}
export function seatRecord(board,baked,world,id){
 if(!board?.has(id))throw Error('SEAT_MISSING');
 const r=board.get(id),p=r.part,m=p.meta??{};
 if(m.construction!=='woodStool'||p.role!=='wood')throw Error('SEAT_NOT_STOOL');
 validateFurniturePart(p);
 if(m.height>LOW_SEAT_MAX+E||m.height>RAT_WALK_BODY.maxStepUpM)throw Error('SEAT_HIGH_WAIT');
 const real=deriveFurnitureTable(p),current=real.find(c=>c.furniturePart==='seat'),shown=baked.children.find(c=>c.sourceId===id&&c.furniturePart==='seat');
 if(!current||!shown||JSON.stringify(shown.part)!==JSON.stringify(current.part)||!world.solids.some(s=>s.id===shown.childId))throw Error('SEAT_STALE_BAKE');
 if(m.furnitureHost!=='platform'){
  if(!board.has(m.furnitureHost)||!furnitureHostEligible(board.get(m.furnitureHost).part))throw Error('SEAT_HOST_MISSING');
  const host=board.get(m.furnitureHost).part;
  if(!near(m.baseY,host.meta.baseY+host.meta.height))throw Error('SEAT_WRONG_LEVEL');
 }
 const base=m.baseY,top=base+m.height,center={x:p.origin[0],z:p.origin[1]};
 const supportIds=new Set(baked.children.filter(c=>c.sourceId===m.furnitureHost&&!c.shaftRail&&(c.childId===m.furnitureHost||c.floorBase||c.floorPlank)).map(c=>c.childId));
 if(m.furnitureHost!=='platform'&&!supportIds.size)throw Error('SEAT_HOST_MISSING');
 // A genuinely authored stool top must be the real horizontal ray hit at
 // its own center, not a float, table, other floor or fake hierarchy.
 const hit=cast(world,[center.x,top+.013,center.z],[center.x,top-.013,center.z]);
 if(!hit||hit.id!==shown.childId||hit.normal[1]<.99999||!near(hit.point[1],top))throw Error('SEAT_REAL_SURFACE_REQUIRED');
 return {id,version:r.version,generation:r.generation,seatChildId:shown.childId,base,top,center,hostId:m.furnitureHost,supportIds};
}
function supportAt(world,p,r,look=[0,0]){
 const seat=worldOnly(world,new Set([r.seatChildId])),base=worldOnly(world,r.supportIds);
 const y=p.footY;
 if(near(y,r.top)){
  if(near(supportHeight(seat,p,p.bodyYaw,r.top+.003),r.top)||near(supportHeight(seat,p,p.bodyYaw,r.top+.003,look),r.top))return true;
  // Existing resolver can be grounded at top minus its .002 skin for one
  // or two exit steps while the standing body rests against the actual
  // seat rim, even after tread probes no longer see a full patch. Accept
  // only a genuine overlap of that selected seat top with the real
  // standing body footprint; never fake support across a hole or other prop.
  const a=axes(p.bodyYaw),[x,z]=localWorld(p,p.bodyYaw,0,RAT_WALK_BODY.centerZ);
  const rim={center:[x,r.top-.001,z],half:[RAT_WALK_BODY.halfX+.002,.003,RAT_WALK_BODY.halfZ+.002],axes:a};
  return walkBoxAgainstWorld(world,rim,i=>i!==r.seatChildId)===r.seatChildId;
 }
 if(near(y,r.base))return near(supportHeight(base,p,p.bodyYaw,r.base+.003),r.base);
 return false;
}
function seatedContact(world,p,r){
 // Actual hindquarter contact patch; the visual rig's folded hind limbs
 // are seated on these two patches (body may naturally overhang a low stool).
 for(const x of [-.071,.071])for(const z of [.024,.048]){
  const [X,Z]=localWorld(p,p.bodyYaw,x,z),h=cast(world,[X,r.top+.009,Z],[X,r.top-.009,Z]);
  if(h?.id!==r.seatChildId||h.normal[1]<.99999||!near(h.point[1],r.top))throw Error('SEAT_HIND_SUPPORT_REQUIRED');
 }
 if(bodyOverlaps(world,p,p.bodyYaw)||walkBoxAgainstWorld(world,seatBodyBox(p,p.bodyYaw,true)))throw Error('SEAT_POSE_OBSTRUCTED');
}
export function advanceSeatStep(world,state,target,yaw,r){
 const dx=target.x-state.x,dz=target.z-state.z,d=Math.hypot(dx,dz);
 if(d<E)return state;
 const k=Math.min(1,STEP/d),a=dx*k,b=dz*k,p=resolveWalk(world,state,{dx:a,dz:b,yaw,seconds:DT});
 if(p.blocked||!p.grounded||!near(p.x,state.x+a,.0007)||!near(p.z,state.z+b,.0007)||angle(p.bodyYaw,yaw)>.015||
    !supportAt(world,p,r,[a*1.8,b*1.8]))throw Error('SEAT_PATH_BLOCKED');
 return p;
}
function route(world,start,target,yaw,r,kind){
 let p={...start},n=0;
 if(Math.hypot(target.x-p.x,target.z-p.z)>.95)throw Error('SEAT_PATH_TOO_LONG');
 while(Math.hypot(target.x-p.x,target.z-p.z)>E){if(++n>40)throw Error('SEAT_PATH_BUDGET');p=advanceSeatStep(world,p,target,yaw,r);}
 const level=kind==='enter'?r.top:r.base;
 if(!near(p.footY,level)||!p.grounded||bodyOverlaps(world,p,p.bodyYaw))throw Error('SEAT_PATH_WRONG_LEVEL');
 return p;
}
export function planSeatInteraction(board,baked,world,player,id){
 if(!player?.active||!player.grounded||!Number.isFinite(player.yaw)||!Number.isFinite(player.x)||!Number.isFinite(player.z)||!Number.isFinite(player.footY))throw Error('SEAT_PLAYER_NOT_READY');
 const r=seatRecord(board,baked,world,id),yaw=player.yaw,d=Math.hypot(r.center.x-player.x,r.center.z-player.z);
 if(!near(player.footY,r.base)||d<.22||d>.82)throw Error('SEAT_SAME_LEVEL_NEAR_REQUIRED');
 const v=[(r.center.x-player.x)/d,(r.center.z-player.z)/d];
 if(v[0]*-Math.sin(yaw)+v[1]*-Math.cos(yaw)<.25)throw Error('SEAT_FACE_REQUIRED');
 const start={x:player.x,z:player.z,footY:player.footY,bodyYaw:player.bodyYaw??yaw,grounded:true,fallVelocity:0};
 if(!supportAt(world,start,r)||bodyOverlaps(world,start,start.bodyYaw))throw Error('SEAT_START_UNSUPPORTED');
 // Actual rat eye to the real stool surface, not a 1.62m builder lens.
 const h=cast(world,[start.x,start.footY+seatedEyeHeight(0),start.z],[r.center.x,r.top-.003,r.center.z]);
 if(h?.id!==r.seatChildId)throw Error('SEAT_OCCLUDED');
 const target=route(world,start,r.center,yaw,r,'enter');seatedContact(world,target,r);
 route(world,target,start,yaw,r,'exit');
 return Object.freeze({...r,revision:board.revision,bake:baked,world,start:Object.freeze(start),target:Object.freeze(target),yaw});
}
export function seatPlanLive(plan,board,baked,world){
 return !!plan&&board.revision===plan.revision&&baked===plan.bake&&world===plan.world&&board.has(plan.id)&&board.get(plan.id).version===plan.version&&board.get(plan.id).generation===plan.generation;
}
export function verifySeatExit(plan,world,state){
 if(!plan||world!==plan.world)throw Error('SEAT_STALE_REQUEST');
 // Re-check the real standing/pose corridor and entire original return
 // before lowering the seated blend or taking one step.
 if(near(state.footY,plan.top)&&Math.hypot(state.x-plan.center.x,state.z-plan.center.z)<.02)seatedContact(world,state,plan);
 return route(world,state,plan.start,plan.yaw,plan,'exit');
}
// One transient animation owner returns physical walk state to the existing
// first-person controller. Each translation is an actual resolveWalk step.
export function beginSeatMotion(plan){return {plan,phase:'entering',weight:0,elapsed:0};}
export function requestSeatMotionExit(session,world,walk){
 if(!session||session.phase==='rising'||session.phase==='leaving')return session;
 verifySeatExit(session.plan,world,walk);
 return {...session,phase:session.weight>0?'rising':'leaving',elapsed:0};
}
export function advanceSeatMotion(session,world,walk,seconds){
 if(!session)return {session:null,walk,done:true};
 if(world!==session.plan.world)throw Error('SEAT_STALE_REQUEST');
 const q={...session},dt=Math.min(.10,Math.max(0,seconds)),r=q.plan;
 if(q.phase==='seated')return {session:q,walk,done:false};
 if(q.phase==='seating'||q.phase==='rising'){
  const sign=q.phase==='seating'?1:-1;q.weight=Math.max(0,Math.min(1,q.weight+sign*dt/.28));
  if(q.weight===1)q.phase='seated';else if(q.weight===0)q.phase='leaving';
  return {session:q,walk,done:false};
 }
 q.elapsed+=dt;
 if(q.elapsed+E<DT)return {session:q,walk,done:false};
 q.elapsed=Math.max(0,q.elapsed-DT);
 const target=q.phase==='entering'?r.center:r.start;
 const next=advanceSeatStep(world,walk,target,r.yaw,r);
 if(Math.hypot(next.x-target.x,next.z-target.z)<E){
  if(q.phase==='entering'){
   if(!near(next.footY,r.top))throw Error('SEAT_PATH_WRONG_LEVEL');
   seatedContact(world,next,r);q.phase='seating';q.weight=0;q.elapsed=0;
  }else{
   if(!near(next.footY,r.base))throw Error('SEAT_EXIT_WRONG_LEVEL');
   return {session:null,walk:next,done:true};
  }
 }
 return {session:q,walk:next,done:false};
}
