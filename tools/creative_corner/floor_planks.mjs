// Rectangular horizontal timber floor: real continuous substrate + bounded
// individual planks in the parent's local XZ frame. One authored source only.
import {manualTiltFrame} from './manual_tilt.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
export const FLOOR_LIMITS=Object.freeze({minSpan:.12,minThickness:.055,maxThickness:.35,minAspect:2,nominalWidth:.22,nominalLength:1.15,gap:.0025,minEnd:.09});
const EPS=1e-8;
const tint=(rgb,delta)=>[16,8,0].reduce((r,s)=>r|(Math.max(0,Math.min(255,Math.round(((rgb>>s)&255)*delta)))<<s),0);
export function floorPlankEligible(p){
 try{assertFloorPlankSource(p);return true;}catch{return false;}
}
export function assertFloorPlankSource(p){return assertHorizontalFloorSource(p,'wood','FLOOR_PLANK');}
export function assertHorizontalFloorSource(p,role,prefix){
 if(p?.role!==role||p.meta?.roof||p.meta?.openings?.length||p.meta?.connections?.length)throw Error(prefix+'_SOURCE_UNSUPPORTED');
 const f=manualTiltFrame(p),{widthM:w,height:h,depthM:d}=f.dimensions;
 // No inclined roof or wall masquerading as a floor. The canonical rectangle
 // must have a horizontal width axis and upright thickness axis.
 if(Math.abs(f.angleRad)>EPS||f.axis.y[1]<1-EPS)throw Error(prefix+'_TILT_WAIT');
 if(w<FLOOR_LIMITS.minSpan-EPS||d<FLOOR_LIMITS.minSpan-EPS||h<FLOOR_LIMITS.minThickness-EPS||h>FLOOR_LIMITS.maxThickness+EPS||Math.min(w,d)<h*FLOOR_LIMITS.minAspect-EPS)throw Error(prefix+'_DIMENSIONS');
 if(!Number.isInteger(p.color)||p.color<0||p.color>0xffffff||typeof p.id!=='string'||!p.id)throw Error(prefix+'_SOURCE_INVALID');
 return f;
}
function cuts(span,nominal,minEnd,phase,random){
 // Stable meter-scale cuts with offset alternating rows. Merge too-small
 // end-cut remnants before producing children; never emit needle fragments.
 const marks=[0];
 for(let n=0;n<Math.ceil(span/nominal)+2;n++){
  const q=phase+n*nominal+random(n);
  if(q>=minEnd&&q<=span-minEnd&&q-marks.at(-1)>=minEnd)marks.push(q);
 }
 marks.push(span);return marks;
}
export function deriveFloorPlanks(part,{maxChildren=256}={}){
 const f=assertFloorPlankSource(part);
 if(!Number.isSafeInteger(maxChildren)||maxChildren<1||maxChildren>256)throw Error('FLOOR_PLANK_BUDGET_INVALID');
 const [x0,y0]=part.poly[0],x1=part.poly[1][0],y1=f.topY,[z0,z1]=part.z;
 const w=x1-x0,d=z1-z0,h=y1-y0;
 // Refuse unbounded work before allocating the surface. Count exact below.
 if(w>FLOOR_LIMITS.nominalLength*maxChildren||d>FLOOR_LIMITS.nominalWidth*maxChildren||w*d>2*maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const surface=Math.min(.027,h*.42),yMid=y1-surface;
 const random=tag=>stableSubpartSeed(part.id,part.id+'/'+tag,'floor_timber');
 const parentId=part.id;
 function build(name,poly,z,color,tag){
  const id=parentId+'/floor/'+name;
  const xs=poly.map(q=>q[0]),ys=poly.map(q=>q[1]),lo=Math.min(...xs),hi=Math.max(...xs),bottom=Math.min(...ys),top=Math.max(...ys);
  const meta={widthM:hi-lo,height:top-bottom,depthM:z[1]-z[0],baseY:bottom,yawRad:part.yaw,origin:part.origin,
   construction:'solid',surfaceFinish:part.meta.surfaceFinish??defaultSurfaceFinish('wood'),grainAxis:'x',uvAnchorMode:'local',
   sourceId:parentId,materialChildId:id,isSubpart:true,
   uvFrameSource:{poly:[[lo,bottom],[hi,bottom],[hi,top],[lo,top]],origin:part.origin,yaw:part.yaw,z,meta:{widthM:hi-lo}}};
  return {sourceId:parentId,childId:id,...tag,part:{...part,id,color,poly,z,meta,seedVal:random(name)}};
 }
 const children=[build('base',[[x0,y0],[x1,y0],[x1,yMid],[x0,yMid]],[z0,z1],tint(part.color,.77),{floorBase:true})];
 const rows=Math.max(1,Math.round(d/FLOOR_LIMITS.nominalWidth));
 if(rows+1>maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const rowWidth=d/rows,rowCuts=Array.from({length:rows+1},(_,r)=>r===0?0:r===rows?d:r*rowWidth+(random('row:'+r)-.5)*Math.min(.018,rowWidth*.1));
 for(let r=0;r<rows;r++){
  const phase=FLOOR_LIMITS.nominalLength*(r%2?.65:.14);
  const marks=cuts(w,FLOOR_LIMITS.nominalLength,FLOOR_LIMITS.minEnd,phase,n=>(random('joint:'+r+':'+n)-.5)*.14);
  for(let c=0;c<marks.length-1;c++){
   if(children.length>=maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
   const gap=FLOOR_LIMITS.gap*.5;
   const xa=x0+marks[c]+(c?gap:0),xb=x0+marks[c+1]-(c<marks.length-2?gap:0);
   const za=z0+rowCuts[r]+(r?gap:0),zb=z0+rowCuts[r+1]-(r<rows-1?gap:0);
   if(xb-xa<=.025||zb-za<=.025)throw Error('FLOOR_PLANK_DEGENERATE');
   // Very small sparse tool-worn chamfers only on INNER end joints. Plane
   // cuts stay inside the authored footprint and never touch the substrate.
   const nick=random('nick:'+r+':'+c)<.48?Math.min(.0045,surface*.2,(xb-xa)*.05):0;
   const l=c>0?nick:0,rr=c<marks.length-2?nick:0;
   const poly=[[xa,yMid],[xb,yMid],[xb,y1-rr],...(rr>EPS?[[xb-rr,y1]]:[]),[xa+l,y1],...(l>EPS?[[xa,y1-l]]:[])];
   const name='row'+r+'_plank'+c;
   children.push(build(name,poly,[za,zb],tint(part.color,.93+.14*random('tone:'+r+':'+c)),{floorPlank:{row:r,col:c,nick:Math.max(l,rr)}}));
  }
 }
 return children;
}
