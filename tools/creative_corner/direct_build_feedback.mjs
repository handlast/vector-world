// Render-only ordered reveal of REAL new child meshes, using one committed
// ledger receipt. The authoritative indexed geometry is never modified.
// This visual is permitted only outside first-person and away from the player.
import * as T from 'three';
const E=1e-8,DURATION=340;
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const finitePoint=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
function endpoints(p){
 const xs=p.poly.map(q=>q[0]),lo=Math.min(...xs),hi=Math.max(...xs),c=Math.cos(p.yaw),s=Math.sin(p.yaw);
 return [lo,hi].map(x=>[p.origin[0]+c*x,p.origin[1]-s*x]);
}
function chain(records,start){
 const remaining=[...records],out=[];let prev=finitePoint(start)?start:endpoints(remaining[0].part)[0];
 while(remaining.length){let best=null;
  remaining.forEach((r,i)=>endpoints(r.part).forEach((p,end)=>{
   const d=dist(p,prev);if(!best||d<best.d-E)best={i,end,d};
  }));
  const r=remaining.splice(best.i,1)[0],ends=endpoints(r.part);
  out.push({id:r.id,part:r.part,from:ends[best.end],to:ends[1-best.end]});prev=ends[1-best.end];
 }
 return out;
}
function asOwnedTriangles(baked){
 const g=baked.geometry,index=g.index,position=g.attributes.position;
 if(!index||!position||index.count%3||g.drawRange.start!==0||g.drawRange.count!==index.count)throw Error('BUILD_REVEAL_BAD_GEOMETRY');
 const children=new Map();
 for(let face=0;face<index.count/3;face++){
  const c=baked.childAt({faceIndex:face});if(!c?.childId||!c.sourceId||baked.memberAt({faceIndex:face})!==c.sourceId)throw Error('BUILD_REVEAL_BAD_OWNER');
  let r=children.get(c.childId);if(!r){r={sourceId:c.sourceId,childId:c.childId,indices:[],lo:[Infinity,Infinity,Infinity],hi:[-Infinity,-Infinity,-Infinity]};children.set(c.childId,r);}
  if(r.sourceId!==c.sourceId)throw Error('BUILD_REVEAL_BAD_OWNER');
  for(let j=0;j<3;j++){const i=index.getX(face*3+j);if(!Number.isInteger(i)||i<0||i>=position.count)throw Error('BUILD_REVEAL_BAD_INDEX');r.indices.push(i);
   const point=[position.getX(i),position.getY(i),position.getZ(i)];if(!point.every(Number.isFinite))throw Error('BUILD_REVEAL_BAD_POSITION');
   point.forEach((v,k)=>{r.lo[k]=Math.min(r.lo[k],v);r.hi[k]=Math.max(r.hi[k],v);});
  }
 }
 return children;
}
export function buildRevealPlan({board,baked,prior,records,revisionBefore,start,mode,player}){
 if(!['room','wall','path','twig'].includes(mode))return {ok:false,reason:'UNSUPPORTED_MODE'};
 if(!Array.isArray(records)||!records.length||records.length>256||!Number.isSafeInteger(revisionBefore)||board.revision!==revisionBefore+1)throw Error('BUILD_REVEAL_STALE_RECEIPT');
 const ids=new Set(records.map(r=>r.id)),oldIds=new Set(prior.children.map(c=>c.sourceId));
 if(ids.size!==records.length||records.some(r=>!r?.part||r.part.id!==r.id||!board.has(r.id)||board.get(r.id)!==r||r.version!==board.revision||oldIds.has(r.id)))throw Error('BUILD_REVEAL_STALE_RECEIPT');
 if(mode==='room'&&records.length!==4)throw Error('BUILD_REVEAL_WRONG_ROOM_RECEIPT');
 if(player?.active)return {ok:false,reason:'FIRST_PERSON_EXACT'};
 if(!player||![player.x,player.z].every(Number.isFinite))return {ok:false,reason:'PLAYER_UNVERIFIED'};
 // Glass panes have a separate sorted draw consumer; avoid revealing one
 // material pass out of sync. The full exact final display remains visible.
 if(baked.hasGlass)return {ok:false,reason:'GLASS_EXACT'};
 const all=asOwnedTriangles(baked),newChildren=[...all.values()].filter(c=>ids.has(c.sourceId));if(!newChildren.length||newChildren.length>1024||[...ids].some(id=>!newChildren.some(c=>c.sourceId===id)))throw Error('BUILD_REVEAL_MISSING_CHILD');
 const near=c=>Math.hypot(Math.max(c.lo[0]-player.x,0,player.x-c.hi[0]),Math.max(c.lo[2]-player.z,0,player.z-c.hi[2]))<=.62;
 if(newChildren.some(near))return {ok:false,reason:'PLAYER_NEAR_EXACT'};
 const old=[...all.values()].filter(c=>!ids.has(c.sourceId)),order=chain(records,start),sorted=[];
 for(const q of order){
  const dx=q.to[0]-q.from[0],dz=q.to[1]-q.from[1],len=Math.max(E,Math.hypot(dx,dz));
  const score=c=>((c.lo[0]+c.hi[0])*.5-q.from[0])*dx/len+((c.lo[2]+c.hi[2])*.5-q.from[1])*dz/len;
  const children=newChildren.filter(c=>c.sourceId===q.id).sort((a,b)=>score(a)-score(b)||a.lo[1]-b.lo[1]||a.childId.localeCompare(b.childId));
  sorted.push(...children);
 }
 const g=baked.geometry,indices=new g.index.array.constructor(g.index.count),cuts=[0];let i=0;
 for(const c of old){indices.set(c.indices,i);i+=c.indices.length;}
 const oldIndexCount=i;cuts[0]=i;
 for(const c of sorted){indices.set(c.indices,i);i+=c.indices.length;cuts.push(i);}
 if(i!==indices.length||cuts.length!==sorted.length+1)throw Error('BUILD_REVEAL_BAD_INDEX_COUNT');
 return {ok:true,ids:[...ids],oldChildren:old.length,childIds:sorted.map(c=>c.childId),parentOrder:order.map(q=>q.id),indices,cuts,oldIndexCount,totalTriangles:i/3,duration:DURATION};
}
export function revealCount(plan,progress){
 if(!plan?.ok||!Number.isFinite(progress)||progress<0||progress>1)throw Error('BUILD_REVEAL_PROGRESS');
 // At the initial frame only old geometry is shown; complete child solids
 // appear successively, never squashed, distorted, or partly triangulated.
 const shown=Math.min(plan.childIds.length,Math.floor(progress*plan.childIds.length));
 return {shown,indexCount:plan.cuts[shown]};
}
export function makeRevealGeometry(source,plan){
 const g=new T.BufferGeometry();
 // Share read-only attributes; only the temporary ordered index is allocated.
 for(const [k,v] of Object.entries(source.attributes))g.setAttribute(k,v);
 g.setIndex(new T.BufferAttribute(plan.indices,1));
 g.boundingBox=source.boundingBox?.clone()??null;g.boundingSphere=source.boundingSphere?.clone()??null;
 if(!g.boundingBox)g.computeBoundingBox();if(!g.boundingSphere)g.computeBoundingSphere();
 g.setDrawRange(0,plan.oldIndexCount);
 return g;
}
export function disposeRevealGeometry(g){
 // Three removes WebGL buffers belonging to attributes at disposal. Detach
 // shared source attribute references before disposing only our own index.
 for(const k of Object.keys(g.attributes))g.deleteAttribute(k);
 g.dispose();
}
export function revealProgress({start,now,frames,duration=DURATION}){
 if(![start,now,duration].every(Number.isFinite)||!Number.isInteger(frames)||frames<0||duration<=0||now<start)throw Error('BUILD_REVEAL_CLOCK');
 const actual=Math.min(1,(now-start)/duration);
 // A very slow software renderer still gets one actual middle frame, but
 // any new input cancels instantly. Normal 30/60/120 Hz uses real elapsed time.
 return actual>=1&&frames===0?.5:actual;
}
