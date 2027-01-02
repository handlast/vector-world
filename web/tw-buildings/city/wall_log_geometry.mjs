// Derived wall-stacked raw wood. Same nine-sided seeded profile family as
// the existing whole raw log, but true axial and vertical clipping of each
// original frustum: openings never shrink/re-seed a new unrelated log.
import {clipConvexFaces} from './convex_plane_clip.mjs';
import {rawLogProfile} from './raw_log.mjs';import {resolvePartLocalFrame} from './material_local.mjs';
const N=9,TAU=2*Math.PI,E=1e-8;
const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],norm=v=>{const n=Math.hypot(...v);return n>E?v.map(x=>x/n):null;},lerp=(a,b,t)=>a.map((x,i)=>x+(b[i]-x)*t),same=(a,b)=>Math.hypot(...sub(a,b))<1e-7;
function valid(s){if(!s||![s.seed,s.length,s.center,s.rv,s.rz,s.depth].every(Number.isFinite)||s.length<=.02||s.length>500||s.rv<=.008||s.rz<=.008||s.depth<=.02||s.rz>s.depth*.5+E)throw Error('INVALID_STACK_LOG_PROFILE');return rawLogProfile(s.seed,{wall:true});}
export function wallLogRing(s,u){const p=valid(s);if(!Number.isFinite(u)||u< -E||u>s.length+E)throw Error('INVALID_STACK_LOG_AXIAL');return Array.from({length:N},(_,j)=>{const a=p.phase+j*TAU/N,f=p.factors[j]*(1+(p.taper-1)*u/s.length);return [u,s.center+s.rv*Math.cos(a)*f,s.depth*.5+s.rz*Math.sin(a)*f];});}
// Exact vertical interval at the wall's centre-depth plane. The chinking
// material joins these real section boundaries, not nominal cylinder radii.
export function wallLogCenterSpan(s,u){const ring=wallLogRing(s,u),zc=s.depth*.5,ys=[];for(let j=0;j<N;j++){const a=ring[j],b=ring[(j+1)%N],dz=b[2]-a[2];if(Math.abs(a[2]-zc)<E)ys.push(a[1]);if(Math.abs(dz)>E){const t=(zc-a[2])/dz;if(t>=-E&&t<=1+E)ys.push(a[1]+t*(b[1]-a[1]));}}if(ys.length<2)throw Error('INVALID_STACK_LOG_SECTION');return [Math.min(...ys),Math.max(...ys)];}
function clean(poly){let q=poly.filter((p,i)=>!i||!same(p,poly[i-1]));if(q.length>1&&same(q[0],q.at(-1)))q.pop();let change=true;while(change&&q.length>=3){change=false;for(let i=0;i<q.length;i++){const a=q[(i+q.length-1)%q.length],b=q[i],c=q[(i+1)%q.length];if(Math.hypot(...cross(sub(b,a),sub(c,b)))<1e-9){q.splice(i,1);change=true;break;}}}return q;}
function clipFaces(faces,y,above){const output=[],cuts=[];const inside=p=>above?p[1]>=y-E:p[1]<=y+E;for(const f of faces){const poly=[];for(let i=0;i<f.points.length;i++){const a=f.points[i],b=f.points[(i+1)%f.points.length],ai=inside(a),bi=inside(b);if(ai)poly.push(a);if(ai!==bi){const q=lerp(a,b,(y-a[1])/(b[1]-a[1]));q[1]=y;poly.push(q);if(!cuts.some(p=>same(p,q)))cuts.push(q);}}const q=clean(poly);if(q.length>=3)output.push({...f,points:q});}
 if(output.length&&cuts.length>=3){const c=cuts.reduce((a,p)=>a.map((x,i)=>x+p[i]/cuts.length),[0,0,0]);let q=clean(cuts.sort((a,b)=>Math.atan2(a[2]-c[2],a[0]-c[0])-Math.atan2(b[2]-c[2],b[0]-c[0])));if(!above)q.reverse();if(q.length>=3)output.push({kind:'slice',points:q});}
 return output;
}
export function wallLogFaces(s,cut){valid(s);if(!cut||![cut.u0,cut.u1,cut.v0,cut.v1].every(Number.isFinite)||cut.u1-cut.u0<1e-5||cut.v1-cut.v0<1e-5||cut.u0< -E||cut.u1>s.length+E)throw Error('INVALID_STACK_LOG_CUT');const a=wallLogRing(s,Math.max(0,cut.u0)),b=wallLogRing(s,Math.min(s.length,cut.u1));let faces=[{kind:'end',points:[...a].reverse()},{kind:'end',points:b}];for(let i=0;i<N;i++){const j=(i+1)%N;faces.push({kind:'bark',side:i,points:[a[i],a[j],b[j],b[i]]});}
 const all=[...a,...b],lo=Math.min(...all.map(p=>p[1])),hi=Math.max(...all.map(p=>p[1]));if(cut.v1<=lo+E||cut.v0>=hi-E)return [];
 if(cut.v0>lo+E)faces=clipFaces(faces,cut.v0,true);if(cut.v1<hi-E)faces=clipFaces(faces,cut.v1,false);
 // A real butt joint is split into two solids. Relieve the exposed front
 // and back lips by 6–10mm only; the centre-depth core stays in full contact.
 // This does NOT shrink the whole log or touch the existing packing ribbon.
 if(cut.seamStart||cut.seamEnd){
  const relief=Math.min(.010,s.depth*.032),axial=Math.min(.025,(cut.u1-cut.u0)*.20);
  if(axial>.002)for(const [enabled,u,dir] of [[cut.seamStart,cut.u0,-1],[cut.seamEnd,cut.u1,1]])if(enabled){
   const ring=wallLogRing(s,u);
   for(const side of [-1,1]){
    const ext=Math.max(...ring.map(p=>side*p[2])),slope=relief/axial;
    const len=Math.hypot(slope,1),n=[dir*slope/len,0,side/len],d=(ext-relief+dir*slope*u)/len;
    // Never risk trimming the original centre ribbon, even on a small log.
    if(side*(s.depth*.5)+s.depth*.08>=ext-relief)continue;
    faces=clipConvexFaces(faces,{n,d});
   }
  }
 }
 return faces.length>=4?faces:[];
}
// Derive the normal field before clipping. A fragment on either side of a
// door inherits the same nine-sided tapered tube, including at its UV seam.
function originalSideNormals(s){
 const start=wallLogRing(s,0),end=wallLogRing(s,s.length);
 const planes=start.map((p,i)=>{
  const j=(i+1)%N;
  return norm(cross(sub(start[j],p),sub(end[j],p)));
 });
 const rounded=planes.map((n,i)=>norm(lerp(planes[(i+N-1)%N],n,.5)));
 return {start,end,rounded};
}
function sideNormal(p,side,s,profile,flat){
 const next=(side+1)%N,t=p[0]/s.length;
 const a=lerp(profile.start[side],profile.end[side],t);
 const b=lerp(profile.start[next],profile.end[next],t);
 const edge=sub(b,a);
 const along=Math.max(0,Math.min(1,dot(sub(p,a),edge)/dot(edge,edge)));
 const smooth=norm(lerp(profile.rounded[side],profile.rounded[next],along));
 return norm(lerp(flat,smooth,.84));
}
export function bakeWallLogSegment(part,{smoothSides=true}={}){
 if(part.role!=='wood'||!part.meta?.wallLog||!part.meta?.uvFrameSource)throw Error('INVALID_STACK_LOG_SOURCE');
 const {profile:s,cut}=part.meta.wallLog,f=resolvePartLocalFrame(part),faces=wallLogFaces(s,cut);
 if(!faces.length)throw Error('EMPTY_STACK_LOG_SEGMENT');
 const shape=smoothSides?originalSideNormals(s):null;
 const vertices=[],indices=[];
 const transform=(p,dir=false)=>f.Lx.map((v,i)=>(dir?0:f.originW[i])+v*p[0]+f.Ly[i]*p[1]+f.Lz[i]*p[2]);
 for(const face of faces){
  const q=face.points,n=norm(cross(sub(q[1],q[0]),sub(q[2],q[0])));
  if(!n)continue;
  const normal=norm(transform(n,true)),base=vertices.length;
  const theta0=Math.atan2(q[0][2]-s.depth*.5,q[0][1]-s.center);
  for(const p of q){
   let angle=Math.atan2(p[2]-s.depth*.5,p[1]-s.center);
   while(angle-theta0>Math.PI)angle-=TAU;
   while(angle-theta0< -Math.PI)angle+=TAU;
   const uv=face.kind==='end'?[p[1]-s.center+.11,-(p[2]-s.depth*.5)]:face.kind==='slice'?[p[0],p[2]]:[p[0],angle*Math.sqrt(s.rv*s.rz)];
   const nor=shape&&face.kind==='bark'?norm(transform(sideNormal(p,face.side,s,shape,n),true)):normal;
   const pos=transform(p).map(Math.fround);
   if(![...pos,...nor,...uv].every(Number.isFinite)||pos.some(x=>Math.abs(x)>10000))throw Error('INVALID_STACK_LOG_VERTEX');
   vertices.push({pos,nor,uv,cap:face.kind==='end',slice:face.kind==='slice'});
  }
  for(let i=1;i<q.length-1;i++){
   const a=vertices[base].pos,b=vertices[base+i].pos,c=vertices[base+i+1].pos;
   if(dot(cross(sub(b,a),sub(c,a)),normal)<=1e-9)throw Error('INVALID_STACK_LOG_TRIANGLE');
   indices.push(base,base+i,base+i+1);
  }
 }
 if(indices.length<12)throw Error('EMPTY_STACK_LOG_MESH');
 return {vertices,indices};
}
