// Original single side-hinged, outward-pushing timber window. Canonical angle
// belongs to its existing rectangular opening; all rails, glazing and hardware
// are actual child prisms of the same host, not a material switch or proxy.
import {defaultSurfaceFinish,stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
import {wallLocalBasis} from './wall_openings.mjs';
import {compileWalkWorld,walkBoxAgainstWorld,walkBoxAgainstBody} from './walk_collision.mjs';
const THICK=.032,GAP=.028,RAIL=.052,MAX=75,EPS=1e-7;
const supported=p=>p.role==='stone'?['solid','stoneWall'].includes(p.meta?.construction??'solid'):['wood','tile','concrete'].includes(p.role)&&['solid','runningBond','logWall'].includes(p.meta?.construction??'solid');
export const hasWindowSash=p=>(p?.meta?.openings??[]).some(o=>o.sash!==undefined);
export function normalizeWindowSash(part,op,b,raw){
 if(!raw||Array.isArray(raw)||typeof raw!=='object'||Object.keys(raw).some(k=>!['hinge','outward','angleDeg'].includes(k))||!['left','right'].includes(raw.hinge)||![-1,1].includes(raw.outward)||!Number.isFinite(raw.angleDeg)||raw.angleDeg<0||raw.angleDeg>MAX)throw Error('WINDOW_SASH_INVALID_STATE');
 if(op.kind!=='window'||['arch','circle'].includes(op.shape)||op.shared||op.leaf||op.slider||b.tilted||!supported(part)||!['frame','glazed'].includes(op.frameStyle)||b.depth<.07||b.depth>.55||op.v0<.055||op.u0<.055||op.u1>b.width-.055||op.v1>b.height-.055)throw Error('WINDOW_SASH_UNSUPPORTED_HOST');
 const f=op.frameWidthM??.045,w=op.u1-op.u0-2*(f+GAP),h=op.v1-op.v0-2*(f+GAP);
 if(w<.28||w>1.20||h<.25||h>1.45)throw Error('WINDOW_SASH_SIZE');
 return Object.freeze({hinge:raw.hinge,outward:raw.outward,angleDeg:raw.angleDeg});
}
export function windowSashPose(part,op,degrees=op.sash?.angleDeg){
 const b=wallLocalBasis(part),s=normalizeWindowSash(part,op,b,op.sash);
 if(!Number.isFinite(degrees)||degrees<0||degrees>MAX)throw Error('WINDOW_SASH_ANGLE');
 const sign=s.hinge==='left'?1:-1,f=op.frameWidthM??.045,w=op.u1-op.u0-2*(f+GAP),h=op.v1-op.v0-2*(f+GAP);
 const u=s.hinge==='left'?op.u0+f+GAP:op.u1-f-GAP,face=s.outward===1?part.z[1]:part.z[0];
 // Hinge on the outward face instead of wall midpoint. All motion swings
 // away from the actual jamb; a narrow clearance around the real rail stays.
 const pivotZ=face+s.outward*(THICK/2+.012),hx=b.toLocalXY(u,0)[0],y=b.toLocalXY(0,op.v0+f+GAP)[1],c=Math.cos(part.yaw),z=Math.sin(part.yaw),yaw=part.yaw+(sign===1?0:Math.PI)-s.outward*sign*degrees*Math.PI/180;
 return {hinge:[part.origin[0]+c*hx+z*pivotZ,part.origin[1]-z*hx+c*pivotZ],u,face,pivotZ,baseY:y,width:w,height:h,depth:THICK,yaw,x:[Math.cos(yaw),0,-Math.sin(yaw)],z:[Math.sin(yaw),0,Math.cos(yaw)],outer:s.outward*sign,sign,side:s.outward};
}
export function windowSashSpecs(part,op,p=windowSashPose(part,op)){
 const w=p.width,h=p.height,k=Math.min(RAIL,w*.18,h*.18),out=[];
 const tint=(c,t)=>[16,8,0].reduce((a,s)=>a|(Math.max(0,Math.min(255,Math.round(((c>>s)&255)*t)))<<s),0);
 function add(name,role,color,u,v,du,dv,z,grain='x'){
  const f=stableSubpartSeed(part.id,'window_sash/'+op.id+'/'+name,'timber');out.push({name,role,color:role==='glass'?color:tint(color,.96+.08*f),u,v,du,dv,z:[...z].sort((a,b)=>a-b),grain});
 }
 const wood=[-THICK/2,THICK/2];
 add('stile_hinge','wood',0xa87645,k/2,h/2,k,h,wood,'y');add('stile_latch','wood',0xb1804f,w-k/2,h/2,k,h,wood,'y');
 add('rail_low','wood',0xbd8c59,w/2,k/2,w-2*k,k,wood);add('rail_top','wood',0xa77749,w/2,h-k/2,w-2*k,k,wood);
 add('glass','glass',0x91bdd0,w/2,h/2,w-2*k-.006,h-2*k-.006,[-.004,.004]);
 // Real moving dark metal hinge plates; no whole-host collision exclusion.
 for(const [i,v] of [[0,h*.19],[1,h*.81]])add('hinge_leaf_'+i,'metal',0x514a42,k*.42,v,k*.71,.035,[p.outer*(THICK/2-.001),p.outer*(THICK/2+.004)]);
 // The latch is deliberately low. A truly low-sill window can be reached by
 // the rat; a high sill stays physically occluded rather than reaching through.
 const v=Math.max(.045,Math.min(.075,h*.24)),u=w-k/2,inside=-p.outer;
 add('handle_plate','metal',0x4d4032,u,v,k*.68,.04,[inside*(THICK/2-.001),inside*(THICK/2+.008)]);
 add('handle_grip','metal',0x59483b,u,v,k*.42,.032,[inside*(THICK/2+.007),inside*(THICK/2+.028)]);
 return out;
}
function boxAt(p,s,margin=0){const z=(s.z[0]+s.z[1])/2;return {center:[p.hinge[0]+p.x[0]*s.u+p.z[0]*z,p.baseY+s.v,p.hinge[1]+p.x[2]*s.u+p.z[2]*z],axes:[p.x,[0,1,0],p.z],half:[s.du/2+margin,s.dv/2,(s.z[1]-s.z[0])/2+margin]};}
function idFor(part,op,name){return part.id+'/opening/'+op.id+'/sash/'+name;}
function child(part,op,p,s,fixed=false){const id=idFor(part,op,s.name),origin=[p.hinge[0]+p.x[0]*s.u,p.hinge[1]+p.x[2]*s.u],lo=p.baseY+s.v-s.dv/2,hi=lo+s.dv,x=s.du/2;return {sourceId:part.id,childId:id,openingId:op.id,windowSash:!fixed,windowSashFixed:fixed,windowSashPiece:s.name,part:{id,role:s.role,color:s.color,poly:[[-x,lo],[x,lo],[x,hi],[-x,hi]],z:[...s.z],origin,yaw:p.yaw,lod:part.lod,seedVal:part.seedVal,meta:{widthM:s.du,height:s.dv,baseY:lo,depthM:s.z[1]-s.z[0],yawRad:p.yaw,origin,construction:'solid',surfaceFinish:defaultSurfaceFinish(s.role),grainAxis:s.grain??'x',uvAnchorMode:'local',isSubpart:true,sourceId:part.id,materialChildId:'window_sash/'+op.id+'/'+s.name}}};}
export function windowSashChildren(part,op,maxRemaining){
 if(!op.sash)return [];
 const p=windowSashPose(part,op),specs=windowSashSpecs(part,op,p);
 if(!Number.isSafeInteger(maxRemaining)||maxRemaining<specs.length+2)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const out=specs.map(s=>child(part,op,p,s));
 // Two actual stationary brackets seat on the jamb and extend to the pivot
 // region. They remain independent nonmoving solids, checked by every sweep.
 const fixed=windowSashPose(part,op,0),f=op.frameWidthM??.045,depth=part.z[1]-part.z[0],zGap=THICK/2+.012+Math.max(.004,depth*.04);
 for(const [i,v] of [[0,p.height*.19],[1,p.height*.81]]){
  const s={name:'hinge_jamb_'+i,role:'metal',color:0x514a42,u:-.052,v,du:.052,dv:.038,z:[fixed.outer*(-zGap-.002),fixed.outer*.002].sort((a,b)=>a-b),grain:'x'};
  out.push(child(part,op,fixed,s,true));
 }
 return out;
}
export function windowSashHandle(part,op){const p=windowSashPose(part,op),s=windowSashSpecs(part,op,p).find(x=>x.name==='handle_grip');return {point:boxAt(p,s).center,id:idFor(part,op,s.name)};}
export function checkWindowSashSweep(part,op,world,from=op.sash.angleDeg,to=op.sash.angleDeg,player=null){
 const pose=windowSashPose(part,op,from);windowSashPose(part,op,to);
 const specs=windowSashSpecs(part,op,pose),owned=new Set(specs.map(s=>idFor(part,op,s.name))),arc=Math.abs(to-from)*Math.PI/180;
 for(const s of specs){const radius=Math.hypot(s.u+s.du/2,Math.max(...s.z.map(Math.abs))),n=arc>EPS?Math.max(1,Math.ceil(radius*arc/.006)):0,margin=n?radius*arc/(2*n)+.0003:0;
  for(let i=0;i<=n;i++){const angle=n?from+(to-from)*i/n:from,box=boxAt(windowSashPose(part,op,angle),s,margin),hit=walkBoxAgainstWorld(world,box,id=>owned.has(id));if(hit)throw Error('WINDOW_SASH_SWEEP_BLOCKED:'+hit);if(player&&walkBoxAgainstBody(box,player))throw Error('WINDOW_SASH_PLAYER_BLOCKED');}
 }
 return true;
}
function sameHost(p,o,old,a){return old&&a?.sash&&a.sash.hinge===o.sash.hinge&&a.sash.outward===o.sash.outward&&JSON.stringify([old.origin,old.yaw,old.poly,old.z,a.u0,a.u1,a.v0,a.v1,a.frameStyle,a.frameWidthM])===JSON.stringify([p.origin,p.yaw,p.poly,p.z,o.u0,o.u1,o.v0,o.v1,o.frameStyle,o.frameWidthM]);}
export function validateWindowSashClearance(records,baked,player=null,before=null,only=null){
 const entries=records.flatMap(r=>(r.part.meta?.openings??[]).filter(o=>o.sash&&(!only||only(r.part,o))).map(o=>[r.part,o]));if(!entries.length)return;
 const ids=baked.children.map(c=>c.childId);if(new Set(ids).size!==ids.length)throw Error('WINDOW_SASH_DUPLICATE_CHILD');const world=compileWalkWorld(baked);
 for(const [p,o] of entries){const old=before?.get(p.id),a=old?.meta?.openings?.find(x=>x.id===o.id),from=before?(sameHost(p,o,old,a)?a.sash.angleDeg:0):o.sash.angleDeg;checkWindowSashSweep(p,o,world,from,o.sash.angleDeg,player);}
}
export function previewWindowSash(board,hostId,openingId,sash,opts){
 if(opts.expectedRevision!==board.revision||opts.expectedVersion!==board.get(hostId).version||opts.expectedHead!==board.historyHead)throw Error('WINDOW_SASH_STALE_REQUEST');
 return board.previewControlledEdit(hostId,{...opts,op:'window_sash',transform:part=>{const old=part.meta?.openings??[],o=old.find(x=>x.id===openingId);if(!o)throw Error('WINDOW_SASH_NO_OPENING');const openings=old.map(x=>{if(x.id!==openingId)return x;const q={...x};if(sash===null)delete q.sash;else q.sash=normalizeWindowSash(part,x,wallLocalBasis(part),sash);return q;});return {...part,meta:{...part.meta,openings}};}});
}
