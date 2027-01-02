// Real timber underlay for an existing ceramic-tiled, rectangular timber house.
// We consume only the existing explicitly linked wall records. Missing/mixed
// hosts do not guess a material. Gable siding is a real strip of the triangular
// prism with a backing, not a color stripe and not part of the structural ledger.
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {explicitTimberHosts,hasTimberRoofRecipe} from './eave_timber.mjs';
import {planShedTimberClosure} from './roof_generator.mjs';
const E=1e-8,area=p=>p.reduce((s,q,i)=>{const r=p[(i+1)%p.length];return s+q[0]*r[1]-q[1]*r[0]},0)/2;
const rgb=c=>[(c>>16)&255,(c>>8)&255,c&255];
const encode=v=>v.reduce((a,b)=>(a<<8)|Math.max(0,Math.min(255,Math.round(b))),0);
function shade(c,f){return encode(rgb(c).map(x=>x*f))}
function mix(a,b,t){return encode(rgb(a).map((x,i)=>x*(1-t)+rgb(b)[i]*t))}
function clipX(poly,x,positive){
 const out=[];for(let i=0;i<poly.length;i++){
  const a=poly[i],b=poly[(i+1)%poly.length],ai=positive?a[0]>=x-E:a[0]<=x+E,bi=positive?b[0]>=x-E:b[0]<=x+E;
  if(ai)out.push(a);if(ai!==bi){const t=(x-a[0])/(b[0]-a[0]);out.push([x,a[1]+t*(b[1]-a[1])]);}
 }
 const clean=out.filter((v,i)=>!i||Math.hypot(v[0]-out[i-1][0],v[1]-out[i-1][1])>E);
 if(clean.length>1&&Math.hypot(clean[0][0]-clean.at(-1)[0],clean[0][1]-clean.at(-1)[1])<E)clean.pop();
 return clean;
}
function woodPart(p,id,color,poly,z,sourceId,grainAxis='y'){
 const xs=poly.map(q=>q[0]),ys=poly.map(q=>q[1]);
 // Use the original rectangular local UV frame for wood even on a true
 // triangular/cut board, preserve metric grain orientation along height.
 const frame=p.meta.uvFrameSource??{poly:[[Math.min(...p.poly.map(q=>q[0])),Math.min(...p.poly.map(q=>q[1]))],[Math.max(...p.poly.map(q=>q[0])),Math.min(...p.poly.map(q=>q[1]))],[Math.max(...p.poly.map(q=>q[0])),Math.max(...p.poly.map(q=>q[1]))],[Math.min(...p.poly.map(q=>q[0])),Math.max(...p.poly.map(q=>q[1]))]],origin:p.origin,yaw:p.yaw,z:p.z,meta:{widthM:Math.max(...p.poly.map(q=>q[0]))-Math.min(...p.poly.map(q=>q[0]))}};
 return {...p,id,role:'wood',color,poly,z,meta:{...p.meta,sourceId,materialChildId:id,isSubpart:true,surfaceFinish:defaultSurfaceFinish('wood'),uvFrameSource:frame,grainAxis,widthM:Math.max(...xs)-Math.min(...xs),height:Math.max(...ys)-Math.min(...ys),depthM:z[1]-z[0],baseY:Math.min(...ys)}};
}
const boardCount=w=>Math.max(1,Math.min(24,Math.ceil(w/.27)));
export function timberRoofHosts(parent,parts){
 const r=parent?.meta?.roof;
 if(parent?.role!=='tile'||r?.cladding!=='craft'||r?.footprintKind!=='rectangle'||r?.style==='flat'||!Array.isArray(r?.wallIds)||new Set(r.wallIds).size!==4)return null;
 const index=new Map(parts.map(p=>[p.id,p])),hosts=r.wallIds.map(id=>index.get(id));
 if(hasTimberRoofRecipe(parent))return explicitTimberHosts(parent,parts);
 return hosts.length===4&&hosts.every(w=>w?.role==='wood'&&w.meta?.construction==='logWall')?hosts:null;
}
export function timberRoofReserve(parent,parts,shedClosure){
 const r=parent?.meta?.roof;
 if(r?.style==='shed'){
  const q=shedClosure??planShedTimberClosure(parent,parts);
  if(!q.ok)return 0;
  return q.pieces.filter(p=>p.name!=='shed_low_end').reduce((n,p)=>n+boardCount(p.name==='shed_high_end'?p.z[1]-p.z[0]:Math.max(...p.poly.map(q=>q[0]))-Math.min(...p.poly.map(q=>q[0]))),0);
 }
 const hosts=timberRoofHosts(parent,parts);
 if(!hosts||r.style!=='gable'||!r.gableInfill||hosts.some(w=>w.meta.construction!=='logWall'))return 0;
 return 2*boardCount(r.ridgeAxis==='x'?r.spanZ:r.spanX);
}
function endWallColor(hosts,p,front){
 const avg=encode([0,1,2].map(i=>hosts.reduce((n,w)=>n+rgb(w.color)[i],0)/hosts.length));
 if(front==null)return avg;
 // Gable ends lie on opposite signed local-z face planes. Only walls whose
 // actual long axis runs along the gable x direction qualify. Refuse ambiguous
 // end matches instead of stealing color from a side wall.
 const yaw=p.yaw,co=Math.cos(yaw),si=Math.sin(yaw);
 const candidates=hosts.filter(w=>Math.abs(Math.cos(w.yaw-yaw))>.97).map(w=>({w,z:si*(w.origin[0]-p.origin[0])+co*(w.origin[1]-p.origin[1])})).filter(q=>front?q.z>0:q.z<0);
 return candidates.length===1?candidates[0].w.color:avg;
}
/** Split only the exterior skin of a true support prism; backing and
 * siding occupy disjoint sub-volumes of that prism, never added thickness.
 * The high long wall's visible face points along local +x, unlike gables.
 */
