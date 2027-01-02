// One authored elevated timber floor, one editable local rectangular aperture.
// Cut the actual existing continuous substrate and every actual worn plank;
// preserve untouched child identity, color, texture anchor, and local transform.
import {assertFloorPlankSource,deriveFloorPlanks} from './floor_planks.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {RAT_WALK_BODY} from './walk_collision.mjs';
const E=1e-7,MIN=.82,EDGE=.12;
const finite=Number.isFinite;
export function floorShaftFrame(p){
 const f=assertFloorPlankSource(p);
 if(p.meta.construction!=='floorPlanks'||p.meta.floorFit||p.meta.roundFloor||p.meta.ceiling||p.meta.stair||p.meta.roof||f.lowestY<.5)throw Error('FLOOR_SHAFT_THIN_UPPER_WOOD_ONLY');
 return {x0:p.poly[0][0],x1:p.poly[1][0],z0:p.z[0],z1:p.z[1],base:f.lowestY,top:f.topY};
}
export function floorShaftEligible(p){try{floorShaftFrame(p);return true}catch{return false}}
export function validateFloorShaftPart(p){
 const c=p.meta?.floorShaft,rail=p.meta?.shaftRail;if(c===undefined){if(rail!==undefined)throw Error('SHAFT_RAIL_NEEDS_OPENING');return p;}
 if(rail!==undefined&&(!Array.isArray(rail)||rail.length<1||rail.length>4||rail.some((n,i)=>!['x0','x1','z0','z1'].includes(n)||(i>0&&n<=rail[i-1]))))throw Error('SHAFT_RAIL_EDGES');
 const f=floorShaftFrame(p);
 if(!c||Object.keys(c).length!==4||Object.keys(c).some(k=>!['x0','x1','z0','z1'].includes(k))||!Object.values(c).every(finite)||c.x1-c.x0<MIN-E||c.z1-c.z0<MIN-E||c.x0<f.x0+EDGE-E||c.x1>f.x1-EDGE+E||c.z0<f.z0+EDGE-E||c.z1>f.z1-EDGE+E)throw Error('FLOOR_SHAFT_BOUNDS');
 return p;
}
// Convex clip in the already-derived local XY plane. Preserve the actual
// plank corner nicks; no rectangular reconstruction of a beveled child.
function clipX(poly,x,positive){
 let out=[];
 const inside=q=>positive?q[0]>=x-E:q[0]<=x+E;
 for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],ia=inside(a),ib=inside(b);if(ia)out.push(a);if(ia!==ib){const t=(x-a[0])/(b[0]-a[0]);out.push([x,a[1]+t*(b[1]-a[1])]);}}
 return out.filter((q,i)=>Math.hypot(q[0]-out[(i+out.length-1)%out.length][0],q[1]-out[(i+out.length-1)%out.length][1])>E);
}
const area=p=>Math.abs(p.reduce((s,q,i)=>s+q[0]*p[(i+1)%p.length][1]-q[1]*p[(i+1)%p.length][0],0))/2;
export function deriveFloorWithShaft(p,{maxChildren=256}={}){
 validateFloorShaftPart(p);const c=p.meta.floorShaft;if(!c)throw Error('FLOOR_SHAFT_ABSENT');
 const ordinary={...p,meta:{...p.meta}};delete ordinary.meta.floorShaft;delete ordinary.meta.shaftRail;
 const src=deriveFloorPlanks(ordinary,{maxChildren}),out=[];
 for(const child of src){
  const q=child.part,x0=Math.min(...q.poly.map(a=>a[0])),x1=Math.max(...q.poly.map(a=>a[0])),[z0,z1]=q.z;
  if(x1<=c.x0+E||x0>=c.x1-E||z1<=c.z0+E||z0>=c.z1-E){out.push(child);continue;}
  const re=[['left',x0,Math.min(x1,c.x0),z0,z1],['right',Math.max(x0,c.x1),x1,z0,z1],['near',Math.max(x0,c.x0),Math.min(x1,c.x1),z0,Math.min(z1,c.z0)],['far',Math.max(x0,c.x0),Math.min(x1,c.x1),Math.max(z0,c.z1),z1]];
  for(const [tag,a,b,d,e] of re){
   if(b-a<=E||e-d<=E)continue;
   const poly=clipX(clipX(q.poly,a,true),b,false);if(poly.length<3||area(poly)<1e-8)continue;
   const id=child.childId+'/shaft/'+tag,ys=poly.map(v=>v[1]),meta={...q.meta,widthM:b-a,height:Math.max(...ys)-Math.min(...ys),baseY:Math.min(...ys),depthM:e-d,materialChildId:child.childId};
   out.push({...child,childId:id,shaftCut:tag,part:{...q,id,poly,z:[d,e],meta}});
  }
 }
 if(p.meta.shaftRail)out.push(...deriveShaftRail(p,maxChildren-out.length));
 if(out.length>maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 if(!out.some(c=>c.floorBase)||!out.some(c=>c.floorPlank))throw Error('FLOOR_SHAFT_MISSING_FLOOR');
 return out;
}
export function previewFloorShaft(board,id,opening,opts={}){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead||opts.expectedVersion!==board.get(id).version)throw Error('FLOOR_SHAFT_STALE_REQUEST');
 return board.previewControlledEdit(id,{...opts,op:'floor_shaft',transform:p=>{floorShaftFrame(p);const meta={...p.meta};if(opening===null){delete meta.floorShaft;delete meta.shaftRail;}else {if(meta.shaftRail&&['x0','x1','z0','z1'].some(k=>meta.floorShaft[k]!==opening[k]))throw Error('SHAFT_RAIL_REMOVE_BEFORE_EDIT');meta.floorShaft={...opening};}return validateFloorShaftPart({...p,meta})}});
}

