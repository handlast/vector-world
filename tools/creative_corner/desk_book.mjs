// One authored hardcover journal, bound to a real table top in the Board.
// No scene graph attachment or secondary persistence authority.
import {manualTiltFrame} from './manual_tilt.mjs';
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
import {coverageOfFurnitureTop,cachedFurnitureWorld} from './furniture_table.mjs';
import {walkBoxAgainstWorld} from './walk_collision.mjs';
const eps=1e-6,near=(a,b)=>Math.abs(a-b)<=Math.max(eps,Math.abs(b)*2**-21),angleNear=(a,b)=>Math.abs(Math.sin((a-b)/2))<1e-8;
const local=(p,x,z)=>{const c=Math.cos(p.yaw),s=Math.sin(p.yaw),dx=x-p.origin[0],dz=z-p.origin[1];return [c*dx-s*dz,s*dx+c*dz];};
const world=(p,x,z)=>{const c=Math.cos(p.yaw),s=Math.sin(p.yaw);return [p.origin[0]+c*x+s*z,p.origin[1]-s*x+c*z];};
export const isDeskBook=p=>p?.meta?.construction==='deskBook';
export const isBookRecipe=id=>id==='deskBook';
export function bookAnchor(host,x,z,yaw){if(host?.part?.meta?.construction!=='woodTable')throw Error('BOOK_NEEDS_TABLE');const [u,v]=local(host.part,x,z);return {hostId:host.id,childId:host.id+'/furniture/top',hostVersion:host.version,hostGeneration:host.generation,u,v,yaw:yaw-host.part.yaw};}
export function validateBookPart(p){
 const m=p?.meta??{},a=m.deskAnchor;
 if(!isDeskBook(p)){if(a!==undefined)throw Error('BOOK_ANCHOR_RECIPE');return p;}
 if(!a||typeof a!=='object'||Array.isArray(a)||Object.keys(a).length!==7||Object.keys(a).some(k=>!['hostId','childId','hostVersion','hostGeneration','u','v','yaw'].includes(k))||typeof a.hostId!=='string'||!a.hostId.startsWith(p.id.split('/')[0]+'/')||a.hostId===p.id||a.childId!==a.hostId+'/furniture/top'||![a.hostVersion,a.hostGeneration].every(x=>Number.isSafeInteger(x)&&x>=1)||![a.u,a.v,a.yaw].every(Number.isFinite)||p.role!=='wood'||['openings','roof','stair','ceiling','floorFit','floorShaft','shaftRail','roundFloor','furnitureHost','logJoint','connections'].some(k=>m[k]!==undefined))throw Error('BOOK_INVALID_SOURCE');
 const {widthM:w,depthM:d,height:h,baseY:y}=m,f=manualTiltFrame(p);
 if(![w,d,h,y].every(Number.isFinite)||w<.12||w>.32||d<.09||d>.24||h<.025||h>.06||Math.abs(f.angleRad)>1e-8||!near(f.lowestY,y)||Math.abs(f.center[0]-p.origin[0])+Math.abs(f.center[2]-p.origin[1])>eps)throw Error('BOOK_DIMENSIONS_WAIT');
 return p;
}
export function bookHost(p,records){
 validateBookPart(p);const a=p.meta.deskAnchor,r=records.find(x=>x.id===a.hostId);
 if(!r||r.part.meta?.construction!=='woodTable'||r.version!==a.hostVersion||r.generation!==a.hostGeneration)throw Error('BOOK_HOST_MOVED_OR_STALE');
 const h=r.part,xy=world(h,a.u,a.v);
 if(!near(p.meta.baseY,h.meta.baseY+h.meta.height)||Math.hypot(xy[0]-p.origin[0],xy[1]-p.origin[1])>eps||!angleNear(p.yaw,h.yaw+a.yaw))throw Error('BOOK_ANCHOR_MISMATCH');
 return r;
}
export function validateBookGroups(records){for(const r of records)if(isDeskBook(r.part)||r.part.meta?.deskAnchor!==undefined)bookHost(r.part,records);}
export function reanchorBookEdit(p,before,host){
 // Existing parent/child/generation and version cannot be forged or switched.
 const a=p.meta?.deskAnchor,q=before.meta.deskAnchor;
 if(!isDeskBook(p)||!isDeskBook(before)||!a||JSON.stringify(a)!==JSON.stringify(q))throw Error('BOOK_RECIPE_BOUND');
 bookHost(before,[host]);return {...p,meta:{...p.meta,deskAnchor:bookAnchor(host,...p.origin,p.yaw)}};
}
export function followBookHost(book,hostNext,version){
 const old=book.meta.deskAnchor,a={...old,hostVersion:version},o=world(hostNext,a.u,a.v),yaw=hostNext.yaw+a.yaw,y=hostNext.meta.baseY+hostNext.meta.height,dy=y-book.meta.baseY;
 return {...book,origin:o,yaw,poly:book.poly.map(([x,v])=>[x,v+dy]),meta:{...book.meta,origin:o,yawRad:yaw,baseY:y,deskAnchor:a}};
}
export function deriveDeskBook(p){
 validateBookPart(p);const {widthM:w,depthM:d,height:h,baseY:y}=p.meta,cover=Math.min(.006,h*.16),labelH=Math.min(.002,h*.045),spine=Math.min(.018,w*.11),rim=.004,out=[];
 const add=(name,x0,x1,y0,y1,z0,z1,color)=>{const id=p.id+'/book/'+name,m={...p.meta,construction:'solid',surfaceFinish:'paint_matte',sourceId:p.id,materialChildId:id,isSubpart:true,uvAnchorMode:'local',widthM:x1-x0,height:y1-y0,depthM:z1-z0,baseY:y0};delete m.deskAnchor;delete m.grainAxis;out.push({sourceId:p.id,childId:id,bookPart:name,part:{...p,id,role:'concrete',color,seedVal:stableSubpartSeed(p.id,name,'desk_book'),meta:m,poly:[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],z:[z0,z1]}});};
 const top=y+h-labelH;
 add('bottom-cover',-w/2,w/2,y,y+cover,-d/2,d/2,p.color);
 add('page-block',-w/2+spine,w/2-rim,y+cover,top-cover,-d/2+rim,d/2-rim,0xe7d3a7);
 add('spine',-w/2,-w/2+spine,y+cover,top-cover,-d/2,d/2,p.color);
 add('top-cover',-w/2,w/2,top-cover,top,-d/2,d/2,p.color);
 add('gold-label',-w*.16,w*.26,top,y+h,-d*.20,d*.20,0xc7a65a);
 return out;
}
export function validateBookAgainst(p,records,baked){
 const host=bookHost(p,records),{widthM:w,depthM:d,height:h,baseY:y}=p.meta,child=p.meta.deskAnchor.childId;
 const coverage=coverageOfFurnitureTop(baked,host.id,child,y,p,{x0:-w/2,x1:w/2,z0:-d/2,z1:d/2});if(coverage<.9999||coverage>1.0001)throw Error('BOOK_TOP_EDGE_MOVE_FIRST');
 const c=Math.cos(p.yaw),s=Math.sin(p.yaw),box={center:[p.origin[0],y+h/2,p.origin[1]],half:[w/2-.0002,h/2-.0002,d/2-.0002],axes:[[c,0,-s],[0,1,0],[s,0,c]]};
 const hit=walkBoxAgainstWorld(cachedFurnitureWorld(baked),box,id=>id===p.id||id.startsWith(p.id+'/book/')||id===child);
 if(hit)throw Error('BOOK_OBSTRUCTED:'+hit);
 return coverage;
}
export function validateBooksClearance(records,baked){for(const r of records)if(isDeskBook(r.part))validateBookAgainst(r.part,records,baked);}
