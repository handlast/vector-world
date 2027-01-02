// Natural horizontal flagstones: jittered bounded Voronoi regions inset by a
// metric grout joint. All gaps expose one continuous solid mortar substrate.
// The canonical authored rectangle is the only persisted source.
import {assertHorizontalFloorSource} from './floor_planks.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import {clipRoundFloorConvex} from './round_floor.mjs';
import {cutExposedCorner} from './handcraft_geometry.mjs';
const E=1e-9, GAP=.005, TARGET=.475;
const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
const area=p=>Math.abs(p.reduce((s,a,i)=>s+a[0]*p[(i+1)%p.length][1]-a[1]*p[(i+1)%p.length][0],0))*.5;
export function stoneFloorEligible(p){try{assertHorizontalFloorSource(p,'stone','STONE_FLOOR');return !p.meta.roundFloor&&!p.meta.ceiling&&!p.meta.stair;}catch{return false;}}
const shade=(c,s,t)=>[16,8,0].reduce((n,b,i)=>n|(Math.max(0,Math.min(255,Math.round(((c>>b)&255)*s+t*[1,.3,-.7][i])))<<b),0);
function faces(ring,b,h){
 let best=ring,score=-1;
 for(let i=0;i<ring.length;i++){const q=ring.slice(i).concat(ring.slice(0,i));let s=Infinity;for(let j=1;j<q.length-1;j++)s=Math.min(s,Math.abs(cross(q[0],q[j],q[j+1])));if(s>score){score=s;best=q;}}
 const A=best.map(([x,z])=>[x,b,z]),B=best.map(([x,z])=>[x,h,z]),out=[];
 for(let i=1;i<A.length-1;i++)out.push([A[0],A[i],A[i+1]],[B[0],B[i+1],B[i]]);
 for(let i=0;i<A.length;i++){const j=(i+1)%A.length;out.push([A[i],B[i],B[j]],[A[i],B[j],A[j]]);}
 if(score<1e-9)throw Error('STONE_FLOOR_DEGENERATE');
 return out;
}
export function deriveStoneFloor(p,{maxChildren=256}={}){
 const f=assertHorizontalFloorSource(p,'stone','STONE_FLOOR');
 if(!stoneFloorEligible(p)||p.meta.construction!=='stoneFloor')throw Error('STONE_FLOOR_SOURCE_UNSUPPORTED');
 if(!Number.isInteger(maxChildren)||maxChildren<2||maxChildren>256)throw Error('STONE_FLOOR_BUDGET_INVALID');
 const [x0,y0]=p.poly[0],x1=p.poly[1][0],y1=f.topY,[z0,z1]=p.z,w=x1-x0,d=z1-z0;
 const cols=Math.max(1,Math.round(w/TARGET)),rows=Math.max(1,Math.round(d/TARGET));
 if(cols*rows+1>maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const rand=k=>stableSubpartSeed(p.id,p.id+'/stone-floor/'+k,'stone');
 const skin=Math.min(.026,(y1-y0)*.40),mid=y1-skin;
 const ring=[[x0,z0],[x1,z0],[x1,z1],[x0,z1]];
 function child(name,contour,b,h,role,color,extra){
  const xx=contour.map(q=>q[0]),zz=contour.map(q=>q[1]),lo=Math.min(...xx),hi=Math.max(...xx),z=[Math.min(...zz),Math.max(...zz)];
  const id=p.id+'/stone-floor/'+name,poly=[[lo,b],[hi,b],[hi,h],[lo,h]];
  const meta={widthM:hi-lo,height:h-b,depthM:z[1]-z[0],baseY:b,yawRad:p.yaw,origin:p.origin,
   construction:'stoneFloor',surfaceFinish:role==='stone'?(p.meta.surfaceFinish??defaultSurfaceFinish(role)):defaultSurfaceFinish(role),
   uvAnchorMode:'local',sourceId:p.id,materialChildId:id,isSubpart:true,uvFrameSource:{poly,z,origin:p.origin,yaw:p.yaw,meta:{widthM:hi-lo}}};
  return {sourceId:p.id,childId:id,...extra,stoneFloorContour:contour,part:{...p,id,role,color,poly,z,meta,stoneFloorFaces:faces(contour,b,h),seedVal:rand(name)}};
 }
 const out=[child('base',ring,y0,mid,'concrete',0x999080,{floorBase:true,stoneFloorMortar:true})];
 const sites=Array.from({length:rows*cols},(_,i)=>[x0+(i%cols+.5+(rand('x'+i)-.5)*.64)*w/cols,z0+(Math.floor(i/cols)+.5+(rand('z'+i)-.5)*.64)*d/rows]);
 // Half-plane clipped using established convex clipping. Only neighbours
 // within 2 cells matter in normal grid, but use bounded all-sites for proof.
 const L=2*Math.hypot(w,d)+2;
 for(let i=0;i<sites.length;i++){
  const a=sites[i];let cell=ring;
  for(let j=0;j<sites.length;j++)if(i!==j){
   const b=sites[j],dist=Math.hypot(b[0]-a[0],b[1]-a[1]),nx=(b[0]-a[0])/dist,nz=(b[1]-a[1])/dist;
   const c=[(a[0]+b[0])*.5-nx*GAP*.5,(a[1]+b[1])*.5-nz*GAP*.5],t=[-nz,nx];
   const q=[c[0]-t[0]*L,c[1]-t[1]*L],r=[c[0]+t[0]*L,c[1]+t[1]*L];
   cell=clipRoundFloorConvex(cell,[q,r,[r[0]-nx*L,r[1]-nz*L],[q[0]-nx*L,q[1]-nz*L]]);
   if(cell.length<3)break;
  }
  if(cell.length<3||area(cell)<.001)throw Error('STONE_FLOOR_DEGENERATE');
  let nick=0;
  if(rand('chip'+i)<.62){
   const ids=cell.map((q,k)=>({q,k})).filter(({q})=>q[0]>x0+E&&q[0]<x1-E&&q[1]>z0+E&&q[1]<z1-E);
   if(ids.length){const k=ids[Math.floor(rand('corner'+i)*ids.length)].k;const old=cell;cell=cutExposedCorner(cell,k,.005+.006*rand('cut'+i));if(cell!==old)nick=area(old)-area(cell);}
  }
  const top=y1-(i===0?0:rand('height'+i)*.0018);
  out.push(child('flag'+i,cell,mid,top,'stone',shade(p.color,.87+.25*rand('tone'+i),(rand('warm'+i)-.5)*18),{floorStone:{i,nick}}));
 }
 return out;
}
