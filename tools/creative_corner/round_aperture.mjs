// One static shared door across two actual adjacent near-round wall segments.
// Canonical slices live in the existing openings arrays; there is no second
// authoritative store. The requested width is a conservative world-space
// clear corridor, not the sum of the two curved-wall arc lengths.
import {detectDomeWallLoops} from './roof_dome.mjs';
import {extractPartFootprint} from './connection_advisor.mjs';
import {validateOpeningsForPart,wallLocalBasis} from './wall_openings.mjs';
const EPS=1e-6, END=1e-5, floorY=.18;
const sub=(a,b)=>a.map((v,i)=>v-b[i]),add=(a,b)=>a.map((v,i)=>v+b[i]),mul=(a,s)=>a.map(v=>v*s),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),len=a=>Math.hypot(...a);
const unit=a=>mul(a,1/len(a)), finite=Number.isFinite;
const eligible=r=>{const p=r?.part,f=extractPartFootprint(r);return f&&!f.isRoof&&['solid','logWall','runningBond'].includes(p.meta?.construction??'solid')&&p.role!=='glass'&&Math.abs(f.tiltRad)<1e-7&&Math.abs(f.baseY-floorY)<=.005&&f.height>=.7&&f.longAxisIdx===0?f:null;};
export const hasSharedDoor=p=>(p?.meta?.openings??[]).some(o=>!!o.shared);
export function roundAperturePair(records,hostId,side){
 if(!Array.isArray(records)||!['left','right'].includes(side)||typeof hostId!=='string')throw Error('SHARED_DOOR_INPUT');
 const byId=new Map();for(const r of records){if(byId.has(r.id))throw Error('SHARED_DOOR_DUPLICATE_RECORD');byId.set(r.id,r);}
 const host=byId.get(hostId),a=eligible(host);if(!a)throw Error('SHARED_DOOR_UNSUPPORTED_HOST');
 const loops=detectDomeWallLoops(records).filter(l=>l.wallIds.includes(hostId));
 if(loops.length!==1)throw Error('SHARED_DOOR_NEEDS_LIVE_ROUND_LOOP');
 const loop=loops[0],i=loop.wallIds.indexOf(hostId),n=loop.wallIds.length;
 const h=side==='left'?0:1,A=a.endpoints[h],outA=unit(sub(a.endpoints[1-h],A));
 const near=[];
 for(const peerId of [loop.wallIds[(i+n-1)%n],loop.wallIds[(i+1)%n]]){
  const r=byId.get(peerId),f=eligible(r);if(!f)continue;
  for(let k=0;k<2;k++)if(len(sub(A,f.endpoints[k]))<=END)near.push({r,f,k});
 }
 if(near.length!==1)throw Error('SHARED_DOOR_NO_EXACT_ADJACENT_ENDPOINT');
 const {r:peer,f:b,k}=near[0],B=b.endpoints[k],outB=unit(sub(b.endpoints[1-k],B));
 // Only gentle adjacent segments with identical levels and wall thickness.
 if(dot(outA,outB)>-Math.cos(35*Math.PI/180)||Math.abs(a.baseY-b.baseY)>1e-6||Math.abs(a.topY-b.topY)>1e-6||Math.abs(a.depthM-b.depthM)>1e-6)throw Error('SHARED_DOOR_PAIR_GEOMETRY_UNSUPPORTED');
 const seam=mul(add(A,B),.5),axis=unit(sub(outA,outB)),normal0=[-axis[1],axis[0]],normal=dot(sub(seam,loop.center),normal0)>=0?normal0:mul(normal0,-1);
 function hostFrame(rec,f,which,out){
  const p=rec.part,co=Math.cos(p.yaw),si=Math.sin(p.yaw),u=[co,-si],v=[si,co],inward=mul(which===0?axis:mul(axis,-1),-1);
  // The plane's outward normal points through this host end toward its peer;
  // the two halves share exactly the same plane with opposite signs.
  const nx=dot(inward,u),nz=dot(inward,v);
  const ep=f.endpoints[which===0?h:k],proj=dot(out,which===0?axis:mul(axis,-1)),offset=dot(sub(ep,seam),which===0?axis:mul(axis,-1));
  return {rec,f,side:which===0?side:(k===0?'left':'right'),nx,nz,proj,offset,depthProjection:f.depthM*.5*Math.abs(dot(v,axis))};
 }
 return {loop,seam,axis,normal,hosts:[hostFrame(host,a,0,outA),hostFrame(peer,b,1,outB)]};
}
export function planRoundAperture(records,hostId,{side,id,widthM=.95,heightM=null,frameStyle='frame',frameWidthM=.035,frameRole='wood',frameColor=frameRole==='wood'?0x8f5d34:0x4b5359}={}){
 if(typeof id!=='string'||!id.trim()||id.length>128||!finite(widthM)||widthM<.40||widthM>1.25||!['none','frame'].includes(frameStyle)||!finite(frameWidthM)||frameWidthM<.02||frameWidthM>.06||!['wood','metal'].includes(frameRole)||!Number.isInteger(frameColor)||frameColor<0||frameColor>0xffffff)throw Error('SHARED_DOOR_OPTIONS');
 const pair=roundAperturePair(records,hostId,side),h=heightM??Math.min(1.35,pair.hosts[0].f.height-.15);
 if(!finite(h)||h<.5||h>Math.min(...pair.hosts.map(x=>x.f.height))-.08)throw Error('SHARED_DOOR_HEIGHT');
 const fw=frameStyle==='frame'?frameWidthM:0,results=[];
 for(const x of pair.hosts){
  const basis=wallLocalBasis(x.rec.part);
  // Require both sides individually to guarantee half the requested actual
  // projected corridor, including the depth projection of wall/outer jamb.
  const length=(widthM*.5 + x.depthProjection-x.offset)/x.proj+fw;
  if(!finite(length)||length<=.10||length>basis.width-.035)throw Error('SHARED_DOOR_WIDTH_EXCEEDS_TWO_HOSTS');
  const op={id,kind:'door',u0:x.side==='left'?0:basis.width-length,u1:x.side==='left'?length:basis.width,v0:0,v1:h,frameStyle,frameWidthM,frameRole,frameColor,
   shared:{id,peerId:pair.hosts.find(y=>y!==x).rec.id,seam:x.side,netWidthM:widthM,nx:x.nx,nz:x.nz}};
  results.push({id:x.rec.id,version:x.rec.version,opening:op,lengthM:length});
 }
 return {id,netWidthM:widthM,arcCutM:results.reduce((v,x)=>v+x.lengthM,0),heightM:h,clearHeightM:h-fw,seam:pair.seam,axis:pair.axis,normal:pair.normal,results};
}
export function validateSharedOpeningGroups(records){
 const groups=new Map();
 for(const r of records)for(const op of r.part?.meta?.openings??[])if(op.shared){
  if(!groups.has(op.shared.id))groups.set(op.shared.id,[]);groups.get(op.shared.id).push({r,op});
 }
 if(!groups.size)return [];
 const plans=[];
 for(const [id,entries] of groups){
  if(entries.length!==2||entries[0].r.id===entries[1].r.id)throw Error('SHARED_DOOR_ORPHAN');
  const [{r,op},{r:peer,op:other}]=entries;
  if(op.shared.peerId!==peer.id||other.shared.peerId!==r.id||op.id!==id||other.id!==id||op.frameStyle!==other.frameStyle||op.frameRole!==other.frameRole||op.frameColor!==other.frameColor||Math.abs(op.frameWidthM-other.frameWidthM)>EPS||Math.abs(op.v1-other.v1)>EPS||Math.abs(op.shared.netWidthM-other.shared.netWidthM)>EPS)throw Error('SHARED_DOOR_PAIR_MISMATCH');
  // Existing single-wall openings do not silently become shared slices.
  const plan=planRoundAperture(records,r.id,{side:op.shared.seam,id,widthM:op.shared.netWidthM,heightM:op.v1,frameStyle:op.frameStyle,frameWidthM:op.frameWidthM,frameRole:op.frameRole,frameColor:op.frameColor});
  for(const q of plan.results){
   const e=entries.find(x=>x.r.id===q.id);if(!e)throw Error('SHARED_DOOR_WRONG_PEER');
   const a=e.op,b=q.opening;
   if(a.shared.seam!==b.shared.seam||a.shared.peerId!==b.shared.peerId||['u0','u1','v0','v1'].some(k=>Math.abs(a[k]-b[k])>EPS)||['nx','nz','netWidthM'].some(k=>Math.abs(a.shared[k]-b.shared[k])>EPS))throw Error('SHARED_DOOR_STALE_GEOMETRY');
  }
  plans.push(plan);
 }
 return plans;
}
export function previewRoundAperture(board,hostId,options,opts={}){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead)throw Error('SHARED_DOOR_STALE_REQUEST');
 const rec=board.get(hostId);if(opts.expectedVersion!==rec.version)throw Error('SHARED_DOOR_STALE_HOST');
 const plan=planRoundAperture(board.list(),hostId,options);
 if(plan.results.some(x=>hasSharedDoor(board.get(x.id).part)))throw Error('SHARED_DOOR_ONE_PER_HOST');
 const edits=plan.results.map(q=>{const r=board.get(q.id),p=r.part,existing=p.meta.openings??[],normalized=validateOpeningsForPart(p,[...existing,q.opening]);return {id:r.id,expectedVersion:q.version,part:{...p,meta:{...p.meta,openings:[...existing,normalized.at(-1)]}}}});
 return {plan,draft:board.previewOpeningBatch(edits,opts)};
}
export function previewRemoveRoundAperture(board,hostId,openingId,opts={}){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead||opts.expectedVersion!==board.get(hostId).version)throw Error('SHARED_DOOR_STALE_REQUEST');
 const r=board.get(hostId),op=r.part.meta?.openings?.find(o=>o.id===openingId&&o.shared);
 if(!op)throw Error('SHARED_DOOR_NOT_FOUND');
 const plans=validateSharedOpeningGroups(board.list()),plan=plans.find(p=>p.id===op.shared.id);if(!plan)throw Error('SHARED_DOOR_ORPHAN');
 const edits=plan.results.map(q=>{const r=board.get(q.id),p=r.part,meta={...p.meta},remaining=meta.openings.filter(o=>o.shared?.id!==op.shared.id);if(remaining.length)meta.openings=remaining;else delete meta.openings;return {id:r.id,expectedVersion:r.version,part:{...p,meta}}});
 return board.previewOpeningBatch(edits,opts);
}
