// Upright solid-wall arched aperture, same canonical rectangular wall parent.
// One shared polygonal arc drives the actual wall complement / frame / pane.
// No analytic clipping claim: the 24 chords bound the geometric deviation.
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';
import {defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const N=24,EPS=1e-9;
export function normalizeWindowArch(part,op,b,raw){
 if(raw.shape!=='arch')throw Error('ARCH_INVALID_SHAPE');
 if(op.kind!=='window'||op.shared||raw.leaf!==undefined||raw.sash!==undefined||raw.slider!==undefined||raw.craft!==undefined)throw Error('ARCH_FIXED_WINDOW_ONLY_REMOVE_ACTIVE_OR_CRAFT_FIRST');
 if(b.tilted||(part.meta?.construction??'solid')!=='solid'||part.meta?.roof||!['wood','tile','concrete','stone'].includes(part.role)||b.depth<.07||b.depth>.55)throw Error('ARCH_SOLID_UPRIGHT_WALL_REQUIRED');
 if(op.frameRole!==undefined&&!['wood','metal'].includes(op.frameRole))throw Error('ARCH_WOOD_OR_METAL_FRAME_REQUIRED');
 const w=op.u1-op.u0,h=op.v1-op.v0,f=op.frameWidthM??.045,r=w/2;
 if(w<.48||w>2.40||h>2.6||h-r<.16+f||f>.14||r-f<.12)throw Error('ARCH_WINDOW_DIMENSIONS');
 if(op.u0<.055||op.u1>b.width-.055||op.v0<.055||op.v1>b.height-.055)throw Error('ARCH_REQUIRES_SOUND_WALL_BORDER');
 return 'arch';
}
export function archContour(op,inset=0){
 const r=(op.u1-op.u0)/2,c=(op.u0+op.u1)/2,s=op.v1-r,ri=r-inset,b=op.v0+inset;
 if(!(ri>0&&b<s))throw Error('ARCH_INNER_DIMENSIONS');
 const arc=[];
 for(let j=0;j<=N;j++){
  if(j===0)arc.push([c+ri,s]);
  else if(j===N/2)arc.push([c,s+ri]);
  else if(j===N)arc.push([c-ri,s]);
  else arc.push([c+ri*Math.cos(j*Math.PI/N),s+ri*Math.sin(j*Math.PI/N)]);
 }
 return {arc,ring:[[c-ri,b],[c+ri,b],...arc],radius:ri,spring:s,error:ri*(1-Math.cos(Math.PI/(2*N)))};
}
// True fixed circular sibling of the arch; same source validator and prism
// compiler. A square is required, not a disguised oval or rectangle.
export function normalizeWindowRound(part,op,b,raw){
 if(raw.shape!=='circle')throw Error('ROUND_WINDOW_INVALID_SHAPE');
 if(op.kind!=='window'||op.shared||raw.leaf!==undefined||raw.sash!==undefined||raw.slider!==undefined||raw.craft!==undefined)throw Error('ROUND_WINDOW_FIXED_ONLY_REMOVE_ACTIVE_OR_CRAFT_FIRST');
 if(b.tilted||(part.meta?.construction??'solid')!=='solid'||part.meta?.roof||!['wood','tile','concrete','stone'].includes(part.role)||b.depth<.07||b.depth>.55)throw Error('ROUND_WINDOW_SOLID_UPRIGHT_WALL_REQUIRED');
 if(op.frameRole!==undefined&&!['wood','metal'].includes(op.frameRole))throw Error('ROUND_WINDOW_WOOD_OR_METAL_FRAME_REQUIRED');
 const w=op.u1-op.u0,h=op.v1-op.v0,f=op.frameWidthM??.045,r=w/2;
 if(Math.abs(w-h)>1e-6)throw Error('ROUND_WINDOW_EQUAL_DIAMETER_REQUIRED');
 if(w<.48||w>2.40||f>.14||r-f<.12)throw Error('ROUND_WINDOW_DIMENSIONS');
 if(op.u0<.055||op.u1>b.width-.055||op.v0<.055||op.v0+w>b.height-.055)throw Error('ROUND_WINDOW_REQUIRES_SOUND_WALL_BORDER');
 return 'circle';
}
export function roundContour(op,inset=0){
 const r=(op.u1-op.u0)/2,c=(op.u0+op.u1)/2,y=op.v0+r,ri=r-inset;
 if(!(ri>0)||Math.abs((op.v1-op.v0)-2*r)>1e-6)throw Error('ROUND_WINDOW_INNER_DIMENSIONS');
 const ring=[],count=2*N;
 for(let j=0;j<count;j++){
  if(j===0)ring.push([op.u1-inset,y]);
  else if(j===N/2)ring.push([c,op.v0+2*r-inset]);
  else if(j===N)ring.push([op.u0+inset,y]);
  else if(j===N+N/2)ring.push([c,op.v0+inset]);
  else ring.push([c+ri*Math.cos(j*Math.PI/N),y+ri*Math.sin(j*Math.PI/N)]);
 }
 return {ring,radius:ri,center:[c,y],error:ri*(1-Math.cos(Math.PI/(2*N)))};
}
function clean(poly){const a=[];for(const p of poly)if(!a.length||Math.hypot(p[0]-a.at(-1)[0],p[1]-a.at(-1)[1])>EPS)a.push(p);if(a.length>2&&Math.hypot(a[0][0]-a.at(-1)[0],a[0][1]-a.at(-1)[1])<=EPS)a.pop();return a;}
function assertConvex(poly){
 if(poly.length<3||poly.length>48||poly.some(q=>q.length!==2||!q.every(Number.isFinite)))throw Error('ARCH_BAD_POLY');
 let area=0;for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],c=poly[(i+2)%poly.length];area+=a[0]*b[1]-a[1]*b[0];if((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])<-1e-9)throw Error('ARCH_NONCONVEX_PRISM');}
 if(!(area>1e-9))throw Error('ARCH_DEGENERATE_PRISM');
}
function assertBaked(part){
 const g=bakeSector([part],{owner:'creative_arch_actual_prism'}).geometry;
 try{const a=g.attributes.position.array,ix=g.index.array,n=part.poly.length;
  if(!a.every(Number.isFinite)||ix.length/3!==4*n-4)throw Error('ARCH_INVALID_REAL_TRIANGLES');
  for(let i=0;i<ix.length;i+=3){const a0=ix[i]*3,b=ix[i+1]*3,c=ix[i+2]*3,x=a[b]-a[a0],y=a[b+1]-a[a0+1],z=a[b+2]-a[a0+2],u=a[c]-a[a0],v=a[c+1]-a[a0+1],w=a[c+2]-a[a0+2];if(Math.hypot(y*w-z*v,z*u-x*w,x*v-y*u)<=1e-10)throw Error('ARCH_FLOAT32_DEGENERATE_TRIANGLE');}
 }finally{g.dispose();}
}
function make(part,op,b,name,uv,z,role,color,kind){
 const poly=clean(uv).map(q=>b.toLocalXY(...q));assertConvex(poly);
 const tag=op.shape==='circle'?'round':'arch',id=part.id+'/opening/'+op.id+'/'+tag+'/'+name,x=poly.map(q=>q[0]),y=poly.map(q=>q[1]),w=Math.max(...x)-Math.min(...x),h=Math.max(...y)-Math.min(...y);
 const filler=kind==='wall',meta={...part.meta,construction:'solid',widthM:w,height:h,baseY:Math.min(...y),depthM:z[1]-z[0],origin:[...part.origin],yawRad:part.yaw,...(filler?{uvFrameSource:{poly:part.poly,z:part.z,origin:part.origin,yaw:part.yaw,meta:{widthM:part.meta.widthM}}}:{surfaceFinish:defaultSurfaceFinish(role),isSubpart:true,sourceId:part.id,materialChildId:tag+'/'+op.id+'/'+name,grainAxis:'x'})};
 const p={...part,id,role,color,poly,z:[...z],meta};assertBaked(p);
 return {sourceId:part.id,childId:id,openingId:op.id,[tag==='round'?'windowRoundPiece':'windowArchPiece']:kind,trimPart:filler?undefined:name,part:p};
}
export function archWallCornerChildren(part,op,b,maxRemaining){
 if(op.shape!=='arch')return [];
 const arc=[...archContour(op).arc].reverse(),out=[];
 if(maxRemaining<arc.length-1)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 // Complement inside the outer bounding rectangle; exactly the same arc
 // chords as the frame's outer ring. Center two prisms are triangles.
 for(let i=0;i<arc.length-1;i++){const a=arc[i],c=arc[i+1];out.push(make(part,op,b,'wall_corner_'+i,[a,c,[c[0],op.v1],[a[0],op.v1]],part.z,part.role,part.color,'wall'));}
 return out;
}
export function roundWallCornerChildren(part,op,b,maxRemaining){
 if(op.shape!=='circle')return [];
 const ring=roundContour(op).ring,out=[],corners=[[op.u1,op.v1],[op.u0,op.v1],[op.u0,op.v0],[op.u1,op.v0]];
 if(maxRemaining<ring.length)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 // Four disjoint fan partitions, each covers only the complement of one
 // quarter-circle inside its square. The exact shared contour is reused by
 // wood frame and glazing; no rectangular pane hidden by an opaque mask.
 for(let j=0;j<ring.length;j++){const k=(j+1)%ring.length;out.push(make(part,op,b,'wall_corner_'+j,[ring[j],corners[Math.floor(j/(N/2))],ring[k]],part.z,part.role,part.color,'wall'));}
 return out;
}
export function archTrimChildren(part,op,b,maxRemaining){
 return op.shape==='arch'?fixedTrimChildren(part,op,b,maxRemaining,archContour):[];
}
export function roundTrimChildren(part,op,b,maxRemaining){
 return op.shape==='circle'?fixedTrimChildren(part,op,b,maxRemaining,roundContour):[];
}
function fixedTrimChildren(part,op,b,maxRemaining,contour){
 if(op.frameStyle==='none')return [];
 const f=op.frameWidthM??.045,o=contour(op).ring,i=contour(op,f).ring,zc=(part.z[0]+part.z[1])/2,d=Math.min(b.depth,Math.max(.04,b.depth*.92)),z=[zc-d/2,zc+d/2],role=op.frameRole??'wood',color=op.frameColor??(role==='wood'?0x8f5d34:0x4b5359),out=[];
 if(maxRemaining<o.length+(op.frameStyle==='glazed'?1:0))throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 for(let j=0;j<o.length;j++){const k=(j+1)%o.length;out.push(make(part,op,b,'frame_'+j,[o[j],o[k],i[k],i[j]],z,role,color,'frame'));}
 if(op.frameStyle==='glazed'){const gd=Math.min(.024,b.depth*.42);out.push(make(part,op,b,'pane',contour(op,f+.004).ring,[zc-gd/2,zc+gd/2],'glass',0x7ca2bd,'pane'));}
 return out;
}
