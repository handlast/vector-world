// Real bounded ashlar masonry; independently chipped stone facings plus a
// continuous recessed mortar core. No decorative rail or second source ledger.
// Opening subtraction is performed before each actual convex child is made.
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {wallLocalBasis,validateOpeningsForPart,subtractOpeningsFromRect,buildOpeningTrimChildren} from './wall_openings.mjs';
const E=1e-6,clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const shade=(c,t,w=0)=>[16,8,0].reduce((n,s,i)=>n|(Math.round(clamp(((c>>s)&255)*t+w*[1,.35,-.5][i],0,255))<<s),0);
function breaks(length,n,rand,key,variation){
 const w=length/n;return [0,...Array.from({length:n-1},(_,i)=>(i+1)*w+(rand(key+'/'+i)-.5)*w*variation),length];
}
// Real convex, bounded Voronoi cells with deterministic irregular stone sites.
// Every stone is inside its own half-planes, shrunk only along shared internal
// bisectors. The mortar is the original thick physical core, not a face decal.
const FIELD_E=1e-8;
function clipped(poly,nx,ny,d){
 const out=[];for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],fa=nx*a[0]+ny*a[1]-d,fb=nx*b[0]+ny*b[1]-d,ai=fa<=FIELD_E,bi=fb<=FIELD_E;
  if(ai)out.push(a);if(ai!==bi){const t=clamp(fa/(fa-fb),0,1);out.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);}}
 return cleanConvex(out);
}
function cleanConvex(poly){
 const a=poly.filter((v,i)=>!i||Math.hypot(v[0]-poly[i-1][0],v[1]-poly[i-1][1])>2e-7);if(a.length>1&&Math.hypot(a[0][0]-a.at(-1)[0],a[0][1]-a.at(-1)[1])<2e-7)a.pop();
 let again=true;while(again&&a.length>3){again=false;for(let i=0;i<a.length;i++){const p=a[(i+a.length-1)%a.length],q=a[i],r=a[(i+1)%a.length],ux=q[0]-p[0],uy=q[1]-p[1],vx=r[0]-q[0],vy=r[1]-q[1];if(Math.abs(ux*vy-uy*vx)<1e-9&&ux*vx+uy*vy>=0){a.splice(i,1);again=true;break;}}}return a;
}
function stableFieldPolygon(poly){const a=[...poly];let again=true;while(again&&a.length>3){again=false;for(let i=0;i<a.length;i++){const p=a[(i+a.length-1)%a.length],q=a[i],r=a[(i+1)%a.length],ux=q[0]-p[0],uy=q[1]-p[1],vx=r[0]-q[0],vy=r[1]-q[1],span=Math.hypot(r[0]-p[0],r[1]-p[1]);if(Math.min(Math.hypot(ux,uy),Math.hypot(vx,vy))<.025||Math.abs(ux*vy-uy*vx)/Math.max(span,1e-8)<.006){a.splice(i,1);again=true;break;}}}return a;}
const area=p=>Math.abs(p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-a[1]*b[0]},0))*.5;
function bounds(p){return {u0:Math.min(...p.map(x=>x[0])),u1:Math.max(...p.map(x=>x[0])),v0:Math.min(...p.map(x=>x[1])),v1:Math.max(...p.map(x=>x[1]))};}
function clipBox(poly,f){for(const [x,y,d] of [[-1,0,-f.u0],[1,0,f.u1],[0,-1,-f.v0],[0,1,f.v1]]){poly=clipped(poly,x,y,d);if(poly.length<3)return [];}return poly;}
function fieldCells(w,h,scale,rand,maxSites){
 const rows=Math.max(1,Math.round(h/(.39*scale)));if(rows>maxSites)return null;
 const seeds=[];for(let r=0;r<rows;r++){const n=Math.max(1,Math.round(w/(.53*scale*(.80+.4*rand('field/row/'+r)))));if(seeds.length+n>maxSites)return null;
  for(let c=0;c<n;c++){const key='field/'+r+'/'+c;seeds.push({key,x:(c+.5+(rand(key+'/x')-.5)*.82)*w/n,y:(r+.5+(rand(key+'/y')-.5)*.82)*h/rows});}}
 const gap=Math.min(.0065,Math.min(w,h)*.035),boundary=[[0,0],[w,0],[w,h],[0,h]];
 return seeds.map((s,i)=>{let poly=boundary;for(let j=0;j<seeds.length&&poly.length>=3;j++){if(i===j)continue;const q=seeds[j],dx=q.x-s.x,dy=q.y-s.y,L=Math.hypot(dx,dy),nx=dx/L,ny=dy/L,d=nx*(s.x+q.x)*.5+ny*(s.y+q.y)*.5-gap;poly=clipped(poly,nx,ny,d);}return {key:s.key,poly};}).filter(q=>q.poly.length>=3&&area(q.poly)>1e-5);
}
// Keep two real facings and original thickness; clips can only reduce volume.
function fieldFacings(source,b,ops,core,coreFragments,rect,child,rand,maxChildren){
 const {width:w,height:h,depth:d}=b,avail=w*h-ops.reduce((n,o)=>n+(o.u1-o.u0)*(o.v1-o.v0),0);
 for(const scale of [1,1.25,1.6,2,2.5,3.3,4.5]){
  const out=coreFragments.map((f,i)=>child('mortar/'+i,f,'concrete',0x918b7c,core,rect(f),{stoneMortar:true}));
  const cells=fieldCells(w,h,scale,rand,Math.floor((maxChildren-out.length)/2));if(!cells)continue;let coverage=0,exceeded=false;
  for(const q of cells){const box=bounds(q.poly),fragments=subtractOpeningsFromRect({...box,tag:q.key},ops);
   for(let j=0;j<fragments.length;j++){const f=fragments[j],poly=stableFieldPolygon(clipBox(q.poly,f));if(poly.length<3)continue;const a=area(poly),box2=bounds(poly),fw=box2.u1-box2.u0,fh=box2.v1-box2.v0;
    // Avoid visible hairline/near-zero wedge faces near cutouts. The continuous
    // thick core remains physically present there. Coverage minimum prevents
    // accepting an overwhelmingly bare mortar wall.
    if(Math.min(fw,fh)<.016||a<.00018||a/(fw*fh)<.095||Math.max(fw/fh,fh/fw)>7)continue;
    if(out.length+2>maxChildren){exceeded=true;break;}coverage+=a;
    const k=q.key+'/f'+j,pigment=shade(source.color,.83+.32*rand(k+'/tone'),(rand(k+'/warm')-.5)*28);
    for(const sign of [-1,1]){const side=sign<0?'back':'front',recess=Math.min(d*.08,.014)*rand(k+'/'+side),z=sign<0?[source.z[0]+recess,core[0]]:[core[1],source.z[1]-recess],e=sign<0?z[0]:z[1],angle=rand(k+'/'+side+'/facet')*Math.PI*2,lateral=.33+.24*rand(k+'/facetgrade'),a0=Math.cos(angle)*lateral,a1=Math.sin(angle)*lateral,nv=[b.u[0]*a0+b.v[0]*a1,b.u[1]*a0+b.v[1]*a1,sign*Math.sqrt(1-lateral*lateral)],pp=poly.map(x=>b.toLocalXY(...x)),cap=Math.max(...pp.map(p=>nv[0]*p[0]+nv[1]*p[1]))+nv[2]*e,cutDepth=Math.min((z[1]-z[0])*.32,.017+.018*rand(k+'/facetdepth'));
     // Keep the cut plane away from existing vertices; near-zero triangles
     // can become nonconvex after Float32 quantization, so prefer a safe
     // deterministic depth or the already real, irregular convex prism.
     const depth=[1,.78,.57,.36].map(f=>cutDepth*f).find(t=>t>.003&&pp.every(p=>Math.abs(nv[0]*p[0]+nv[1]*p[1]+nv[2]*e-(cap-t))>.007)&&pp.some(p=>nv[0]*p[0]+nv[1]*p[1]+nv[2]*e<cap-t-.002));
     out.push(child(k+'/'+side,box2,'stone',pigment,z,poly,{stoneBlock:true,stoneField:true,stoneCoarse:scale,...(depth?{stoneFacet:{n:nv,d:cap-depth}}:{})}));}
   }if(exceeded)break;
  }
  if(exceeded||coverage<avail*.82)continue;
  try{for(const op of ops)out.push(...buildOpeningTrimChildren(source,op,b,maxChildren-out.length));}catch(e){if(e.message==='CREATIVE_PARENT_CHILD_BUDGET')continue;throw e;}
  if(out.length<=maxChildren&&out.some(x=>x.stoneBlock))return out;
 }throw Error('CREATIVE_PARENT_CHILD_BUDGET');
}
export function deriveStoneWall(source,{maxChildren=256}={}){
 if(source.role!=='stone'||source.meta?.construction!=='stoneWall')throw Error('STONE_WALL_ROLE_REQUIRED');
 if(!Number.isInteger(maxChildren)||maxChildren<1||maxChildren>256)throw Error('STONE_INVALID_BUDGET');
 const b=wallLocalBasis(source),{width:w,height:h,depth:d}=b,ops=validateOpeningsForPart(source,source.meta.openings??[]);
 if(w<.08||h<.08||d<.04)throw Error('STONE_WALL_TOO_SMALL');
 const random=k=>stableSubpartSeed(source.id,'stone-wall/'+k,'stone');
 const mid=(source.z[0]+source.z[1])/2,core=[mid-d*.22,mid+d*.22];
 const whole={u0:0,u1:w,v0:0,v1:h,tag:'mortar'};
 const coreFragments=subtractOpeningsFromRect(whole,ops);
 const rect=f=>[[f.u0,f.v0],[f.u1,f.v0],[f.u1,f.v1],[f.u0,f.v1]];
 function child(tag,f,role,color,z,polygon,extra={}){
  const id=source.id+'/derived/stone/'+tag,poly=polygon.map(x=>b.toLocalXY(...x)),uvPoly=rect(f).map(x=>b.toLocalXY(...x));
  const part={id,role,color,poly,z:[...z],origin:[...source.origin],yaw:source.yaw,lod:source.lod,seedVal:source.seedVal,
   meta:{widthM:f.u1-f.u0,height:f.v1-f.v0,baseY:poly[0][1],depthM:z[1]-z[0],yawRad:source.yaw,origin:[...source.origin],construction:'solid',surfaceFinish:role==='stone'?(source.meta.surfaceFinish??defaultSurfaceFinish(role)):defaultSurfaceFinish(role),uvAnchorMode:source.meta.uvAnchorMode??'local',isSubpart:true,sourceId:source.id,materialChildId:id,uvFrameSource:{poly:uvPoly,z:[...z],origin:source.origin,yaw:source.yaw,meta:{widthM:f.u1-f.u0}}}};
  return {sourceId:source.id,childId:id,part,...extra};
 }
 if(source.meta.surfaceFinish==='fieldstone')return fieldFacings(source,b,ops,core,coreFragments,rect,child,random,maxChildren);
 // The central core fills every non-opening point, and only it fills the
 // actual seams. The two independent facings touch its planes, never overlap.
 for(const scale of [1,1.25,1.6,2,2.5,3.3,4.5]){
  const out=coreFragments.map((f,i)=>child('mortar/'+i,f,'concrete',0x918b7c,core,rect(f),{stoneMortar:true}));
  const rows=Math.max(1,Math.round(h/(.32*scale))), ys=breaks(h,rows,random,'course',.66);
  let exceeded=false;
  for(let r=0;r<rows&&!exceeded;r++){
   const offset=random('row/'+r),target=.51*scale*(.81+.38*offset),n=Math.max(1,Math.round(w/target));
   // Each row has a new shared partition. Larger and smaller stones alternate
   // naturally; no periodic tile-grid coordinate or random seam on a slab.
   const xs=breaks(w,n,random,'r'+r+'/cuts',.78);
   for(let c=0;c<n&&!exceeded;c++){
    const fragments=subtractOpeningsFromRect({u0:xs[c],u1:xs[c+1],v0:ys[r],v1:ys[r+1],tag:'s'},ops);
    for(let j=0;j<fragments.length;j++){
     const f=fragments[j],fw=f.u1-f.u0,fh=f.v1-f.v0;
     if(Math.min(fw,fh)<.016)continue; // tiny residual is still real core
     if(out.length+2>maxChildren){exceeded=true;break;}
     const k='r'+r+'/c'+c+'/f'+j, gap=Math.min(.009,fw*.08,fh*.08);
     const xa=f.u0+(f.u0<E?0:gap),xb=f.u1-(f.u1>w-E?0:gap),ya=f.v0+(f.v0<E?0:gap),yb=f.v1-(f.v1>h-E?0:gap);
     const q=Math.min(xb-xa,yb-ya),corner=(i)=>Math.min(q*.23,(.010+.027*random(k+'/corner'+i))*scale);
     const a=corner(0),bb=corner(1),cc=corner(2),dd=corner(3);
     const poly=[[xa+a,ya],[xb-bb,ya],[xb,ya+bb],[xb,yb-cc],[xb-cc,yb],[xa+dd,yb],[xa,yb-dd],[xa,ya+a]];
     const pigment=shade(source.color,.83+.32*random(k+'/tone'),(random(k+'/warm')-.5)*28);
     for(const sign of [-1,1]){
      const side=sign<0?'back':'front',recess=Math.min(d*.07,.012)*random(k+'/'+side);
      const z=sign<0?[source.z[0]+recess,core[0]]:[core[1],source.z[1]-recess];
      // Exact convex face clipping: a broad diagonal facet on a subset.
      // Its slope meets the front face only, never reaches the mortar core.
      const e=sign<0?z[0]:z[1],angle=random(k+'/'+side+'/facet')*Math.PI*2,lateral=.33+.24*random(k+'/facetgrade'),a0=Math.cos(angle)*lateral,a1=Math.sin(angle)*lateral,nv=[b.u[0]*a0+b.v[0]*a1,b.u[1]*a0+b.v[1]*a1,sign*Math.sqrt(1-lateral*lateral)];
      const pp=poly.map(x=>b.toLocalXY(...x)),cap=Math.max(...pp.map(p=>nv[0]*p[0]+nv[1]*p[1]))+nv[2]*e;
      const cutDepth=Math.min((z[1]-z[0])*.32,.017+.018*random(k+'/facetdepth'));
      out.push(child(k+'/'+side,f,'stone',pigment,z,poly,{stoneBlock:true,stoneCourse:r,stoneCell:c,stoneCoarse:scale,stoneFacet:{n:nv,d:cap-cutDepth}}));
     }
    }
   }
  }
  if(exceeded)continue;
  try{for(const op of ops)out.push(...buildOpeningTrimChildren(source,op,b,maxChildren-out.length));}catch(e){if(e.message==='CREATIVE_PARENT_CHILD_BUDGET')continue;throw e;}
  if(out.length<=maxChildren&&out.some(x=>x.stoneBlock))return out;
 }
 throw Error('CREATIVE_PARENT_CHILD_BUDGET');
}
