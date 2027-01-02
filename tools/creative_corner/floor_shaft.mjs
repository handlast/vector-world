// One authored elevated timber floor, one editable local rectangular aperture.
// Cut the actual existing continuous substrate and every actual worn plank;
// preserve untouched child identity, color, texture anchor, and local transform.
import {assertFloorPlankSource,deriveFloorPlanks} from './floor_planks.mjs';
const E=1e-7,MIN=.82,EDGE=.12;
const finite=Number.isFinite;
export function floorShaftFrame(p){
 const f=assertFloorPlankSource(p);
 if(p.meta.construction!=='floorPlanks'||p.meta.floorFit||p.meta.roundFloor||p.meta.ceiling||p.meta.stair||p.meta.roof||f.lowestY<.5)throw Error('FLOOR_SHAFT_THIN_UPPER_WOOD_ONLY');
 return {x0:p.poly[0][0],x1:p.poly[1][0],z0:p.z[0],z1:p.z[1],base:f.lowestY,top:f.topY};
}
export function floorShaftEligible(p){try{floorShaftFrame(p);return true}catch{return false}}
export function validateFloorShaftPart(p){
 const c=p.meta?.floorShaft;if(c===undefined)return p;
 const f=floorShaftFrame(p);
 if(!c||Object.keys(c).length!==4||Object.keys(c).some(k=>!['x0','x1','z0','z1'].includes(k))||!Object.values(c).every(finite)||c.x1-c.x0<MIN-E||c.z1-c.z0<MIN-E||c.x0<f.x0+EDGE-E||c.x1>f.x1-EDGE+E||c.z0<f.z0+EDGE-E||c.z1>f.z1-EDGE+E)throw Error('FLOOR_SHAFT_BOUNDS');
 return p;
}
// Convex clip in the already-derived local XY plane. Preserve the actual
// plank corner nicks; no rectangular reconstruction of a beveled child.
function clipX(poly,x,positive){
 let out=[];
 const inside=q=>positive?q[0]>=x-E:q[0]<=x+E;
 for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],ia=inside(a),ib=inside(b);if(ia)out.push(a);if(ia!==ib){const t=(x-a[0])/(b[0]-a[0]);out.push([x,a[1]+t*(b[1]-a[1])]);}}
 return out.filter((q,i)=>Math.hypot(q[0]-out[(i+out.length-1)%out.length][0],q[1]-out[(i+out.length-1)%out.length][1])>E);
}
const area=p=>Math.abs(p.reduce((s,q,i)=>s+q[0]*p[(i+1)%p.length][1]-q[1]*p[(i+1)%p.length][0],0))/2;
export function deriveFloorWithShaft(p,{maxChildren=256}={}){
 validateFloorShaftPart(p);const c=p.meta.floorShaft;if(!c)throw Error('FLOOR_SHAFT_ABSENT');
 const ordinary={...p,meta:{...p.meta}};delete ordinary.meta.floorShaft;
 const src=deriveFloorPlanks(ordinary,{maxChildren}),out=[];
 for(const child of src){
  const q=child.part,x0=Math.min(...q.poly.map(a=>a[0])),x1=Math.max(...q.poly.map(a=>a[0])),[z0,z1]=q.z;
  if(x1<=c.x0+E||x0>=c.x1-E||z1<=c.z0+E||z0>=c.z1-E){out.push(child);continue;}
  const re=[['left',x0,Math.min(x1,c.x0),z0,z1],['right',Math.max(x0,c.x1),x1,z0,z1],['near',Math.max(x0,c.x0),Math.min(x1,c.x1),z0,Math.min(z1,c.z0)],['far',Math.max(x0,c.x0),Math.min(x1,c.x1),Math.max(z0,c.z1),z1]];
  for(const [tag,a,b,d,e] of re){
   if(b-a<=E||e-d<=E)continue;
   const poly=clipX(clipX(q.poly,a,true),b,false);if(poly.length<3||area(poly)<1e-8)continue;
   const id=child.childId+'/shaft/'+tag,ys=poly.map(v=>v[1]),meta={...q.meta,widthM:b-a,height:Math.max(...ys)-Math.min(...ys),baseY:Math.min(...ys),depthM:e-d,materialChildId:child.childId};
   out.push({...child,childId:id,shaftCut:tag,part:{...q,id,poly,z:[d,e],meta}});
  }
 }
 if(out.length>maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 if(!out.some(c=>c.floorBase)||!out.some(c=>c.floorPlank))throw Error('FLOOR_SHAFT_MISSING_FLOOR');
 return out;
}
export function previewFloorShaft(board,id,opening,opts={}){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead||opts.expectedVersion!==board.get(id).version)throw Error('FLOOR_SHAFT_STALE_REQUEST');
 return board.previewControlledEdit(id,{...opts,op:'floor_shaft',transform:p=>{floorShaftFrame(p);const meta={...p.meta};if(opening===null)delete meta.floorShaft;else meta.floorShaft={...opening};return validateFloorShaftPart({...p,meta})}});
}
