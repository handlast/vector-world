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
