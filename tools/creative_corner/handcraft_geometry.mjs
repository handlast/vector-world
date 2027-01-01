// The authored ledger is unchanged. Only an exposed convex corner of a real
// decorative child is truncated, in its metric local plane. Never re-cut
// the original raw logs, structure, roof overlap tails, or eave/ridge courses.
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
const EPS=1e-8;
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const twiceArea=p=>p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-a[1]*b[0];},0);
const turn=(a,b,c)=>(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]);
const valid=p=>Array.isArray(p)&&p.length>=3&&p.every(v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite))&&twiceArea(p)>EPS&&p.every((v,i)=>turn(p[(i+p.length-1)%p.length],v,p[(i+1)%p.length])>EPS);
export function cutExposedCorner(poly,index,amount){
 if(!valid(poly)||!Number.isInteger(index)||index<0||index>=poly.length||!Number.isFinite(amount)||amount<0||amount>.04)throw Error('INVALID_CRAFT_CORNER');
 if(amount===0)return poly;
 const a=poly[(index+poly.length-1)%poly.length],b=poly[index],c=poly[(index+1)%poly.length];
 const x=Math.min(amount,dist(a,b)*.44),y=Math.min(amount,dist(b,c)*.38);
 const toward=(q,r,d)=>q.map((v,i)=>v+(r[i]-v)*d/dist(q,r));
 const result=[...poly.slice(0,index),toward(b,a,x),toward(b,c,y),...poly.slice(index+1)];
 return valid(result)&&twiceArea(result)<twiceArea(poly)?result:poly;
}
// A common geometric operation; adapter selects only the exposed decorative
// front crest. Roof edge/structural cap and shared cut boundaries remain intact.
export function craftDecorativeChildren(children,enabled){
 if(typeof enabled!=='boolean')throw Error('INVALID_CRAFT_ENABLE');
 if(!enabled)return children;
 const maxRows=new Map(),maxCols=new Map();
 const faceKey=c=>c.sourceId+'\u0000'+c.shingle.face;
 const rowKey=c=>faceKey(c)+'/'+c.shingle.row;
 for(const c of children)if(c.shingle){
  const k=faceKey(c),r=rowKey(c);maxRows.set(k,Math.max(maxRows.get(k)??0,c.shingle.row));
  maxCols.set(r,Math.max(maxCols.get(r)??0,c.shingle.col));
 }
 return children.map(c=>{
  const s=c.shingle,p=c.part;
  if(!s||!['tile','wood'].includes(p.role))return c;
  const random=tag=>stableSubpartSeed(c.sourceId,c.childId+'/'+tag,'craft_geometry');
  const [q0,q1]=p.meta.uvFrameSource.poly;
  const [a,b]=q0[1]<q1[1]?[q0,q1]:[q1,q0];
  const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);
  if(!(len>EPS&&Math.abs(dx)>EPS))return c;
  const ridge=s.row===maxRows.get(faceKey(c)),eave=s.row===0;
  // Decorative hand-made tile front edges have independent physical
  // projections. Extend down-slope only: no uncovered region and the
  // inner overlap tails / continuous load-bearing deck remain unmodified.
  const extension=ridge?0:eave?Math.min(s.exposure*.30,.022+.064*random('eave-overhang')):Math.min(s.overlap*.27,.003+.019*random('course-overhang'));
  let profile=p.poly.map(q=>{
   const at=(q[0]-a[0])/dx,weight=at<.08?1:0;
   return [q[0]-dx/len*extension*weight,q[1]-dy/len*extension*weight];
  });
  if(!valid(profile))profile=p.poly;
  const sideMax=maxCols.get(rowKey(c)),z=[...p.z];
  if(!ridge&&s.col===0)z[0]-=Math.min((z[1]-z[0])*.22,.012+.053*random('side-left'));
  if(!ridge&&s.col===sideMax)z[1]+=Math.min((z[1]-z[0])*.22,.012+.053*random('side-right'));
  const contour=(!ridge&&(extension>0||z[0]!==p.z[0]||z[1]!==p.z[1]));
  const rim=contour?{...c,part:{...p,poly:profile,z},craftContour:true}:c;
  const r=random('facet');
  // Ridge keeps its intact seal. Most eave tiles retain their full thickness;
  // a sparse subset gets a physical clipped exposed upper corner.
  if(ridge||r>(eave?.42:.58))return rim;
  const lift=q=>Math.sign(dx)*(dx*(q[1]-a[1])-dy*(q[0]-a[0]))/len;
  const index=profile.reduce((best,q,i)=>lift(q)>lift(profile[best])?i:best,0);
  // The convex cut is inward and only touches the upper front crest, never a
  // support plane. Use the original local UV anchor even after clipping.
  const poly=cutExposedCorner(profile,index,.012+.027*random('depth'));
  if(poly===profile)return rim;
  // A subset also gets an asymmetric, truly 3D clipped upper corner.
  // Plane points out of the upper exposed surface and one width-end.
  let craftPlane=null;
  if(random('chip')<.57){
   const side=random('side')>.5?1:-1,n=[-Math.sign(dx)*dy/len*Math.sqrt(.8775),Math.abs(dx)/len*Math.sqrt(.8775),side*.35];
   const top=Math.max(...poly.map(q=>n[0]*q[0]+n[1]*q[1]));
   const lower=Math.min(...poly.map(q=>n[0]*q[0]+n[1]*q[1]));
   const capZ=side>0?z[1]:z[0];
   const depth=Math.min((top-lower)*.30,.023+.017*random('chipDepth'));
   if(depth>.005)craftPlane={n,d:top+n[2]*capZ-depth};
  }
  return {...rim,part:{...p,poly,z},craftFacet:true,...(craftPlane?{craftPlane}:{})};
 });
}
