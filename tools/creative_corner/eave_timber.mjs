// Exposed visible under-deck timbers for the actual ceramic/wood gable.
// Separate interior lengths and eave tails are seated against the continuous
// wood deck. They deliberately stop outside the nominal wall envelope;
// neither an engineering load model nor a hidden beam through the wall.
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {detectClosedWallLoops} from './roof_generator.mjs';
import {compileWalkWorld} from './walk_collision.mjs';
const E=2e-5,clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
export const hasExposedRafters=p=>p?.meta?.roof?.rafters==='exposed';
export const hasTimberRoofRecipe=p=>['exposed','underlay'].includes(p?.meta?.roof?.rafters);
export const isTimberRoofWall=w=>w?.role==='wood'&&['solid','logWall'].includes(w.meta?.construction)&&Math.abs(w.meta?.tiltRad??0)<E&&Math.abs(w.meta?.rollRad??0)<E&&Array.isArray(w.poly)&&w.poly.length===4&&Math.abs(w.poly[1][1]-w.poly[0][1])<E&&Math.abs(w.poly[2][1]-w.poly[3][1])<E&&Math.abs(w.poly[1][0]-w.poly[2][0])<E&&Math.abs(w.poly[0][0]-w.poly[3][0])<E;
export function explicitTimberHosts(parent,parts){
 assertRafterRecipe(parent);const cfg=parent.meta.roof,index=new Map(parts.map(p=>[p.id,p]));
 if(!cfg.wallIds||cfg.wallIds.length!==4||new Set(cfg.wallIds).size!==4||!cfg.wallIds.every(id=>isTimberRoofWall(index.get(id))))throw Error('RAFTERS_REQUIRES_UPRIGHT_TIMBER_HOSTS');
 const hosts=cfg.wallIds.map(id=>index.get(id)),loop=detectClosedWallLoops(hosts.map(p=>({id:p.id,part:p,version:1,generation:1})),{wallIds:cfg.wallIds})[0];
 if(!loop||loop.footprintKind!=='rectangle'||Math.abs(loop.spanX-cfg.spanX)>E||Math.abs(loop.spanZ-cfg.spanZ)>E||Math.hypot(...loop.center.map((v,i)=>v-parent.origin[i]))>E||Math.abs(Math.sin(loop.yaw-parent.yaw))>E)throw Error('RAFTERS_HOST_BINDING_MISMATCH');
 if(hosts.some(w=>Math.abs(Math.max(...w.poly.map(q=>q[1]))-cfg.eaveY)>.012)||Math.abs(cfg.elevationOffsetM)>.015)throw Error('RAFTERS_HOST_HEIGHT');
 return hosts;
}
export function assertRafterRecipe(p){if(hasTimberRoofRecipe(p)&&(p.role!=='tile'||p.meta.roof.style!=='gable'||p.meta.roof.footprintKind!=='rectangle'||p.meta.roof.cladding!=='craft'))throw Error('RAFTERS_REQUIRES_RECTANGULAR_CERAMIC_GABLE');}
function tint(c,k,w){return [16,8,0].reduce((n,s,i)=>n|(Math.round(clamp(((c>>s)&255)*k+w*[1,.4,-.25][i],0,255))<<s),0);}
function toLocal(p,world){const c=Math.cos(p.yaw),s=Math.sin(p.yaw),x=world[0]-p.origin[0],z=world[2]-p.origin[1];return [c*x-s*z,world[1],s*x+c*z]}
function toWorld(p,v){const c=Math.cos(p.yaw),s=Math.sin(p.yaw);return [p.origin[0]+c*v[0]+s*v[2],v[1],p.origin[1]-s*v[0]+c*v[2]]}
function hostBounds(w,deck){
 if(!isTimberRoofWall(w))throw Error('RAFTERS_REQUIRES_UPRIGHT_TIMBER_HOSTS');
 const points=w.poly.flatMap(([x,y])=>w.z.map(z=>toLocal(deck,toWorld(w,[x,y,z])))),span=i=>[Math.min(...points.map(p=>p[i])),Math.max(...points.map(p=>p[i]))];
 const diff=w.yaw-deck.yaw,ax=Math.abs(Math.cos(diff)),az=Math.abs(Math.sin(diff));
 if(Math.max(ax,az)<1-1e-6)throw Error('RAFTERS_HOST_AXIS_MISMATCH');
 return {id:w.id,axis:ax>az?'x':'z',x:span(0),y:span(1),z:span(2)};
}
export function rafterHostPlan(parent,deck,parts){
 assertRafterRecipe(parent);const cfg=parent.meta.roof,index=new Map(parts.map(p=>[p.id,p]));
 if(!cfg.wallIds||cfg.wallIds.length!==4||cfg.wallIds.some(id=>!index.has(id)))throw Error('RAFTERS_HOSTS_MISSING');
 const loop=detectClosedWallLoops(cfg.wallIds.map(id=>({id,part:index.get(id),version:1,generation:1})),{wallIds:cfg.wallIds})[0];
 if(!loop||loop.footprintKind!=='rectangle'||Math.abs(loop.spanX-cfg.spanX)>E||Math.abs(loop.spanZ-cfg.spanZ)>E||Math.hypot(...loop.center.map((v,i)=>v-parent.origin[i]))>E||Math.abs(Math.sin(loop.yaw-parent.yaw))>E)throw Error('RAFTERS_HOST_BINDING_MISMATCH');
 const hosts=cfg.wallIds.map(id=>hostBounds(index.get(id),deck)),s=hosts.filter(w=>w.axis==='z').sort((a,b)=>a.x[0]-b.x[0]),e=hosts.filter(w=>w.axis==='x').sort((a,b)=>a.z[0]-b.z[0]);
 if(s.length!==2||e.length!==2||s[0].x[1]>=-.08||s[1].x[0]<=.08||e[0].z[1]>=-.08||e[1].z[0]<=.08)throw Error('RAFTERS_HOST_LAYOUT');
 if(hosts.some(h=>Math.abs(h.y[1]-cfg.eaveY)>.012)||Math.abs(cfg.elevationOffsetM)>.015)throw Error('RAFTERS_HOST_HEIGHT');
 const base=Math.max(...hosts.map(h=>h.y[0]),...parts.filter(p=>p.meta?.floorFit?.wallIds?.every(id=>cfg.wallIds.includes(id))).map(p=>p.meta.baseY+p.meta.height)),run=Math.max(...deck.poly.map(p=>Math.abs(p[0]))),half=run-cfg.overhangM,ridgeHalf=Math.max(...deck.z.map(Math.abs))-cfg.overhangM;
 if(s[0].x[0]<-half-E||s[1].x[1]>half+E||e[0].z[0]<-ridgeHalf-E||e[1].z[1]>ridgeHalf+E)throw Error('RAFTERS_HOST_BINDING_MISMATCH');
 const z0=e[0].z[1]+.045,z1=e[1].z[0]-.045;
 if(z1-z0<.5)throw Error('RAFTERS_INTERIOR_TOO_SHORT');
 // The long support planes must cover the full usable rafter station range.
 if(s.some(w=>w.z[0]>z0+E||w.z[1]<z1-E))throw Error('RAFTERS_HOST_LENGTH');
 return {side:s,end:e,base,z0,z1};
}
export function appendExposedRafters(children,parts,maxBoard=1024,maxParent=256){
 const index=new Map(parts.map(p=>[p.id,p])),out=[...children];
 const roofs=[...new Set(children.map(c=>c.sourceId))].map(id=>index.get(id)).filter(hasExposedRafters);
 for(const parent of roofs){
  assertRafterRecipe(parent);const cfg=parent.meta.roof;
  if(parts.some(p=>p.meta?.ceiling&&p.meta.ceiling.wallIds?.some(id=>cfg.wallIds.includes(id))))throw Error('RAFTERS_CEILING_CONFLICT');
  const current=out.filter(c=>c.sourceId===parent.id),left=current.find(c=>c.roofPart==='slope_left'&&c.timberUnderlay),right=current.find(c=>c.roofPart==='slope_right'&&c.timberUnderlay);
  if(!left||!right||!current.some(c=>c.shingle))throw Error('RAFTERS_NO_REAL_TIMBER_DECK');
  const plan=rafterHostPlan(parent,left.part,parts),remaining=Math.min(12,maxParent-current.length,maxBoard-out.length);
  const count=Math.min(Math.floor(remaining/4),Math.max(2,Math.ceil((plan.z1-plan.z0)/.98)));
  if(count<2)throw Error('RAFTERS_CHILD_BUDGET');
  const step=(plan.z1-plan.z0)/count;
  for(let i=0;i<count;i++)for(const [deck,side,sign] of [[left,plan.side[0],-1],[right,plan.side[1],1]]){
   const p=deck.part,[a,b]=p.poly,dx=b[0]-a[0],m=(b[1]-a[1])/dx,y=x=>a[1]+(x-a[0])*m,run=Math.max(Math.abs(a[0]),Math.abs(b[0]));
   const rand=k=>stableSubpartSeed(parent.id,'rafter/'+i+'/'+side.id+'/'+k,'wood');
   const zc=plan.z0+step*(i+.5)+(rand('offset')-.5)*Math.min(.035,step*.08),width=Math.min(.145,step*.3)*(.86+.22*rand('width')),z=[zc-width/2,zc+width/2];
   const thickness=Math.min(.142,.052+width*.62)*(1+.14*(rand('depth')-.5));
   const edge=.02,outer=sign<0?[-run,side.x[0]-edge]:[side.x[1]+edge,run],inner=sign<0?[side.x[1]+edge,-.018]:[.018,side.x[0]-edge];
   for(const [type,range] of [['tail',outer],['inner',inner]]){
    const [x0,x1]=range;if(x1-x0<(type==='tail'?.09:.22))throw Error('RAFTERS_INSUFFICIENT_SPAN');
    if(Math.min(y(x0),y(x1))-thickness<plan.base+1.8)throw Error('RAFTERS_HEADROOM');
    const low0=y(x0)-thickness,low1=y(x1)-thickness,tip=type==='tail'?Math.min(.019,(x1-x0)*.13,thickness*.23)*(.55+.45*rand('chip')):0;
    let poly=[[x0,low0],[x1,low1],[x1,y(x1)],[x0,y(x0)]];
    if(tip>0&&sign<0)poly=[[x0+tip,low0+m*tip],[x1,low1],[x1,y(x1)],[x0,y(x0)],[x0,low0+tip]];
    if(tip>0&&sign>0)poly=[[x0,low0],[x1-tip,low1-m*tip],[x1,low1+tip],[x1,y(x1)],[x0,y(x0)]];
    const childId=parent.id+'/roof/rafter/'+i+'/'+(sign<0?'left':'right')+'/'+type,angle=Math.atan(m),u=[Math.cos(angle),Math.sin(angle)],v=[-u[1],u[0]],start=[x0,y(x0)],end=[x1,y(x1)];
    const frame={poly:[start,end,[end[0]+v[0]*thickness,end[1]+v[1]*thickness],[start[0]+v[0]*thickness,start[1]+v[1]*thickness]],origin:p.origin,yaw:p.yaw,z,meta:{widthM:Math.hypot(x1-x0,y(x1)-y(x0))}};
    const part={...p,id:childId,color:tint(p.color,1.04+.31*rand('tone'),(rand('warm')-.4)*18),poly,z,meta:{...p.meta,sourceId:parent.id,materialChildId:childId,isSubpart:true,surfaceFinish:defaultSurfaceFinish('wood'),uvFrameSource:frame,grainAxis:'x',widthM:x1-x0,height:Math.max(...poly.map(q=>q[1]))-Math.min(...poly.map(q=>q[1])),depthM:z[1]-z[0],baseY:Math.min(...poly.map(q=>q[1]))}};
    out.push({sourceId:parent.id,childId,roofPart:'rafter/'+i+'/'+(sign<0?'left':'right')+'/'+type,part,exposedRafter:{deckId:deck.childId,type,station:i,hostId:side.id,range,z,slope:m}});
   }
  }
 }
 return out;
}
function overlap(a,b){
 if([0,1,2].some(i=>Math.min(a.box.hi[i],b.box.hi[i])-Math.max(a.box.lo[i],b.box.lo[i])<=E))return false;
 if(!a.convex||!b.convex)throw Error('RAFTERS_COMPLEX_CLEARANCE_WAIT');
 const axes=[...a.faces,...b.faces];for(const p of a.edges)for(const q of b.edges){let n=cross(p,q),l=Math.hypot(...n);if(l>1e-8)axes.push(n.map(v=>v/l));}
 for(const n of axes){const p=a.vertices.map(v=>dot(v,n)),q=b.vertices.map(v=>dot(v,n));if(Math.min(Math.max(...p),Math.max(...q))-Math.max(Math.min(...p),Math.min(...q))<=E)return false;}return true;
}
export function validateExposedRafters(baked){
 const rafters=baked.children.filter(c=>c.exposedRafter);if(!rafters.length)return;
 const world=compileWalkWorld(baked),solid=new Map(world.solids.map(s=>[s.id,s])),children=new Map(baked.children.map(c=>[c.childId,c]));
 for(const c of rafters){
  const q=c.exposedRafter,a=solid.get(c.childId),b=solid.get(q.deckId),deck=children.get(q.deckId)?.part;
  if(!a?.convex||!b?.convex||!deck)throw Error('RAFTERS_INVALID_REAL_SOLID');
  const m=q.slope,co=Math.cos(deck.yaw),si=Math.sin(deck.yaw),L=Math.hypot(m,1),n=[m*co/L,-1/L,-m*si/L];
  const pa=a.vertices.map(v=>dot(v,n)),pb=b.vertices.map(v=>dot(v,n)),plane=Math.max(...pb),contact=a.vertices.filter((v,i)=>Math.abs(pa[i]-plane)<E);
  if(Math.abs(Math.min(...pa)-plane)>E||contact.length<4)throw Error('RAFTERS_NOT_SEATED_ON_DECK');
  const bv=b.vertices.map(v=>toLocal(deck,v)),x=[Math.min(...bv.map(v=>v[0])),Math.max(...bv.map(v=>v[0]))],z=[Math.min(...bv.map(v=>v[2])),Math.max(...bv.map(v=>v[2]))];
  if(contact.map(v=>toLocal(deck,v)).some(v=>v[0]<x[0]-E||v[0]>x[1]+E||v[2]<z[0]-E||v[2]>z[1]+E))throw Error('RAFTERS_CONTACT_OUTSIDE_DECK');
  for(const other of world.query(a.box.lo[0],a.box.lo[2],a.box.hi[0],a.box.hi[2]))if(other.id!==a.id&&overlap(a,other))throw Error('RAFTERS_GEOMETRY_CONFLICT:'+other.id);
 }
}