function finishShedInfill(c,available){
 const p=c.part,high=c.roofPart==='shed_high_end',front=c.roofPart==='shed_side_front';
 if(c.roofPart==='shed_low_end')return [c];
 const x0=Math.min(...p.poly.map(q=>q[0])),x1=Math.max(...p.poly.map(q=>q[0]));
 const [z0,z1]=p.z,w=high?z1-z0:x1-x0,depth=high?x1-x0:z1-z0;
 const boards=boardCount(w),t=Math.min(.028,depth*.23);
 if(boards>available||t<.012)return [c];
 let backingPoly=p.poly,backingZ=p.z,facePoly=p.poly,faceZ=p.z;
 if(high){
  backingPoly=clipX(p.poly,x1-t,false);
  facePoly=clipX(p.poly,x1-t,true);
 }else{
  backingZ=front?[z0,z1-t]:[z0+t,z1];
  faceZ=front?[z1-t,z1]:[z0,z0+t];
 }
 const generated=[];
 for(let i=0;i<boards;i++){
  const id=c.childId+'/board/'+i,f=stableSubpartSeed(c.sourceId,id,'shed_wood');
  const start=(high?z0:x0)+w*i/boards+(i>0?.003:0);
  const end=(high?z0:x0)+w*(i+1)/boards-(i<boards-1?.003:0);
  const poly=high?facePoly:clipX(clipX(facePoly,start,true),end,false),z=high?[start,end]:faceZ;
  if(poly.length<3||area(poly)<1e-5||z[1]-z[0]<.01)continue;
  generated.push({...c,childId:id,roofPart:c.roofPart+'/board/'+i,part:woodPart(p,id,shade(p.color,.84+.24*f),poly,z,c.sourceId),timberShedBoard:true,timberShedInfill:false});
 }
 if(!generated.length||backingPoly.length<3||area(backingPoly)<1e-5)return [c];
 return [{...c,part:woodPart(p,c.childId,shade(p.color,.65),backingPoly,backingZ,c.sourceId),timberShedBacking:true},...generated];
}
export function timberRoofFinish(children,parts,maxBoard=1024,maxParent=256){
 const byId=new Map(parts.map(p=>[p.id,p])),parents=new Map(),out=[],recipeHosts=new Map();let extra=0;
 for(const p of parts.filter(hasTimberRoofRecipe)){const own=children.filter(c=>c.sourceId===p.id);if(!own.length)continue;recipeHosts.set(p.id,explicitTimberHosts(p,parts));if(!own.some(c=>c.shingle)||!own.some(c=>c.roofPart==='slope_left')||!own.some(c=>c.roofPart==='slope_right'))throw Error('RAFTERS_NO_REAL_TIMBER_DECK');}
 for(const c of children)parents.set(c.sourceId,(parents.get(c.sourceId)??0)+1);
 for(const c of children){
  const p=c.part,parent=byId.get(c.sourceId),hosts=recipeHosts.get(c.sourceId)??timberRoofHosts(parent,parts);
  if(c.timberShedInfill){
   const next=finishShedInfill(c,Math.min(maxBoard-children.length-extra,maxParent-(parents.get(c.sourceId)??0)));
   out.push(...next);const n=next.length-1;extra+=n;parents.set(c.sourceId,(parents.get(c.sourceId)??0)+n);continue;
  }
  if(!hosts||c.shingle){out.push(c);continue;}
  const roofPart=c.roofPart,wallColor=endWallColor(hosts,p,roofPart==='gable_front'?true:roofPart==='gable_back'?false:null);
  if(['slope_left','slope_right','shed_slab'].includes(roofPart)){
   const color=mix(wallColor,0x705641,.62);
   out.push({...c,part:woodPart(p,c.childId,color,p.poly,p.z,c.sourceId,'x'),timberUnderlay:true});continue;
  }
  if(!['gable_front','gable_back'].includes(roofPart)){out.push(c);continue;}
  const x0=Math.min(...p.poly.map(q=>q[0])),x1=Math.max(...p.poly.map(q=>q[0])),w=x1-x0;
  const boards=boardCount(w),t=Math.min(.028,(p.z[1]-p.z[0])*.23),front=roofPart==='gable_front';
  // Explicit board-wall option keeps the exact original roof geometry and tile count.
  if(hosts.some(w=>w.meta.construction!=='logWall')){out.push({...c,part:woodPart(p,c.childId,shade(wallColor,.92),p.poly,p.z,c.sourceId),timberGable:true});continue;}
  // Deterministic budget fallback to real wood infill with no extra children.
  if(children.length+extra+boards>maxBoard||(parents.get(c.sourceId)??0)+boards>maxParent||t<.012){
   out.push({...c,part:woodPart(p,c.childId,shade(wallColor,.92),p.poly,p.z,c.sourceId),timberGable:true});continue;
  }
  const backing=front?[p.z[0],p.z[1]-t]:[p.z[0]+t,p.z[1]],faceZ=front?[p.z[1]-t,p.z[1]]:[p.z[0],p.z[0]+t];
  const generated=[];
  for(let i=0;i<boards;i++){
   const id=c.childId+'/board/'+i,f=stableSubpartSeed(c.sourceId,id,'gable_wood');
   const l=x0+w*i/boards+(i>0?.003:0),rr=x0+w*(i+1)/boards-(i<boards-1?.003:0);
   const poly=clipX(clipX(p.poly,l,true),rr,false);
   if(poly.length<3||area(poly)<1e-5)continue;
   generated.push({...c,childId:id,roofPart:roofPart+'/board/'+i,part:woodPart(p,id,shade(wallColor,.84+.24*f),poly,faceZ,c.sourceId),timberGableBoard:true});
  }
  out.push({...c,part:woodPart(p,c.childId,shade(wallColor,.65),p.poly,backing,c.sourceId),timberGable:true},...generated);
  extra+=generated.length;parents.set(c.sourceId,(parents.get(c.sourceId)??0)+generated.length);
 }
 return out;
}
