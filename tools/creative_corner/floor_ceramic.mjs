// Horizontal ceramic paving. Real individually fired, square-ish slabs rest
// on a single continuous warm mortar substrate. No wall bond or roof shingle
// compiler, no additional authoritative records, no procedural fake joint.
import {assertHorizontalFloorSource} from './floor_planks.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const EPS=1e-8, TILE=.34, GAP=.0036;
export const floorRecipeForRole=role=>role==='wood'?'floorPlanks':role==='tile'?'ceramicFloor':role==='stone'?'stoneFloor':null;
export const isFloorFinish=construction=>construction==='floorPlanks'||construction==='ceramicFloor'||construction==='stoneFloor';
export function ceramicFloorEligible(p){try{assertHorizontalFloorSource(p,'tile','CERAMIC_FLOOR');return true;}catch{return false;}}
const rgb=(color)=>[16,8,0].map(s=>(color>>s)&255);
const encode=c=>c.reduce((n,v,i)=>n|(Math.max(0,Math.min(255,Math.round(v)))<<(16-i*8)),0);
const mortarColor=color=>encode(rgb(color).map((v,i)=>v*.73+[171,150,130][i]*.27));
function tileColor(color,a,b){
 const clay=(a-.5)*.15, temperature=(b-.5)*.06;
 return encode(rgb(color).map((v,i)=>v*(1+clay)+(i===0?8:i===1?4:-5)*temperature*10));
}
export function deriveCeramicFloor(part,{maxChildren=256}={}){
 const f=assertHorizontalFloorSource(part,'tile','CERAMIC_FLOOR');
 if(!Number.isSafeInteger(maxChildren)||maxChildren<1||maxChildren>256)throw Error('CERAMIC_FLOOR_BUDGET_INVALID');
 const [x0,y0]=part.poly[0],x1=part.poly[1][0],y1=f.topY,[z0,z1]=part.z;
 const w=x1-x0,d=z1-z0,h=y1-y0;
 const rows=Math.max(1,Math.round(d/TILE)),cols=Math.max(1,Math.round(w/TILE));
 // Bounded allocation before any child generation; even un-staggered lower
 // count cannot fit. Reject whole recipe instead of dropping actual support.
 if(rows*cols+1>maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const rWidth=d/rows,cWidth=w/cols;
 const random=tag=>stableSubpartSeed(part.id,part.id+'/'+tag,'floor_ceramic');
 // The continuous mortar base reaches the underside of the real 9–12mm
 // ceramic slabs, leaving shallow physical grout grooves, not painted lines.
 const skin=Math.min(.012,h*.22),yMid=y1-skin;
 const sourceId=part.id;
 function child(name,poly,z,role,color,tag){
  const id=sourceId+'/ceramic/'+name,xs=poly.map(q=>q[0]),ys=poly.map(q=>q[1]);
  const lo=Math.min(...xs),hi=Math.max(...xs),bot=Math.min(...ys),top=Math.max(...ys);
  const meta={widthM:hi-lo,height:top-bot,depthM:z[1]-z[0],baseY:bot,yawRad:part.yaw,origin:part.origin,
   construction:'solid',surfaceFinish:role==='tile'?(part.meta.surfaceFinish??defaultSurfaceFinish('tile')):defaultSurfaceFinish('concrete'),
   uvAnchorMode:'local',sourceId,materialChildId:id,isSubpart:true,
   uvFrameSource:{poly:[[lo,bot],[hi,bot],[hi,top],[lo,top]],origin:part.origin,yaw:part.yaw,z,meta:{widthM:hi-lo}}};
  return {sourceId,childId:id,...tag,part:{...part,id,role,color,poly,z,meta,seedVal:random(name)}};
 }
 const out=[child('base',[[x0,y0],[x1,y0],[x1,yMid],[x0,yMid]],[z0,z1],'concrete',mortarColor(part.color),{floorBase:true,ceramicMortar:true})];
 const rowBounds=Array.from({length:rows+1},(_,i)=>i===0?0:i===rows?d:i*rWidth+(random('row'+i)-.5)*Math.min(.004,rWidth*.035));
 for(let r=0;r<rows;r++){
  const cuts=[0];
  // Adjacent rows offset half a tile, with slight true saw/firing variance.
  // Very small scraps merge into edge tiles, never overhang the host.
  const stagger=r%2&&cols>1?.5:0;
  for(let i=stagger?0:1;i<cols;i++){
   const at=(i+stagger)*cWidth+(random('joint'+r+':'+i)-.5)*Math.min(.004,cWidth*.035);
   if(at>=.07&&at<=w-.07&&at-cuts.at(-1)>=.07)cuts.push(at);
  }
  cuts.push(w);
  for(let c=0;c<cuts.length-1;c++){
   if(out.length>=maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
   const halfGap=GAP*.5;
   const xa=x0+cuts[c]+(c?halfGap:0),xb=x0+cuts[c+1]-(c<cuts.length-2?halfGap:0);
   const za=z0+rowBounds[r]+(r?halfGap:0),zb=z0+rowBounds[r+1]-(r<rows-1?halfGap:0);
   if(xb-xa<=.04||zb-za<=.04)throw Error('CERAMIC_FLOOR_DEGENERATE');
   // Sparse tiny physical tool/firing chips at interior edges, not roof
   // tile overlap or random large displacement. All outer edges are intact.
   const nick=random('chip'+r+':'+c)<.37?Math.min(.0025,skin*.22,(xb-xa)*.03):0;
   const left=c>0&&random('chipSide'+r+':'+c)<.5?nick:0;
   const right=c<cuts.length-2&&left===0?nick:0;
   const poly=[[xa,yMid],[xb,yMid],[xb,y1-right],...(right>EPS?[[xb-right,y1]]:[]),[xa+left,y1],...(left>EPS?[[xa,y1-left]]:[])];
   const id='row'+r+'_tile'+c;
   out.push(child(id,poly,[za,zb],'tile',tileColor(part.color,random('tone'+id),random('warm'+id)),{floorTile:{row:r,col:c,nick:Math.max(left,right)}}));
  }
 }
 return out;
}
