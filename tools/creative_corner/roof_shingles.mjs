// C0: actual convex wedge cladding on the existing real extruded roof faces.
// All computations are in each face's local metric slope coordinates.
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
const FINE_WIDTH=.34,FINE_EXPOSURE=.31,MAX_COARSEN=2.5,MIN_GAP=.003,EPS=1e-8;
const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v));
const lerp=(a,b,t)=>a+(b-a)*t;
const rand=(id,key)=>stableSubpartSeed(id,key,'roof_craft');
const shade=(c,scale,warm=0)=>{
 const a=[(c>>>16)&255,(c>>>8)&255,c&255].map((v,i)=>Math.round(clamp(v*scale+warm*[1,.35,-.45][i],0,255)));
 return (a[0]<<16)|(a[1]<<8)|a[2];
};
export function roofCraftFace(child){
 if(!child||!['slope_left','slope_right','shed_slab'].includes(child.roofPart))throw Error('ROOF_CRAFT_INVALID_FACE');
 const p=child.part;if(!p||p.poly?.length!==4||p.z?.length!==2||!p.poly.flat().concat(p.z).every(Number.isFinite))throw Error('ROOF_CRAFT_INVALID_FACE');
 const [a,b]=[p.poly[2],p.poly[3]].sort((u,v)=>u[1]-v[1]),dx=b[0]-a[0],dy=b[1]-a[1],length=Math.hypot(dx,dy),width=p.z[1]-p.z[0];
 if(!(length>.1&&length<600&&width>.1&&width<230&&dy>EPS&&Math.abs(dx)>EPS))throw Error('ROOF_CRAFT_DEGENERATE_FACE');
 return {child,eave:a.slice(),ridge:b.slice(),length,width,cos:Math.abs(dx)/length,sin:dy/length,sign:Math.sign(dx),z0:p.z[0],z1:p.z[1]};
}
function grid(face,scale){return {rows:Math.max(1,Math.ceil(face.length/(FINE_EXPOSURE*scale))),cols:Math.max(1,Math.ceil(face.width/(FINE_WIDTH*scale)))};}
const countGrid=({rows,cols})=>rows*cols+(cols>1?Math.floor(rows/2):0);
export function roofCraftPlan(faces,budget){
 if(!Array.isArray(faces)||!faces.length||!Number.isInteger(budget)||budget<0||budget>256)throw Error('ROOF_CRAFT_INVALID_BUDGET');
 for(const f of faces)if(![f.length,f.width].every(Number.isFinite)||f.length<=.1||f.width<=.1||f.length>=600||f.width>=230)throw Error('ROOF_CRAFT_INVALID_FACE');
 for(const scale of [1,1.12,1.25,1.4,1.6,1.85,2.1,MAX_COARSEN]){
  const grids=faces.map(f=>grid(f,scale)),count=grids.reduce((n,g)=>n+countGrid(g),0);
  if(count<=budget)return {detail:scale===1?'fine':'coarse',scale,grids,count};
 }
 return {detail:'budget_plain',scale:null,grids:[],count:0};
}
function columnBoundaries(parentId,faceName,row,cols,width){
 const step=width/cols,stagger=cols>1&&row%2===1;
 const b=[0];
 for(let i=1;i<=cols;i++){
  const c=stagger?(i-.5)*step:i*step;if(c>=width-EPS)break;
  // Bounded jitter; endpoints are the true roof border. Adjacent tiles use
  // one shared cut coordinate, never independent overlapping widths.
  b.push(c+(rand(parentId,`${faceName}/r${row}/cut${i}`)-.5)*step*.14);
 }
 b.push(width);return b;
}
const area2=poly=>poly.reduce((s,p,i)=>{const q=poly[(i+1)%poly.length];return s+p[0]*q[1]-q[0]*p[1];},0);
function convex(poly){
 if(poly.length!==5||!poly.flat().every(Number.isFinite)||area2(poly)<=1e-7)return false;
 for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],c=poly[(i+2)%poly.length];if((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])<=1e-9)return false;}
 return true;
}
export function shingleChildren(parent,structural,maxChildren=256){
 if(!parent||typeof parent.id!=='string'||!parent.id||!['tile','wood'].includes(parent.role)||!Number.isInteger(parent.color)||!Array.isArray(structural)||!structural.length||structural.some(c=>c.sourceId!==parent.id||c.part?.id!==c.childId)||new Set(structural.map(c=>c.childId)).size!==structural.length)throw Error('ROOF_CRAFT_INVALID_SOURCE');
 if(!Number.isInteger(maxChildren)||maxChildren<structural.length||maxChildren>256)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const faces=structural.filter(c=>['slope_left','slope_right','shed_slab'].includes(c.roofPart)).map(roofCraftFace);
 if(!faces.length)return {children:[],detail:'plain_flat'};
 const plan=roofCraftPlan(faces,maxChildren-structural.length);
 if(!plan.count)return {children:[],detail:plan.detail};
 const children=[];
 faces.forEach((f,fi)=>{
  const {rows,cols}=plan.grids[fi],exposure=f.length/rows,overlap=Math.min(.085,exposure*.23),faceName=f.child.roofPart;
  const point=(s,normalLift)=>[f.eave[0]+f.sign*f.cos*s,f.eave[1]+f.sin*s+normalLift/f.cos];
  for(let row=0;row<rows;row++){
   const boundaries=columnBoundaries(parent.id,faceName,row,cols,f.width),last=row===rows-1;
   const rowStart=row*exposure,rowEnd=last?f.length:Math.min(f.length,(row+1)*exposure+overlap);
   for(let col=0;col<boundaries.length-1;col++){
    const tag=`${faceName}/shingle/r${row}/c${col}`,childId=`${parent.id}/roof/${tag}`;
    const seed=rand(parent.id,tag+'/form'),tone=rand(parent.id,tag+'/tone'),warm=rand(parent.id,tag+'/warm');
    const start=row===0?0:rowStart+(seed-.5)*Math.min(.018,exposure*.07),end=last?f.length:Math.min(f.length,rowEnd+(rand(parent.id,tag+'/length')-.5)*Math.min(.012,exposure*.045)),len=end-start;
    const left=boundaries[col],right=boundaries[col+1],gap=Math.min(.007,Math.max(MIN_GAP,(right-left)*.023));
    const z0=f.z0+left+(col===0?0:gap/2),z1=f.z0+right-(col===boundaries.length-2?0:gap/2);
    // The current course overlaps the tapered upper tail of the previous one;
    // the lift at the low edge leaves enough clearance for its actual volume.
    // A single convex cross-section has a clipped front/top edge, not a fake line.
    const bottom0=row===0?0:.043,front=bottom0+(parent.role==='wood'?.025:.034)+.007*seed,tail=(parent.role==='wood'?.012:.015)+.003*seed;
    const bevelRun=Math.min(.015,len*.12),bevelLift=Math.min(.007,(front-bottom0)*.25);
    let poly=[point(start,bottom0),point(end,0),point(end,tail),point(start+bevelRun,front),point(start,front-bevelLift)];
    if(f.sign<0)poly.reverse();
    if(!convex(poly)||!(z1-z0>.015)||z0<f.z0-EPS||z1>f.z1+EPS)throw Error('ROOF_CRAFT_INVALID_WEDGE');
    const minX=Math.min(...poly.map(p=>p[0])),maxX=Math.max(...poly.map(p=>p[0])),minY=Math.min(...poly.map(p=>p[1])),maxY=Math.max(...poly.map(p=>p[1]));
    // Explicit real slope-frame for metric UVs, independent of the wedge chamfer.
    const u0=point(start,0),u1=point(end,0);const p0=f.sign>0?u0:u1,p1=f.sign>0?u1:u0;
    const uvFrameSource={id:childId,origin:f.child.part.origin,yaw:f.child.part.yaw,z:[z0,z1],poly:[p0,p1,[p1[0],p1[1]+.01],[p0[0],p0[1]+.01]],meta:{widthM:maxX-minX}};
    const part={...f.child.part,id:childId,color:shade(parent.color,.925+.137*tone,(warm-.5)*7),seedVal:seed,z:[z0,z1],poly,meta:{...f.child.part.meta,widthM:maxX-minX,height:maxY-minY,depthM:z1-z0,baseY:minY,isSubpart:true,sourceId:parent.id,materialChildId:childId,grainAxis:'x',uvFrameSource}};
    children.push({sourceId:parent.id,childId,roofPart:tag,part,shingle:{face:faceName,row,col,start,end,z0,z1,bottom0,front,tail,exposure,overlap,detail:plan.detail}});
   }
  }
 });
 if(children.length!==plan.count||children.length+structural.length>maxChildren)throw Error('ROOF_CRAFT_BUDGET_MISMATCH');
 return {children,detail:plan.detail};
}
export const darkCraftBedColor=c=>shade(c,.87,-1);
