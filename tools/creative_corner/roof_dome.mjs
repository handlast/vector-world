// Circular wall-supported roof derived from real canonical wall records.
// No wall is snapped, resampled or modified. The exact mitered wall envelope
// is retained as the eave of a bounded, closed, faceted loft.
import {extractPartFootprint} from './connection_advisor.mjs';

const TAU=2*Math.PI, EPS=1e-8, JOIN=.025;
const finite=Number.isFinite, sub=(a,b)=>a.map((x,i)=>x-b[i]), add=(a,b)=>a.map((x,i)=>x+b[i]),
  mul=(a,s)=>a.map(x=>x*s), cross=(a,b)=>a[0]*b[1]-a[1]*b[0], dot=(a,b)=>a[0]*b[0]+a[1]*b[1],
  len=a=>Math.hypot(...a), dist=(a,b)=>len(sub(a,b)), near=(a,b,t=EPS)=>dist(a,b)<=t;
const unit=a=>mul(a,1/len(a));
function area(v){return v.reduce((s,p,i)=>s+cross(p,v[(i+1)%v.length]),0)/2;}
function intersection(a,d,b,e){const k=cross(d,e);if(Math.abs(k)<1e-7)return null;return add(a,mul(d,cross(sub(b,a),e)/k));}
function properCross(a,b,c,d){const u=sub(b,a),v=sub(d,c),k=cross(u,v);if(Math.abs(k)<EPS)return false;const w=sub(c,a),t=cross(w,v)/k,s=cross(w,u)/k;return t>1e-5&&t<1-1e-5&&s>1e-5&&s<1-1e-5;}
function convex(v){return area(v)>.1&&v.every((p,i)=>cross(sub(p,v.at(i-1)),sub(v[(i+1)%v.length],p))>1e-6);}
function inside(v,p,t=1e-6){return v.every((a,i)=>cross(sub(v[(i+1)%v.length],a),sub(p,a))>t);}
function inConvex(v,p){return v.every((a,i)=>cross(sub(v[(i+1)%v.length],a),sub(p,a))>=-1e-6);}
function pointNearInterior(p,a,b){const d=sub(b,a),t=dot(sub(p,a),d)/dot(d,d);return t>.035&&t<.965&&dist(p,add(a,mul(d,t)))<JOIN;}

// Fit geometric center to actual ordered centerline, then check both radial
// residual and angular coverage. A square, partial arc, or skinny cyclic
// polygon is not accepted simply because its vertices lie on a circle.
export function fitDomeCircle(v){
 if(!Array.isArray(v)||v.length<8||v.length>64||!v.every(p=>Array.isArray(p)&&p.length===2&&p.every(finite))||!convex(v))return null;
 const mean=mul(v.reduce((s,p)=>add(s,p),[0,0]),1/v.length);
 let xx=0,xz=0,zz=0,bx=0,bz=0;
 for(const p of v){const [x,z]=sub(p,mean),rr=x*x+z*z;xx+=x*x;xz+=x*z;zz+=z*z;bx+=x*rr*.5;bz+=z*rr*.5;}
 const det=xx*zz-xz*xz;if(Math.abs(det)<EPS)return null;
 const center=add(mean,[(zz*bx-xz*bz)/det,(xx*bz-xz*bx)/det]),radii=v.map(p=>dist(p,center)),r=radii.reduce((s,x)=>s+x,0)/v.length;
 if(!(r>=.45&&r<=25)||!inside(v,center))return null;
 const residual=Math.max(...radii.map(x=>Math.abs(x-r)/r));if(residual>.075)return null;
 const vectors=v.map(p=>sub(p,center));
 const steps=vectors.map((p,i)=>Math.atan2(cross(p,vectors[(i+1)%v.length]),dot(p,vectors[(i+1)%v.length])));
 if(steps.some(t=>!(t>.025&&t<=Math.PI/3))||Math.abs(steps.reduce((s,x)=>s+x,0)-TAU)>1e-5)return null;
 const turn=v.map((p,i)=>{const a=sub(p,v.at(i-1)),b=sub(v[(i+1)%v.length],p);return Math.atan2(cross(a,b),dot(a,b));});
 if(turn.some(t=>!(t>0&&t<=Math.PI/3)))return null;
 return {center,radiusM:r,residual};
}

function wallFP(rec){
 if(rec?.part?.meta?.construction==='rawLog'||rec?.part?.role==='glass')return null;
 const f=extractPartFootprint(rec);
 if(!f||f.isRoof||Math.abs(f.tiltRad)>.002||f.height<.4||f.widthM<.12||f.depthM<.025||f.widthM<=f.depthM*1.02||f.longAxisIdx!==0)return null;
 return f;
}

