import {doorHardwareSpecs,hardwareBoxAt,hardwareChild} from './door_hardware.mjs';
import {defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
// Actual single opaque timber door leaf belonging to one real rectangular
// opening. Two stable endpoint states, no cosmetic or interpolated collider.
import {compileWalkWorld,walkBoxAgainstWorld,walkBoxAgainstBody,walkBodyMinProjection} from './walk_collision.mjs';
import {wallLocalBasis} from './wall_openings.mjs';
const EPS=1e-7,THICK=.035,EDGE=.025,VERT=.015,COUNT=5;
const finite=Number.isFinite;
// Preserve the existing opaque host domain. Stone is only admitted via
// its two actual closed rectangular recipes; sweep still tests every
// compiled ashlar/core/frame/hardware triangle, not the host envelope.
const supportedHost=part=>part.role==='stone'
 ? ['solid','stoneWall'].includes(part.meta?.construction??'solid')
 : ['wood','tile','concrete'].includes(part.role)&&['solid','runningBond','logWall'].includes(part.meta?.construction??'solid');
export function normalizeDoorLeaf(part,op,b,raw){
 if(!raw||typeof raw!=='object'||Array.isArray(raw)||Object.keys(raw).some(k=>!['hinge','swing','open','fit'].includes(k))||!['left','right'].includes(raw.hinge)||![-1,1].includes(raw.swing)||typeof raw.open!=='boolean')throw Error('DOOR_LEAF_INVALID_STATE');
 if(op.kind!=='door'||op.shared||b.tilted||!['none','frame'].includes(op.frameStyle)||!supportedHost(part)||Math.abs(part.meta.baseY-.18)>EPS||Math.abs(op.v0)>EPS||op.u0<.06||op.u1>b.width-.06||b.depth<THICK+.005)throw Error('DOOR_LEAF_UNSUPPORTED_HOST');
 const fit=raw.fit;if(fit!==undefined&&(!fit||Object.keys(fit).some(k=>!['floorId','riseM'].includes(k))||typeof fit.floorId!=='string'||fit.floorId===part.id||!fit.floorId.startsWith(part.id.split('/')[0]+'/')||!finite(fit.riseM)||fit.riseM<.055||fit.riseM>.18))throw Error('FLOOR_FIT_INVALID_LEAF');
 const f=op.frameStyle==='frame'?(op.frameWidthM??.045):0,w=op.u1-op.u0-2*f-2*EDGE,h=op.v1-op.v0-f-2*VERT-(fit?.riseM??0);
 if(w<.45||w>1.20||h<.55||h>2.7)throw Error('DOOR_LEAF_SIZE');
 return Object.freeze({hinge:raw.hinge,swing:raw.swing,open:raw.open,...(fit?{fit:Object.freeze({...fit})}:{})});
}
export const hasDoorLeaf=p=>(p?.meta?.openings??[]).some(o=>o.leaf!==undefined);
export function doorLeafPose(part,op,t=op.leaf?.open?1:0){
 const b=wallLocalBasis(part),l=normalizeDoorLeaf(part,op,b,op.leaf);
 if(!finite(t)||t<0||t>1)throw Error('DOOR_LEAF_ANGLE');
 const f=op.frameStyle==='frame'?(op.frameWidthM??.045):0,w=op.u1-op.u0-2*f-2*EDGE,h=op.v1-op.v0-f-2*VERT-(l.fit?.riseM??0),y=b.toLocalXY(op.u0,op.v0+VERT+(l.fit?.riseM??0))[1],u=l.hinge==='left'?op.u0+f+EDGE:op.u1-f-EDGE;
 const hx=b.toLocalXY(u,0)[0],hz=(part.z[0]+part.z[1])/2,c=Math.cos(part.yaw),s=Math.sin(part.yaw);
 const hinge=[part.origin[0]+c*hx+s*hz,part.origin[1]-s*hx+c*hz];
 const yaw=part.yaw+(l.hinge==='left'?0:Math.PI)+l.swing*t*Math.PI/2;
 const x=[Math.cos(yaw),0,-Math.sin(yaw)],z=[Math.sin(yaw),0,Math.cos(yaw)];
 return {hinge,yaw,x,z,width:w,height:h,depth:THICK,baseY:y,center:[hinge[0]+x[0]*w/2,y+h/2,hinge[1]+x[2]*w/2]};
}
function color(i){return [0xaa774a,0xb18253,0x9c6940,0xb07b4a,0xa16e45][i];}
export function doorLeafChildren(part,op,maxRemaining){
 if(!op.leaf)return [];
 if(maxRemaining<COUNT)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const p=doorLeafPose(part,op),out=[];
 // Actual five full-thickness wood boards touch along stable joints. No
 // interval gaps that could act as light leaks or invisible collision.
 const ratios=[.19,.205,.185,.225,.195];let u=0;
 for(let i=0;i<COUNT;i++){
  const w=i===COUNT-1?p.width-u:p.width*ratios[i],distance=u+w/2,origin=[p.hinge[0]+p.x[0]*distance,p.hinge[1]+p.x[2]*distance],id=part.id+'/opening/'+op.id+'/leaf_'+i;
  const q={id,role:'wood',color:color(i),poly:[[-w/2,p.baseY],[w/2,p.baseY],[w/2,p.baseY+p.height],[-w/2,p.baseY+p.height]],z:[-THICK/2,THICK/2],origin,yaw:p.yaw,lod:part.lod,seedVal:part.seedVal,meta:{widthM:w,height:p.height,baseY:p.baseY,depthM:THICK,yawRad:p.yaw,origin,construction:'solid',surfaceFinish:defaultSurfaceFinish('wood'),grainAxis:'y',uvAnchorMode:'local',isSubpart:true,sourceId:part.id,materialChildId:'door_leaf/'+op.id+'/'+i}};
  out.push({sourceId:part.id,childId:id,openingId:op.id,doorLeaf:true,part:q});u+=w;
 }
 return out;
}
export function doorLeafAssemblyChildren(part,op,maxRemaining){
 if(!op.leaf)return [];
 const p=doorLeafPose(part,op),specs=doorHardwareSpecs(part,op,p);
 if(!Number.isSafeInteger(maxRemaining)||maxRemaining<COUNT+specs.length)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 return [...doorLeafChildren(part,op,COUNT),...specs.map(s=>hardwareChild(part,op,p,s))];
}
export function checkDoorLeafSweep(part,op,world,player=null){
 const pose=doorLeafPose(part,op),hardware=doorHardwareSpecs(part,op,pose),owned=new Set(doorLeafAssemblyChildren(part,op,256).map(c=>c.childId)),exclude=id=>owned.has(id);
 // Preserve the original entire rectangular leaf safety envelope. Extra
 // hardware is separately swept as its own conservative real local box,
 // never as a whole-door expansion which would hit the jamb unnecessarily.
 const specs=[{u:pose.width/2,v:pose.height/2,du:pose.width,dv:pose.height,z:[-THICK/2,THICK/2]},...hardware];
 const closed=doorLeafPose(part,op,0),away=closed.z.map(v=>v*op.leaf.swing),hinge=[closed.hinge[0],closed.baseY,closed.hinge[1]];
 const pAt=t=>{const yaw=closed.yaw+op.leaf.swing*t*Math.PI/2;return {...closed,yaw,x:[Math.cos(yaw),0,-Math.sin(yaw)],z:[Math.sin(yaw),0,Math.cos(yaw)]};};
 for(const spec of specs){
  const radius=spec.name?Math.hypot(spec.u+spec.du/2,Math.max(...spec.z.map(Math.abs))):pose.width+THICK;
  const sampleRadius=spec.name?radius:pose.width;
  const n=Math.max(1,Math.ceil(sampleRadius*Math.PI/2/.008)),margin=radius*Math.PI/(4*n)+.0003;
  for(let i=0;i<=n;i++){
   const box=hardwareBoxAt(pAt(i/n),spec,margin),hit=walkBoxAgainstWorld(world,box,exclude);
   if(hit)throw Error('DOOR_LEAF_SWEEP_BLOCKED:'+hit);
  }
  if(!player)continue;
  // This hardware's maximum away-side projection at ANY angle is bounded
  // by its own maximum closed depth, since u>=0 and sin(theta)>=0.
  const awayMax=Math.max(0,...spec.z.map(z=>z*op.leaf.swing));
  if(walkBodyMinProjection(player,hinge,away)>awayMax+EPS)continue;
  // Exact vertical separation for high pulls/straps from the tiny rat body.
  if(walkBodyMinProjection(player,[0,pose.baseY+spec.v+spec.dv/2,0],[0,1,0])>EPS||
     walkBodyMinProjection(player,[0,pose.baseY+spec.v-spec.dv/2,0],[0,-1,0])>EPS)continue;
  const m=Math.max(1,Math.ceil(sampleRadius*Math.PI/2/.0012)),d=radius*Math.PI/(4*m)+.00005;
  for(let i=0;i<=m;i++)if(walkBoxAgainstBody(hardwareBoxAt(pAt(i/m),spec,d),player))throw Error('DOOR_LEAF_PLAYER_BLOCKED');
 }
 return true;
}
export function validateDoorLeafClearance(records,baked,player=null,only=null){
 const entries=records.flatMap(r=>(r.part.meta?.openings??[]).filter(o=>o.leaf&&(!only||only(r.part,o))).map(o=>[r.part,o]));
 if(!entries.length)return;
 const ids=baked.children.map(c=>c.childId);if(new Set(ids).size!==ids.length)throw Error('DOOR_LEAF_DUPLICATE_CHILD');
 const world=compileWalkWorld(baked);
 for(const [part,op] of entries)checkDoorLeafSweep(part,op,world,player);
}
export function previewDoorLeaf(board,hostId,openingId,leaf,opts){
 if(opts.expectedRevision!==board.revision||opts.expectedVersion!==board.get(hostId).version||opts.expectedHead!==board.historyHead)throw Error('DOOR_LEAF_STALE_REQUEST');
 return board.previewControlledEdit(hostId,{...opts,op:'door_leaf',transform:part=>{
  const existing=part.meta?.openings??[],o=existing.find(o=>o.id===openingId);if(!o)throw Error('DOOR_LEAF_NO_OPENING');
  const openings=existing.map(x=>{if(x.id!==openingId)return x;const q={...x};if(leaf===null)delete q.leaf;else q.leaf=normalizeDoorLeaf(part,x,wallLocalBasis(part),leaf);return q});
  return {...part,meta:{...part.meta,openings}};
 }});
}
