// Independent horizontal motion of two real timber-and-glass sashes, on two
// physically separated guide tracks. State belongs to the existing opening.
import {defaultSurfaceFinish,stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
import {wallLocalBasis} from './wall_openings.mjs';
import {compileWalkWorld,walkBoxAgainstWorld,walkBoxAgainstBody} from './walk_collision.mjs';
const T=.026,Z=.035,G=.012,Y=.018,MEET=.026,RAIL=.045;
const supported=p=>p.role==='stone'?['solid','stoneWall'].includes(p.meta?.construction??'solid'):['wood','tile','concrete'].includes(p.role)&&['solid','runningBond','logWall'].includes(p.meta?.construction??'solid');
export const hasWindowSlider=p=>(p?.meta?.openings??[]).some(o=>o.slider!==undefined);
export function normalizeWindowSlider(part,op,b,raw){
 if(!raw||Array.isArray(raw)||typeof raw!=='object'||Object.keys(raw).some(k=>!['moving','inside','fraction'].includes(k))||!['left','right'].includes(raw.moving)||![-1,1].includes(raw.inside)||!Number.isFinite(raw.fraction)||raw.fraction<0||raw.fraction>1)throw Error('WINDOW_SLIDER_INVALID_STATE');
 if(op.kind!=='window'||['arch','circle'].includes(op.shape)||op.shared||op.leaf||op.sash||b.tilted||!supported(part)||!['frame','glazed'].includes(op.frameStyle)||b.depth<.10||b.depth>.55||op.v0<.055||op.u0<.055||op.u1>b.width-.055||op.v1>b.height-.055)throw Error('WINDOW_SLIDER_UNSUPPORTED_HOST');
 const f=op.frameWidthM??.045,w=op.u1-op.u0-2*(f+G),h=op.v1-op.v0-2*(f+Y);
 if(w<.56||w>2.40||h<.25||h>1.45)throw Error('WINDOW_SLIDER_SIZE');
 return Object.freeze({moving:raw.moving,inside:raw.inside,fraction:raw.fraction});
}
export function windowSliderPlan(part,op,fraction=op.slider?.fraction){
 const b=wallLocalBasis(part),s=normalizeWindowSlider(part,op,b,op.slider);
 if(!Number.isFinite(fraction)||fraction<0||fraction>1)throw Error('WINDOW_SLIDER_FRACTION');
 const f=op.frameWidthM??.045,lo=b.toLocalXY(op.u0+f+G,0)[0],hi=b.toLocalXY(op.u1-f-G,0)[0],bottom=b.toLocalXY(0,op.v0+f+Y)[1],top=b.toLocalXY(0,op.v1-f-Y)[1],
 width=hi-lo,w=(width+MEET)/2,h=top-bottom,stroke=width-w,dir=s.moving==='left'?1:-1,
 left=lo+w/2,right=hi-w/2,moving=(dir===1?left:right)+dir*stroke*fraction,fixed=dir===1?right:left,zMid=(part.z[0]+part.z[1])/2,c=Math.cos(part.yaw),sn=Math.sin(part.yaw);
 return {lo,hi,bottom,top,width,w,h,stroke,dir,moving,fixed,zMid,inside:s.inside,axes:[[c,0,-sn],[0,1,0],[sn,0,c]]};
}
function specs(part,op,p){
 const out=[],k=Math.min(RAIL,p.w*.19,p.h*.18);
 function add(name,role,color,u,v,du,dv,z,dz,moving=false,grain='x'){
  const seed=stableSubpartSeed(part.id,'window_slider/'+op.id+'/'+name,'timber');const tint=(c,t)=>[16,8,0].reduce((a,s)=>a|(Math.max(0,Math.min(255,Math.round(((c>>s)&255)*t)))<<s),0);
  out.push({name,role,color:role==='glass'?color:tint(color,.96+.08*seed),u,v,du,dv,z,dz,moving,grain});}
 for(const m of [false,true]){
  const label=m?'moving':'fixed',u=m?p.moving:p.fixed,z=p.zMid+(m?1:-1)*p.inside*Z,cy=(p.bottom+p.top)/2;
  add(label+'_stile_left','wood',0xa87645,u-p.w/2+k/2,cy,k,p.h,z,T,m,'y');
  add(label+'_stile_right','wood',0xb1804f,u+p.w/2-k/2,cy,k,p.h,z,T,m,'y');
  add(label+'_rail_low','wood',0xbd8c59,u,p.bottom+k/2,p.w-2*k,k,z,T,m);
  add(label+'_rail_top','wood',0xa77749,u,p.top-k/2,p.w-2*k,k,z,T,m);
  add(label+'_glass','glass',0x91bdd0,u,cy,p.w-2*k-.006,p.h-2*k-.006,z,.008,m);
  if(m){const x=u+p.dir*(p.w/2-k/2),y=p.bottom+.065;
   add('handle_plate','metal',0x52483b,x,y,k*.7,.044,z+p.inside*(T/2+.003),.008,true);
   add('handle_grip','metal',0x59483b,x,y,k*.44,.032,z+p.inside*(T/2+.018),.024,true);}
 }
 // Separate real wooden guide channels, with two raised metal rails at
 // top and bottom; gaps permit travel without pretending an overlap is clear.
 for(const i of [-1,1]){const z=p.zMid+i*Z;for(const j of [-1,1]){
   const y=j===1?p.top+.008:p.bottom-.008;
   add('guide_'+i+'_'+j,'metal',0x655845,(p.lo+p.hi)/2,y,p.width,.008,z,.021);
 }}
 return out;
}
function idFor(part,op,n){return part.id+'/opening/'+op.id+'/slider/'+n}
function box(part,p,s){const [x,_,z]=p.axes;return {center:[part.origin[0]+x[0]*s.u+z[0]*s.z,s.v,part.origin[1]+x[2]*s.u+z[2]*s.z],axes:p.axes,half:[s.du/2,s.dv/2,s.dz/2]};}
function child(part,op,p,s){const id=idFor(part,op,s.name),x=p.axes[0],origin=[part.origin[0]+x[0]*s.u,part.origin[1]+x[2]*s.u],lo=s.v-s.dv/2,hi=s.v+s.dv/2;return {sourceId:part.id,childId:id,openingId:op.id,windowSlider:true,windowSliderMoving:s.moving,windowSliderPiece:s.name,part:{id,role:s.role,color:s.color,poly:[[-s.du/2,lo],[s.du/2,lo],[s.du/2,hi],[-s.du/2,hi]],z:[s.z-s.dz/2,s.z+s.dz/2],origin,yaw:part.yaw,lod:part.lod,seedVal:part.seedVal,meta:{widthM:s.du,height:s.dv,baseY:lo,depthM:s.dz,yawRad:part.yaw,origin,construction:'solid',surfaceFinish:defaultSurfaceFinish(s.role),grainAxis:s.grain,uvAnchorMode:'local',isSubpart:true,sourceId:part.id,materialChildId:'window_slider/'+op.id+'/'+s.name}}};}
export function windowSliderChildren(part,op,maxRemaining){
 if(!op.slider)return [];
 const p=windowSliderPlan(part,op),ss=specs(part,op,p);
 if(!Number.isSafeInteger(maxRemaining)||maxRemaining<ss.length)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 return ss.map(s=>child(part,op,p,s));
}
export function windowSliderHandle(part,op){const p=windowSliderPlan(part,op),s=specs(part,op,p).find(s=>s.name==='handle_grip');return {id:idFor(part,op,s.name),point:box(part,p,s).center};}
export function checkWindowSliderSweep(part,op,world,from=op.slider.fraction,to=op.slider.fraction,player=null){
 const start=windowSliderPlan(part,op,from),end=windowSliderPlan(part,op,to),ss=specs(part,op,start),moving=new Set(ss.filter(s=>s.moving).map(s=>idFor(part,op,s.name))),delta=end.moving-start.moving;
 for(const s of ss){
  const swept=box(part,start,s);
  // Linear translation along its own x axis. The union of every intermediate
  // oriented box is exactly a single expanded oriented box, not only endpoints.
  if(s.moving){const x=start.axes[0];swept.center[0]+=x[0]*delta/2;swept.center[2]+=x[2]*delta/2;swept.half[0]+=Math.abs(delta)/2;}
  const skip=s.moving?id=>moving.has(id):id=>id===part.id||id.startsWith(part.id+'/');
  const hit=walkBoxAgainstWorld(world,swept,skip);if(hit)throw Error('WINDOW_SLIDER_SWEEP_BLOCKED:'+hit);
  if(player&&s.moving&&walkBoxAgainstBody(swept,player))throw Error('WINDOW_SLIDER_PLAYER_BLOCKED');
 }
 return true;
}
function sameHost(p,o,old,a){return old&&a?.slider&&a.slider.moving===o.slider.moving&&a.slider.inside===o.slider.inside&&JSON.stringify([old.origin,old.yaw,old.poly,old.z,a.u0,a.u1,a.v0,a.v1,a.frameStyle,a.frameWidthM])===JSON.stringify([p.origin,p.yaw,p.poly,p.z,o.u0,o.u1,o.v0,o.v1,o.frameStyle,o.frameWidthM]);}
export function validateWindowSliderClearance(records,baked,player=null,before=null,only=null){
 const entries=records.flatMap(r=>(r.part.meta?.openings??[]).filter(o=>o.slider&&(!only||only(r.part,o))).map(o=>[r.part,o]));if(!entries.length)return;
 const ids=baked.children.map(c=>c.childId);if(new Set(ids).size!==ids.length)throw Error('WINDOW_SLIDER_DUPLICATE_CHILD');const world=compileWalkWorld(baked);
 for(const [p,o] of entries){const old=before?.get(p.id),a=old?.meta?.openings?.find(x=>x.id===o.id),from=before?(sameHost(p,o,old,a)?a.slider.fraction:0):o.slider.fraction;checkWindowSliderSweep(p,o,world,from,o.slider.fraction,player);}
}
export function previewWindowSlider(board,hostId,openingId,slider,opts){
 if(opts.expectedRevision!==board.revision||opts.expectedVersion!==board.get(hostId).version||opts.expectedHead!==board.historyHead)throw Error('WINDOW_SLIDER_STALE_REQUEST');
 return board.previewControlledEdit(hostId,{...opts,op:'window_slider',transform:part=>{const old=part.meta?.openings??[],o=old.find(x=>x.id===openingId);if(!o)throw Error('WINDOW_SLIDER_NO_OPENING');return {...part,meta:{...part.meta,openings:old.map(x=>{if(x.id!==openingId)return x;const q={...x};if(slider===null)delete q.slider;else q.slider=normalizeWindowSlider(part,x,wallLocalBasis(part),slider);return q;})}};}});
}