function analyze(edges,points,other){
 let v=points.slice(),f=edges.slice();
 if(area(v)<0){v=[v[0],...v.slice(1).reverse()];f=f.reverse();}
 if(!convex(v))return null;
 const fit=fitDomeCircle(v);if(!fit)return null;
 const tops=f.map(x=>x.topY),bases=f.map(x=>x.baseY);
 if(Math.max(...tops)-Math.min(...tops)>.012||Math.max(...bases)-Math.min(...bases)>.012)return null;
 // Any other wall crossing or touching the interior of an edge represents
 // a junction, not an independent, isolated closed round perimeter.
 const seen=new Set(f.map(x=>x.id));
 for(const w of other)if(!seen.has(w.id)&&Math.min(w.topY,...tops)-Math.max(w.baseY,...bases)>.012)for(let i=0;i<v.length;i++){
  const a=v[i],b=v[(i+1)%v.length], [c,d]=w.endpoints;
  if(near(a,c,JOIN)||near(a,d,JOIN)||properCross(a,b,c,d)||pointNearInterior(c,a,b)||pointNearInterior(d,a,b)||pointNearInterior(a,c,d))return null;
 }
 // At each vertex intersect the two actual offset centerlines using their
 // own half-thickness. Eave uses the outer miter; the underside starts at
 // the inner miter, so its annular base exactly spans the wall tops.
 const d=v.map((p,i)=>unit(sub(v[(i+1)%v.length],p)));
 function ring(sign){
  return v.map((p,i)=>{
   const prev=(i+v.length-1)%v.length;
   const n0=[d[prev][1],-d[prev][0]],n1=[d[i][1],-d[i][0]];
   return intersection(add(p,mul(n0,sign*f[prev].depthM/2)),d[prev],add(p,mul(n1,sign*f[i].depthM/2)),d[i]);
  });
 }
 const outer=ring(1),inner=ring(-1),center=fit.center;
 if(outer.some(p=>!p)||inner.some(p=>!p)||!convex(outer)||!convex(inner)||!inside(inner,center)||inner.some(p=>!inside(outer,p)))return null;
 const domeRing={outer:outer.map(p=>sub(p,center)),inner:inner.map(p=>sub(p,center))};
 const spanX=2*Math.max(...domeRing.outer.map(p=>Math.abs(p[0]))),spanZ=2*Math.max(...domeRing.outer.map(p=>Math.abs(p[1])));
 return {valid:true,footprintKind:'circle',compilerBoundary:'CLOSED_DOME_SHELL_SUPPORTED',wallIds:f.map(x=>x.id),wallVersions:Object.fromEntries(f.map(x=>[x.id,x.version])),
  center:[...center],yaw:0,spanX,spanZ,eaveY:Math.max(...tops),defaultRidgeAxis:'z',areaM2:area(outer),eavePolygon:outer,wingFootprints:null,domeRing};
}

// Unique mutual endpoint matches. A larger open arc, branches, stacked
// walls, touching ambiguous adjacent segments and intersecting loops are not
// forcibly completed. Separate legitimate rings in a scene are independent.
export function detectDomeWallLoops(records,{revision,expectedRevision,wallIds=null}={}){
 if(expectedRevision!==undefined&&revision!==expectedRevision)throw Error('ROOF_STALE_REVISION');
 if(!Array.isArray(records))throw Error('ROOF_INVALID_RECORDS');
 const all=records.map(wallFP).filter(Boolean),parts=all.filter(f=>!wallIds||wallIds.includes(f.id)).sort((a,b)=>a.id.localeCompare(b.id));
 if(parts.length<8||parts.length>256)return [];
 const ep=parts.flatMap((f,i)=>f.endpoints.map((p,k)=>({f,i,k,p})));
 const choices=ep.map(a=>ep.map((b,j)=>({b,j})).filter(({b})=>a.i!==b.i&&Math.abs(a.f.topY-b.f.topY)<.012&&near(a.p,b.p,JOIN)).map(x=>x.j));
 const pair=choices.map((c,i)=>c.length===1&&choices[c[0]].length===1&&choices[c[0]][0]===i?c[0]:-1);
 const seen=new Set(),loops=[];
 for(let start=0;start<parts.length;start++){
  if(seen.has(start))continue;
  const local=new Set(),edges=[],points=[];let a=2*start,bad=false;
  while(true){
   const i=Math.floor(a/2);
   if(local.has(i)||seen.has(i)){bad=a!==2*start;break;}
   local.add(i);edges.push(parts[i]);
   const incoming=pair[a],out=2*i+1-(a%2),next=pair[out];
   if(incoming<0||next<0){bad=true;break;}
   // Intersect actual lines to center corners, verify close to both endpoints.
   const prev=ep[incoming],now=ep[a],d0=sub(prev.f.endpoints[1],prev.f.endpoints[0]),d1=sub(now.f.endpoints[1],now.f.endpoints[0]);
   const p=intersection(prev.p,d0,now.p,d1);
   if(!p||!near(p,prev.p,JOIN)||!near(p,now.p,JOIN)){bad=true;break;}
   points.push(p);a=next;
   if(a===2*start)break;
   if(edges.length>64){bad=true;break;}
  }
  local.forEach(i=>seen.add(i));
  if(!bad&&a===2*start&&points.length===edges.length&&points.length>=8){
   const fit=analyze(edges,points,all);if(fit)loops.push(fit);
  }
 }
 return loops.sort((a,b)=>b.areaM2-a.areaM2||a.wallIds.join(',').localeCompare(b.wallIds.join(',')));
}