// All real timber: no invisible barrier, no walk-physics change. The entire
// band sits on the retained solid floor, never over the opening. Individual
// post gap is less than the body's narrowest horizontal extent.
export function deriveShaftRail(p,maxChildren=256){
 validateFloorShaftPart(p);const c=p.meta.floorShaft,edges=p.meta.shaftRail;
 if(!edges)return [];
 const {top}=floorShaftFrame(p),size=.048,pitch=Math.min(.17,2*RAT_WALK_BODY.halfX*.76),height=.64,out=[];
 const tint=(v,t)=>[16,8,0].reduce((q,s)=>q|(Math.min(255,Math.round(((v>>s)&255)*t))<<s),0);
 function emit(edge,tag,x0,x1,z0,z1,y0,y1,grain){
  if(out.length>=maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
  const id=p.id+'/shaft-rail/'+edge+'/'+tag,seed=stableSubpartSeed(p.id,id,'shaft_rail');
  const meta={widthM:x1-x0,height:y1-y0,baseY:y0,depthM:z1-z0,yawRad:p.yaw,origin:p.origin,construction:'solid',surfaceFinish:defaultSurfaceFinish('wood'),grainAxis:grain,uvAnchorMode:'local',sourceId:p.id,materialChildId:id,isSubpart:true};
  out.push({sourceId:p.id,childId:id,shaftRail:edge,part:{...p,id,seedVal:seed,color:tint(p.color,.76+seed*.18),poly:[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],z:[z0,z1],meta}});
 }
 for(const edge of edges){
  const x=edge[0]==='x',low=edge[1]==='0',bound=c[edge],a=x?c.z0:c.x0,b=x?c.z1:c.x1;
  const lo=low?bound-size-.007:bound+.007,hi=lo+size;
  const prism=(tag,s,e,y0,y1,grain)=>x?emit(edge,tag,lo,hi,s,e,y0,y1,grain):emit(edge,tag,s,e,lo,hi,y0,y1,grain);
  const n=Math.ceil((b-a-size)/pitch);
  if(n<1||out.length+n+2>maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
  for(let i=0;i<=n;i++){
   const s=a+(b-a-size)*i/n,seed=stableSubpartSeed(p.id,p.id+'/shaft-rail/'+edge+'/post'+i,'shaft_rail');
   prism('post'+i,s,s+size,top-.003,top+height-.017+seed*.008,'y');
  }
  prism('handrail',a,b,top+height-.02,top+height+.036,'x');
 }
 return out;
}
export function previewShaftRail(board,id,edges,opts={}){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead||opts.expectedVersion!==board.get(id).version)throw Error('SHAFT_RAIL_STALE_REQUEST');
 return board.previewControlledEdit(id,{...opts,op:'floor_shaft',transform:p=>{
  if(!p.meta?.floorShaft)throw Error('SHAFT_RAIL_NEEDS_OPENING');
  if(!Array.isArray(edges))throw Error('SHAFT_RAIL_EDGES');
  const meta={...p.meta};if(edges.length)meta.shaftRail=[...edges];else delete meta.shaftRail;
  return validateFloorShaftPart({...p,meta});
 }});
}

// Opt-in one-click three-sided rail only when the actual stair corridor
// proves exactly one forbidden edge. Ambiguous layouts stay manual.
export function previewThreeShaftRails(board,id,opts={}){
 if(board.list().filter(r=>r.part.meta?.stair?.upperId===id).length!==1)throw Error('SHAFT_RAIL_NEEDS_ONE_STAIR');
 const allowed=[];
 for(const e of ['x0','x1','z0','z1'])try{
  const d=previewShaftRail(board,id,[e],opts);d.cancel();allowed.push(e);
 }catch(err){if(err.message!=='STAIR_OBSTRUCTED')throw err;}
 if(allowed.length!==3)throw Error('SHAFT_RAIL_AMBIGUOUS_ENTRANCE');
 return previewShaftRail(board,id,allowed,opts);
}
