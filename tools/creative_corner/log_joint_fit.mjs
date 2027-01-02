// Bounded fitted-log experiment. Normalize vertically in the real seeded
// section; the ordinary row cuts become small authentic flattened contact
// planes. For each centre-depth ribbon, derive the exact piecewise-affine
// upper/lower envelopes of the actual tapered convex profiles. Packing is
// between these envelopes, never pushed into either log.
import {wallLogRing,wallLogCenterSpan} from '../../web/tw-buildings/city/wall_log_geometry.mjs';
const E=1e-9;
const lerp=(a,b,t)=>a+(b-a)*t;
export function fitLogProfiles(profiles,pitch){
 if(!Array.isArray(profiles)||!profiles.length||profiles.length>40||!Number.isFinite(pitch)||pitch<.12||pitch>.40)throw Error('LOG_FIT_DIMENSIONS_WAIT');
 return profiles.map(s=>{
  const a=wallLogCenterSpan(s,0),b=wallLogCenterSpan(s,s.length),lo=Math.min(a[0],b[0]),hi=Math.max(a[1],b[1]);
  const scale=(pitch-.008)/(hi-lo),center=s.center-scale*((lo+hi)*.5-s.center),out={...s,center,rv:s.rv*scale};
  if(!Number.isFinite(scale)||scale<.89||scale>1.32||Math.abs(center-s.center)>pitch*.065)throw Error('LOG_FIT_SECTION_WAIT');
  const ring=[...wallLogRing(out,0),...wallLogRing(out,out.length)],ylo=Math.min(...ring.map(p=>p[1])),yhi=Math.max(...ring.map(p=>p[1]));
  const shave=Math.max(0,s.center-pitch*.5-ylo,yhi-(s.center+pitch*.5));
  if(shave>pitch*.045)throw Error('LOG_FIT_SHAVE_WAIT');
  return out;
 });
}
function model(s,z0,z1,bound,top){
 const a=wallLogRing(s,0),b=wallLogRing(s,s.length),lines=[],events=[0,1];
 const event=(t)=>{if(Number.isFinite(t)&&t>E&&t<1-E)events.push(t)};
 const crossAt=(x,y,v)=>{if(Math.abs(y-x)>E)event((v-x)/(y-x));};
 for(let i=0;i<a.length;i++){
  const p=a[i],q=b[i],p2=a[(i+1)%a.length],q2=b[(i+1)%a.length];
  lines.push([p[1],q[1]]);
  for(const z of [z0,z1]){
   crossAt(p[2],q[2],z);
   const dz=p2[2]-p[2];if(Math.abs(dz)<=E)continue;
   const m=(p2[1]-p[1])/dz;
   lines.push([p[1]+(z-p[2])*m,q[1]+(z-q[2])*m]);
  }
 }
 lines.push([bound,bound]);
 for(let i=0;i<lines.length;i++)for(let j=i+1;j<lines.length;j++){const x=lines[i],y=lines[j];crossAt(x[0]-y[0],x[1]-y[1],0);}
 const ts=events.sort((a,b)=>a-b).filter((x,i,z)=>i===0||x-z[i-1]>1e-8);if(ts.at(-1)!==1)ts.push(1);
 const value=t=>{
  const ring=a.map((p,i)=>[lerp(p[1],b[i][1],t),lerp(p[2],b[i][2],t)]),ys=[];
  for(let i=0;i<ring.length;i++){
   const p=ring[i],q=ring[(i+1)%ring.length];
   if(p[1]>=z0-E&&p[1]<=z1+E)ys.push(p[0]);
   for(const z of [z0,z1])if(Math.abs(q[1]-p[1])>E){const k=(z-p[1])/(q[1]-p[1]);if(k>=-E&&k<=1+E)ys.push(lerp(p[0],q[0],Math.max(0,Math.min(1,k))));}
  }
  if(!ys.length)throw Error('LOG_FIT_RIBBON_MISSES_PROFILE');
  return top?Math.min(bound,Math.max(...ys)):Math.max(bound,Math.min(...ys));
 };
 const raw=ts.map(t=>[t,value(t)]),clean=[];
 for(const q of raw){
  while(clean.length>=2){
   const a=clean.at(-2),b=clean.at(-1),expected=lerp(a[1],q[1],(b[0]-a[0])/(q[0]-a[0]));
   if(Math.abs(expected-b[1])>2e-9)break;clean.pop();
  }
  clean.push(q);
 }
 // Every actual active affine segment must agree at its midpoint. The
 // pairwise line intersections + validity crossings are exhaustive.
 for(let i=1;i<clean.length;i++){const a=clean[i-1],b=clean[i],mid=(a[0]+b[0])*.5;if(Math.abs(value(mid)-(a[1]+b[1])*.5)>1e-7)throw Error('LOG_FIT_NONAFFINE');}
 return {points:clean,value};
}
export function fitPackingLayout(profiles,pitch,depth,H){
 if(!Number.isFinite(depth)||depth<.15||depth>.45||H>5||H<.6)throw Error('LOG_FIT_DIMENSIONS_WAIT');
 // Start with a real split-wood ribbon; shrink only until the contact
 // envelope remains separated everywhere. No artificial overlapping margin.
 for(const half of [Math.min(depth*.045,.014),Math.min(depth*.023,.007),Math.min(depth*.012,.004),Math.min(depth*.006,.002)]){
  const z0=depth*.5-half,z1=depth*.5+half,rows=[];let valid=true;
  for(let k=0;k<=profiles.length;k++){
   const lower=k===0?{points:[[0,0],[1,0]],value:()=>0}:model(profiles[k-1],z0,z1,k*pitch,true);
   const upper=k===profiles.length?{points:[[0,H],[1,H]],value:()=>H}:model(profiles[k],z0,z1,k*pitch,false);
   const events=[...lower.points.map(q=>q[0]),...upper.points.map(q=>q[0])].sort((a,b)=>a-b).filter((v,i,a)=>i===0||v-a[i-1]>1e-8);
   if(events.at(-1)!==1)events.push(1);
   const levels=events.map(t=>{const lo=lower.value(t),hi=upper.value(t);if(hi-lo<.0006)valid=false;return {t,lo,hi};});
   if(!valid)break;
   const pieces=levels.slice(1).map((q,i)=>{const a=levels[i];return {t0:a.t,t1:q.t,lo0:a.lo,lo1:q.lo,hi0:a.hi,hi1:q.hi};});
   rows.push({seam:k,pieces});
  }
  if(valid)return {half,rows};
 }
 throw Error('LOG_FIT_RIBBON_WAIT');
}
// Independent section oracle used by geometric tests: actual log profile
// intersections, clipped to that row, at the real packing ribbon.
export function logFitSectionSpan(s,u,z){
 const ring=wallLogRing(s,u),ys=[];
 for(let j=0;j<ring.length;j++){const a=ring[j],b=ring[(j+1)%ring.length],d=b[2]-a[2];if(Math.abs(a[2]-z)<E)ys.push(a[1]);if(Math.abs(d)>E){const t=(z-a[2])/d;if(t>=-E&&t<=1+E)ys.push(lerp(a[1],b[1],Math.max(0,Math.min(1,t))));}}
 return ys.length?[Math.min(...ys),Math.max(...ys)]:null;
}