export function validateDomeRing(ring,spanX,spanZ,n){
 if(!ring||typeof ring!=='object'||Object.keys(ring).some(x=>!['outer','inner'].includes(x)))throw Error('INVALID_DOME_RING');
 const {outer,inner}=ring;
 for(const v of [outer,inner]){
  if(!Array.isArray(v)||v.length!==n||n<8||n>64||v.some(p=>!Array.isArray(p)||p.length!==2||!p.every(x=>finite(x)&&Math.abs(x)<=100))||!convex(v)||!inside(v,[0,0]))throw Error('INVALID_DOME_RING');
 }
 if(inner.some(p=>!inside(outer,p)))throw Error('INVALID_DOME_INNER_RING');
 const mid=outer.map((p,i)=>mul(add(p,inner[i]),.5));
 const fit=fitDomeCircle(mid);
 if(!fit||len(fit.center)>1e-5)throw Error('DOME_RING_NOT_CIRCULAR');
 // Correspondence must advance in the same direction, not twist through
 // the center or cross other segments of the rim.
 for(let i=0;i<n;i++){
  if(dot(unit(inner[i]),unit(outer[i]))<.95)throw Error('INVALID_DOME_RING_CORRESPONDENCE');
  if(!inConvex(outer,inner[i]))throw Error('INVALID_DOME_INNER_RING');
 }
 const spans=[0,1].map(i=>2*Math.max(...outer.map(p=>Math.abs(p[i]))));
 if(Math.abs(spans[0]-spanX)>1e-6||Math.abs(spans[1]-spanZ)>1e-6)throw Error('INVALID_DOME_SPAN');
 return {outer:outer.map(p=>[...p]),inner:inner.map(p=>[...p])};
}

export function domeRise(cfg){return Math.max(cfg.spanX,cfg.spanZ)*.5*Math.tan(cfg.pitchDeg*Math.PI/180);}
export function domeHeight(cfg){return domeRise(cfg)+cfg.thicknessM;}

// True closed surface: outer & inner faceted lofts, distinct single apex
// vertices, and annular base shared edge-for-edge with both lofts. Faces
// are outward-wound, nondegenerate, in the canonical roof's local XYZ.
// This is not a blocking bounding box; the interior is hollow.
export function domeShellFaces(cfg,baseY){
 const {outer,inner}=cfg.domeRing,n=outer.length,segments=8,faces=[];
 const loft=(ring,height,sign)=>{
  const rows=[];
  for(let j=0;j<segments;j++){
   const t=j/segments*Math.PI/2,k=Math.cos(t),y=baseY+height*Math.sin(t);
   rows.push(ring.map(([x,z])=>[x*k,y,z*k]));
  }
  const apex=[0,baseY+height,0];
  const tri=(a,b,c)=>faces.push(sign>0?[a,b,c]:[a,c,b]);
  for(let j=0;j<segments-1;j++)for(let i=0;i<n;i++){
   const k=(i+1)%n,a=rows[j][i],b=rows[j][k],c=rows[j+1][k],d=rows[j+1][i];
   tri(a,d,b);tri(b,d,c);
  }
  for(let i=0;i<n;i++)tri(rows.at(-1)[i],apex,rows.at(-1)[(i+1)%n]);
  return rows[0];
 };
 const or=outer.map(p=>add(p,mul(unit(p),cfg.overhangM)));
 if(!convex(or)||inner.some(p=>!inside(or,p)))throw Error('INVALID_DOME_OVERHANG');
 const A=loft(or,domeHeight(cfg),1),B=loft(inner,domeRise(cfg),-1);
 for(let i=0;i<n;i++){const k=(i+1)%n;faces.push([A[i],A[k],B[i]],[A[k],B[k],B[i]]);}
 return faces;
}
